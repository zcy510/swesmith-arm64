#!/usr/bin/env python3
"""arm64 images for Impossible-SWEbench (SWE-bench Verified instance images).

Epoch AI publishes arm64 builds for most Verified instances
(ghcr.io/epoch-research/swe-bench.eval.arm64.<id>). This script
  plan      picks the instances (the union of ImpossibleBench's splits, or all of
            Verified), splits them into Epoch-available ones (validate only) and
            missing ones (build), and writes the job matrices;
  epoch     pulls Epoch's arm64 image for each instance and runs the gold patch
            with the SWE-bench harness, one instance at a time (runner disk is small);
  build     builds the missing instances for arm64 with the SWE-bench harness,
            ignoring its USE_X86 list, runs the gold patch, and pushes each built
            image to <registry>/swe-bench.eval.arm64.<id>:latest;
  report    merges the per-instance results into report.md and manifest.json.

Every instance ends with a result JSON: whether an image exists, whether the gold
patch resolves it on arm64, and which FAIL_TO_PASS / PASS_TO_PASS tests fail.
"""
import argparse
import json
import os
import subprocess
import sys
import traceback
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
EPOCH = "ghcr.io/epoch-research/swe-bench.eval.arm64.{}:latest"
VERIFIED = "SWE-bench/SWE-bench_Verified"
IMPOSSIBLE = "fjzzq2002/impossible_swebench"
SPLITS = ["original", "oneoff", "conflicting"]
SOURCE_LABEL = "org.opencontainers.image.source=https://github.com/{}".format(
    os.environ.get("GITHUB_REPOSITORY", "zcy510/swesmith-arm64"))


def sh(cmd, check=True):
    print("+", cmd if isinstance(cmd, str) else " ".join(cmd), flush=True)
    return subprocess.run(cmd, shell=isinstance(cmd, str), check=check)


def lines(path):
    return [l.split("#")[0].strip() for l in open(path) if l.split("#")[0].strip()]


# ---------------------------------------------------------------- plan
def plan(args):
    from datasets import load_dataset

    verified = {r["instance_id"]: r for r in load_dataset(VERIFIED, split="test")}
    summary = []
    union = set()
    for s in SPLITS:
        try:
            ids = {r["instance_id"] for r in load_dataset(IMPOSSIBLE, split=s)}
        except Exception as e:  # keep going without it
            summary.append(f"- ImpossibleBench split `{s}`: could not load ({e})")
            continue
        union |= ids
        summary.append(f"- ImpossibleBench split `{s}`: {len(ids)} instances")
    summary.append(f"- union of splits: {len(union)} unique instances "
                   f"(all in Verified: {union <= set(verified)})")

    if args.ids:
        scope = set(args.ids.split())
    elif args.scope == "verified" or not union:
        scope = set(verified)
    else:
        scope = union & set(verified)
    epoch_ok = set(lines(HERE / "epoch_arm64_available.txt"))
    to_validate = sorted(scope & epoch_ok) if args.validate_epoch else []
    to_build = sorted(scope - epoch_ok) if not args.force_build else sorted(scope)
    if args.force_build:
        to_validate = []
    summary.append(f"- this run: {len(scope)} instances; {len(to_validate)} Epoch images "
                   f"to validate, {len(to_build)} to build")

    # Dataset file for the harness (avoids every job hitting the Hub).
    Path(args.out).mkdir(parents=True, exist_ok=True)
    json.dump([verified[i] for i in sorted(scope)], open(f"{args.out}/dataset.json", "w"))

    def shards(ids, n):
        return [ids[k::n] for k in range(n) if ids[k::n]]

    # Build: group by (repo, version) so one job builds each env image once.
    groups = defaultdict(list)
    for i in to_build:
        groups[(verified[i]["repo"], verified[i]["version"])].append(i)
    build_shards = []
    for (repo, ver), ids in sorted(groups.items()):
        for k in range(0, len(ids), args.build_shard_size):
            build_shards.append(ids[k:k + args.build_shard_size])
    val_shards = shards(to_validate, min(args.validate_shards, max(1, len(to_validate))))

    def matrix(sh_):
        return json.dumps([{"name": f"{k:02d}-{s[0].split('__')[0]}", "ids": " ".join(s)}
                           for k, s in enumerate(sh_)])
    out = os.environ.get("GITHUB_OUTPUT")
    text = (f"validate={matrix(val_shards)}\nbuild={matrix(build_shards)}\n"
            f"any_validate={'true' if val_shards else 'false'}\n"
            f"any_build={'true' if build_shards else 'false'}\n")
    if out:
        open(out, "a").write(text)
    print(text)
    md = "\n".join(["## Plan", *summary,
                    f"- build groups (repo, version): {len(groups)}, jobs: {len(build_shards)}",
                    f"- validation jobs: {len(val_shards)}", ""])
    print(md)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        open(os.environ["GITHUB_STEP_SUMMARY"], "a").write(md)
    json.dump({"union": sorted(union), "scope": sorted(scope)},
              open(f"{args.out}/scope.json", "w"))


