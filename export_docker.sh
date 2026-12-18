#!/bin/bash
# Export specs from the x86 SWE-smith images with Docker, on any x86_64 machine
# (the GitHub workflow uses this). For each repo: pull, export, delete the image.
#   ./export_docker.sh <specs_dir> <repo_name>...
set -uo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
SPECS=${1:?usage: export_docker.sh <specs_dir> <repo_name>...}; shift
mkdir -p "$SPECS"; SPECS=$(cd "$SPECS" && pwd)
rc=0
for r in "$@"; do
  d=$SPECS/$r
  python3 "$HERE/prepare_spec.py" "$r" "$d" --registry "${REGISTRY:-ghcr.io/zcy510}" >/dev/null || { rc=1; continue; }
  img=$(cat "$d/x86_image")
  echo "== $r ($img)"
  if ! docker pull --platform linux/amd64 "$img"; then echo "!! pull failed: $img"; rc=1; continue; fi
  docker run --rm --platform linux/amd64 -v "$HERE:/tools:ro" -v "$d:/out" "$img" \
    bash /tools/export_inside.sh /out || { echo "!! export failed: $r"; rc=1; }
  docker rmi -f "$img" >/dev/null 2>&1 || true
done
exit $rc
