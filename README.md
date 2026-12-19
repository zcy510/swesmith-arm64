# arm64 images for SWE-smith (and Impossible-SWEbench)

[SWE-smith](https://github.com/SWE-bench/SWE-smith) publishes its task environments
as x86_64 Docker images only (`swebench/swesmith.x86_64.*`). This repo rebuilds
them for **arm64 / aarch64**, for example for NVIDIA Grace (GH200) clusters or
Apple Silicon, where x86 images can't run or run only under slow emulation.

- **131 SWE-smith Python repo images**, one per repo, as tags of
  `ghcr.io/zcy510/swesmith-arm64:<owner>_1776_<repo>.<sha8>`. One image
  covers all of that repo's task instances (every task branch is in the image), so
  these serve SWE-smith's Python task instances. Full list: [IMAGES.md](IMAGES.md).
- **Impossible-SWEbench / SWE-bench Verified:** 38 rebuilt instance images that
  Epoch AI's public arm64 set (`ghcr.io/epoch-research/swe-bench.eval.arm64.*`) doesn't cover.
  See [swebench/README.md](swebench/README.md).

The images have the same layout as the x86 originals: the repo at `/testbed` and the
conda env `testbed` in `/opt/miniconda3`. Harnesses written for the x86 images
should work after you swap the image name.

This is an independent rebuild. It is not affiliated with or endorsed by the
SWE-smith authors. All credit for the tasks, repo selection and environment specs
goes to them; please cite SWE-smith if you use these images (see below).

## Using the images

Image name: take SWE-smith's `image_name` and replace `swebench/swesmith.x86_64.`
with `ghcr.io/zcy510/swesmith-arm64:` (the rest becomes the tag):

```text
swebench/swesmith.x86_64.pallets_1776_click.fde47b4b
ghcr.io/zcy510/swesmith-arm64:pallets_1776_click.fde47b4b
```

Docker:

```bash
docker pull ghcr.io/zcy510/swesmith-arm64:pallets_1776_click.fde47b4b
docker run --rm -it ghcr.io/zcy510/swesmith-arm64:pallets_1776_click.fde47b4b \
  bash -lc 'git checkout <instance_id> && pytest -q'
```

Apptainer / Singularity (HPC):

```bash
apptainer pull click.sif docker://ghcr.io/zcy510/swesmith-arm64:pallets_1776_click.fde47b4b
apptainer exec --writable-tmpfs --pwd /testbed click.sif bash -lc \
  'git checkout <instance_id> && source /opt/miniconda3/bin/activate testbed && pytest -q'
```

SIFs are read-only, so run with `--writable-tmpfs` (64 MB by default) or
`--overlay`. Each SIF is a single 1–3 GB file.

## How they were built

For each repo, the original x86 image was started once to record its exact Python
version, every pip package version and any non-Python conda packages. The arm64 image
is then built on Ubuntu 22.04 with aarch64 Miniconda (same base as SWE-bench's
images). It clones the repo's SWE-smith mirror into `/testbed`, creates the env with
the same Python, installs the same pinned packages, and runs the repo's install
commands from SWE-smith's profile. Builds ran natively on GitHub's arm64 runners.

Changes from the x86 builds:

- **Build tools pinned to their older versions.** Packages built from source get a
  fresh build environment, and current build tools break some of these older
  repos. Builds pin `setuptools` and `wheel` to the versions in the x86 env (newer
  setuptools has no `pkg_resources`, which hydra needs) and `flit_core<4` (4.x
  rejects cloudpickle's old `[tool.flit.metadata]` table).
- **Pins without an arm64 build.** If an exact pin can't be installed on arm64, the
  newest version is used instead, and the change is written to
  `/spec/arm64_notes.txt` inside the image. A handful of repos needed this for one
  to four packages.

## Validation

- **Test collection (all 133 repos).** In 123 repos, `pytest --collect-only` finds
  exactly as many tests as in the x86 image. arrow (1857 vs 1855) and sunpy
  (2780 vs 2791) differ slightly, with no package changes, so the difference comes
  from tests that depend on the platform. For mido, python-slugify, gpxpy and
  pydantic, a bare pytest run gives no count on either architecture, because their
  tests use a custom command or a separate env.
- **Gold patches (30 repos × 5 tasks).** On an arm64 GPU cluster, applying the
  gold patch made the task's tests pass in **123 of 150 tasks**. Failing in every
  sampled task: astroid and environs (and dspy, see below). Flaky or mixed: parse, trio, gpxpy (3/5).
  These were run with our own RL harness, not SWE-smith's, and were not compared
  with x86, so some failures may come from the harness or exist upstream too.

**Not published:** MONAI and dspy. Their x86 environments have no pytest either, so
their tasks can't be evaluated as packaged upstream.

## Rebuilding

Everything here is reproducible. The workflow
`.github/workflows/swesmith-arm64.yml` exports specs on an x86 runner, builds on
an arm64 runner, compares test counts, and pushes to the repo owner's GHCR. Start
it with *Run workflow* (repo names or `ALL`; images already in GHCR are skipped
unless you tick *rebuild existing*; an empty box means `build_list.txt`). It
never runs on its own. The run's
Summary page shows a per-repo report. The build pushes one package per repo
(`ghcr.io/<owner>/swesmith.arm64.<suffix>:latest`); the `publish` workflow then
copies them all into the single `swesmith-arm64` package as tags. In a fork, images
go to your own `ghcr.io/<you>/...`.

Other ways to build:

- **Apptainer `--fakeroot` on an arm64 node:** `./test_fakeroot.sh` checks it works,
  `./build_apptainer.sh <specs_dir> <sif_dir> <repo>...` builds. Specs come from the
  workflow's `specs-all` artifact, or `./export_apptainer.sh` on any x86 host.
- **Docker on Apple Silicon:** `./build_docker.sh <specs_dir> <repo>...`
  (`PUSH=1` to push).

| File | What it does |
|---|---|
| `profiles.json` | the 133 SWE-smith Python repos: commit, install commands, image names (`gen_profiles.py` regenerates it) |
| `export_inside.sh`, `export_docker.sh`, `export_apptainer.sh` | record the env spec from an x86 image |
| `prepare_spec.py` | adds mirror URL, install commands and image names to a spec |
| `base_setup.sh`, `Dockerfile.base`, `setup_env.sh`, `Dockerfile.repo` | the arm64 build |
| `build_docker.sh`, `build_apptainer.sh`, `test_fakeroot.sh`, `pull_apptainer.sh` | local build / pull helpers (`pull_apptainer.sh` pulls the per-repo packages) |
| `.github/workflows/publish.yml` | copies the per-repo images into the public `swesmith-arm64` / `swe-bench-arm64` packages |
| `smoke_inside.sh`, `report.py` | test-count check and report |
| `swebench/` | the Impossible-SWEbench / SWE-bench Verified images |

## Licenses and credit

The scripts and workflows in this repo are MIT-licensed ([LICENSE](LICENSE)). The tasks, repo list, mirrors and install recipes are SWE-smith's (MIT License,
© 2025 John Yang). Each image contains an open-source repository under its own
license (see `/testbed` in the image) plus its Python dependencies under theirs.

```bibtex
@inproceedings{yang2025swesmith,
  title={SWE-smith: Scaling Data for Software Engineering Agents},
  author={John Yang and Kilian Lieret and Carlos E. Jimenez and Alexander Wettig and Kabir Khandpur and Yanzhe Zhang and Binyuan Hui and Ofir Press and Ludwig Schmidt and Diyi Yang},
  booktitle={Proceedings of the 39th Annual Conference on Neural Information Processing Systems (NeurIPS 2025 D\&B Spotlight)},
  year={2025},
  eprint={2504.21798},
  archivePrefix={arXiv},
  primaryClass={cs.SE},
}
```
