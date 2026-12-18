"""Write the repo-specific half of a spec dir from profiles.json.

    python3 prepare_spec.py <repo_name> <spec_dir> [--registry ghcr.io/zcy510]

Writes mirror_url, install.sh (the profile's install_cmds), x86_image and
arm64_image into <spec_dir>. The other half (python_version, requirements.txt,
conda_extras.txt, x86_collect.txt) comes from export_inside.sh run in the x86 image.
Prints the arm64 image name. Standard library only.
"""

import argparse
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load_profiles():
    return {p["repo_name"]: p for p in json.loads((HERE / "profiles.json").read_text())}


def arm64_image(p, registry):
    # swebench/swesmith.x86_64.<owner>_1776_<repo>.<sha8> -> <registry>/swesmith.arm64.<owner>_1776_<repo>.<sha8>
    suffix = p["x86_image"].split("swesmith.x86_64.", 1)[1]
    return f"{registry.rstrip('/')}/swesmith.arm64.{suffix}".lower()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("repo_name")
    ap.add_argument("spec_dir")
    ap.add_argument("--registry", default="ghcr.io/zcy510")
    a = ap.parse_args()
    profiles = load_profiles()
    if a.repo_name not in profiles:
        raise SystemExit(f"unknown repo {a.repo_name!r}; see profiles.json")
    p = profiles[a.repo_name]
    d = Path(a.spec_dir)
    d.mkdir(parents=True, exist_ok=True)
    (d / "mirror_url").write_text(p["mirror_url"] + "\n")
    (d / "x86_image").write_text(p["x86_image"] + "\n")
    img = arm64_image(p, a.registry)
    (d / "arm64_image").write_text(img + "\n")
    (d / "install.sh").write_text("\n".join(p["install_cmds"]) + "\n")
    print(img)


if __name__ == "__main__":
    main()