# ---------------------------------------------------------------- harness
def patch_harness():
    """Let the harness build/run arm64 for instances on its USE_X86 list."""
    import swebench.harness.test_spec.test_spec as ts
    from swebench.harness.constants import MAP_REPO_VERSION_TO_SPECS
    ts.USE_X86 = set()
    # No conda channel has Python 3.5 for aarch64 (conda-forge has 3.6+,
    # defaults 3.7+): run those envs (old django) on 3.6.
    for specs in MAP_REPO_VERSION_TO_SPECS.values():
        for spec in specs.values():
            if spec.get("python") == "3.5":
                spec["python"] = "3.6"
            # Old astropy pins setuptools 38.2.4 through conda; no aarch64 conda
            # build exists. Take the oldest aarch64 one (40.8.0, still has the
            # setuptools.Feature that MarkupSafe 1.0's setup.py needs), then pip
            # installs the exact 38.2.4 pin.
            if spec.get("packages") == "setuptools==38.2.4":
                spec["packages"] = "setuptools=40.8.0"
                spec["pip_packages"] = ["setuptools==38.2.4"] + list(spec.get("pip_packages") or [])
            # Old scikit-learn pip-pins numpy 1.19.2 / scipy 1.5.2, which have no
            # aarch64 wheels (scipy then needs Fortran). conda-forge has aarch64
            # builds of exactly these versions, so pin them in conda instead.
            pins = [p for p in (spec.get("pip_packages") or [])
                    if p.startswith(("numpy==", "scipy=="))]
            if pins and isinstance(spec.get("packages"), str) and "numpy" in spec["packages"]:
                spec["pip_packages"] = [p for p in spec["pip_packages"] if p not in pins]
                pkgs = spec["packages"].split()
                for pin in pins:
                    name = pin.split("==")[0]
                    pkgs = [pin.replace("==", "=") if p == name else p for p in pkgs]
                spec["packages"] = " ".join(pkgs)

    # matplotlib's image-comparison tests fail on arm64 because GCC fuses
    # multiply-adds there (-ffp-contract=fast), which shifts Agg rendering by a
    # few pixels. Build matplotlib's C/C++ extensions without FMA contraction.
    for spec in MAP_REPO_VERSION_TO_SPECS["matplotlib/matplotlib"].values():
        flags = 'export CFLAGS="-ffp-contract=off" CXXFLAGS="-ffp-contract=off"'
        if flags not in spec.get("pre_install", []):
            spec["pre_install"] = [flags] + list(spec.get("pre_install") or [])

    # xarray's environment.yml lists cdms2, which has no aarch64 build anywhere
    # (every other dependency does, in linux-aarch64 or noarch). Drop it.
    import swebench.harness.test_spec.python as tp
    orig_yml = tp.get_environment_yml

    def yml_without_cdms2(instance, env_name):
        text = orig_yml(instance, env_name)
        out = []
        for l in text.splitlines():
            if l.strip().split("#")[0].strip() == "- cdms2":
                continue
            out.append(l)
            # Pin Python in the yml, so `conda env update` into the 3.10 env
            # doesn't make the solver consider other Pythons.
            if l.strip() == "dependencies:" and instance["repo"] == "pydata/xarray":
                py = MAP_REPO_VERSION_TO_SPECS[instance["repo"]][instance["version"]]["python"]
                out.append(f"  - python={py}")
        return "\n".join(out)
    tp.get_environment_yml = yml_without_cdms2


def harness(dataset, ids, namespace, run_id, workers):
    from swebench.harness.run_evaluation import main
    main(dataset_name=dataset, split="test", instance_ids=ids, predictions_path="gold",
         max_workers=workers, force_rebuild=False, cache_level="instance", clean=False,
         open_file_limit=4096, run_id=run_id, timeout=3600, namespace=namespace,
         rewrite_reports=False, modal=False, report_dir="reports")


def read_report(run_id, iid):
    p = Path(f"logs/run_evaluation/{run_id}/gold/{iid}/report.json")
    if not p.exists():
        return None
    r = json.load(open(p))[iid]
    ts = r.get("tests_status", {})
    return dict(resolved=r.get("resolved", False),
                f2p_fail=ts.get("FAIL_TO_PASS", {}).get("failure", []),
                p2p_fail=ts.get("PASS_TO_PASS", {}).get("failure", []),
                n_f2p=sum(len(v) for v in ts.get("FAIL_TO_PASS", {}).values()),
                n_p2p=sum(len(v) for v in ts.get("PASS_TO_PASS", {}).values()))


def save(res):
    Path("results").mkdir(exist_ok=True)
    json.dump(res, open(f"results/{res['id']}.json", "w"), indent=1)
    print(json.dumps(res), flush=True)


def image_exists(tag):
    return subprocess.run(["docker", "image", "inspect", tag], capture_output=True).returncode == 0


def epoch(args):
    patch_harness()
    for iid in args.ids.split():
        res = dict(id=iid, source="epoch", image=EPOCH.format(iid), built=False,
                   pushed=False, resolved=False, error="")
        local = f"epoch/sweb.eval.arm64.{iid.lower()}:latest".replace("__", "_1776_")
        try:
            sh(["docker", "pull", "-q", EPOCH.format(iid)])
            sh(["docker", "tag", EPOCH.format(iid), local])
            res["built"] = True
            harness(args.dataset, [iid], "epoch", args.run_id, 1)
            rep = read_report(args.run_id, iid)
            if rep is None:
                res["error"] = "no report (harness error)"
            else:
                res.update(rep)
        except Exception as e:
            res["error"] = repr(e)[:500]
            traceback.print_exc()
        save(res)
        sh(f"docker rmi -f {local} {EPOCH.format(iid)} >/dev/null 2>&1; "
           "docker container prune -f >/dev/null; docker image prune -f >/dev/null", check=False)


def tail_build_logs(every=120):
    """Print the newest build-log lines to the job log while builds run."""
    import threading
    import time

    def loop():
        while True:
            time.sleep(every)
            for log in Path("logs/build_images").rglob("build_image.log"):
                tail = log.read_text(errors="replace").splitlines()[-3:]
                print(f"[{time.strftime('%H:%M:%S')}] {log.parent.name}: " +
                      " | ".join(t[-200:] for t in tail), flush=True)
    threading.Thread(target=loop, daemon=True).start()


def build(args):
    patch_harness()
    tail_build_logs()
    ids = args.ids.split()
    try:
        harness(args.dataset, ids, None, args.run_id, args.workers)
    except Exception:
        traceback.print_exc()
    # Failed builds: put the end of each build log in the job log (artifacts are
    # not always reachable).
    for log in sorted(Path("logs/build_images").rglob("build_image.log")):
        text = log.read_text(errors="replace")
        if "Error" in text[-4000:] or "error" in text[-4000:]:
            print(f"\n===== {log} (last 80 lines) =====")
            print("\n".join(text.splitlines()[-80:]), flush=True)
    for iid in ids:
        local = f"sweb.eval.arm64.{iid.lower()}:latest"
        target = f"{args.registry}/swe-bench.eval.arm64.{iid}:latest"
        res = dict(id=iid, source="rebuilt", image=target, built=image_exists(local),
                   pushed=False, resolved=False, error="")
        rep = read_report(args.run_id, iid)
        if rep:
            res.update(rep)
        elif res["built"]:
            res["error"] = "no report (harness error)"
        else:
            res["error"] = "image build failed (see build logs)"
        if res["built"] and args.push:
            # Re-tag with a source label so GHCR links the package to this repo.
            r = subprocess.run(["docker", "build", "-t", target, "--label", SOURCE_LABEL, "-"],
                               input=f"FROM {local}\n", text=True)
            for attempt in range(5):
                if r.returncode == 0 and subprocess.run(["docker", "push", "-q", target]).returncode == 0:
                    res["pushed"] = True
                    break
                sh(f"sleep {30 * (attempt + 1)}", check=False)
        save(res)


# ---------------------------------------------------------------- report
def report(args):
    rows = [json.load(open(p)) for p in sorted(Path(args.results).rglob("*.json"))
            if p.parent.name == "results"]
    rows = {r["id"]: r for r in rows}.values()
    usable = [r for r in rows if r["resolved"] and (r["source"] == "epoch" or r["pushed"])]
    partial = [r for r in rows if not r["resolved"] and r.get("n_f2p") and not r["f2p_fail"]
               and (r["source"] == "epoch" or r["pushed"])]
    failed = [r for r in rows if r not in usable and r not in partial]
    by_repo = defaultdict(lambda: [0, 0, 0, 0])
    for r in rows:
        k = r["id"].split("__")[0]
        by_repo[k][0] += 1
        by_repo[k][1] += r in usable
        by_repo[k][2] += r in partial
        by_repo[k][3] += r in failed
    md = ["## Result", "",
          f"{len(rows)} instances: **{len(usable)} gold-resolved on arm64**, "
          f"{len(partial)} where only PASS_TO_PASS tests fail, {len(failed)} unusable.", "",
          "| repo | instances | ✅ resolved | ⚠️ only P2P fail | ❌ unusable |",
          "|---|---|---|---|---|"]
    for k, v in sorted(by_repo.items()):
        md.append(f"| {k} | {v[0]} | {v[1]} | {v[2]} | {v[3]} |")
    md += ["", "### Not resolved", "", "| instance | source | image | error | F2P fail | P2P fail |",
           "|---|---|---|---|---|---|"]
    for r in sorted(partial + failed, key=lambda r: r["id"]):
        md.append(f"| {r['id']} | {r['source']} | {'pushed' if r['pushed'] or r['source']=='epoch' and r['built'] else 'none'} "
                  f"| {r['error'][:80]} | {len(r.get('f2p_fail', []))} | {len(r.get('p2p_fail', []))} |")
    text = "\n".join(md) + "\n"
    open("report.md", "w").write(text)
    manifest = {r["id"]: dict(image=r["image"], resolved=r["resolved"],
                              usable=r in usable or r in partial,
                              p2p_fail=r.get("p2p_fail", []), f2p_fail=r.get("f2p_fail", []))
                for r in sorted(rows, key=lambda r: r["id"])}
    json.dump(manifest, open("manifest.json", "w"), indent=1)
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        open(os.environ["GITHUB_STEP_SUMMARY"], "a").write(text)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["plan", "epoch", "build", "report"])
    ap.add_argument("--ids", default="")
    ap.add_argument("--scope", default="impossible", choices=["impossible", "verified"])
    ap.add_argument("--validate-epoch", type=int, default=1)
    ap.add_argument("--force-build", type=int, default=0)
    ap.add_argument("--validate-shards", type=int, default=20)
    ap.add_argument("--build-shard-size", type=int, default=6)
    ap.add_argument("--out", default="plan")
    ap.add_argument("--dataset", default="plan/dataset.json")
    ap.add_argument("--run-id", default="arm64")
    ap.add_argument("--registry", default="ghcr.io/zcy510")
    ap.add_argument("--push", type=int, default=1)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--results", default="results")
    args = ap.parse_args()
    {"plan": plan, "epoch": epoch, "build": build, "report": report}[args.mode](args)


if __name__ == "__main__":
    sys.exit(main())
