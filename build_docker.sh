#!/bin/bash
# Build (and optionally push) arm64 images with Docker, e.g. on an Apple-Silicon Mac.
# Needs spec dirs from export_docker.sh / export_apptainer.sh / the workflow artifact.
#   ./build_docker.sh <specs_dir> <repo_name>...        build only
#   PUSH=1 ./build_docker.sh <specs_dir> <repo_name>... build and push to GHCR
#                                                         (after: docker login ghcr.io)
set -uo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
SPECS=${1:?usage: build_docker.sh <specs_dir> <repo_name>...}; shift
REGISTRY=${REGISTRY:-ghcr.io/zcy510}
BASE=${BASE:-$REGISTRY/swesmith.arm64.base:latest}
if ! docker image inspect "$BASE" >/dev/null 2>&1 && ! docker pull "$BASE" 2>/dev/null; then
  echo "== building base image $BASE"
  docker build --platform linux/arm64 -f "$HERE/Dockerfile.base" -t "$BASE" "$HERE" || exit 1
  [ "${PUSH:-0}" = 1 ] && docker push "$BASE"
fi
rc=0
for r in "$@"; do
  d=$SPECS/$r
  [ -f "$d/requirements.txt" ] || { echo "!! no exported spec for $r in $SPECS"; rc=1; continue; }
  img=$(python3 "$HERE/prepare_spec.py" "$r" "$d" --registry "$REGISTRY")
  ctx=$(mktemp -d); cp -r "$d" "$ctx/spec"; cp "$HERE/setup_env.sh" "$ctx/"
  echo "== $r -> $img"
  if docker build --platform linux/arm64 --build-arg "BASE=$BASE" -f "$HERE/Dockerfile.repo" \
       -t "$img:latest" "$ctx" > "$d/build.log" 2>&1; then
    echo "   built. pytest collect: arm64 [$(docker run --rm -v "$HERE:/tools:ro" "$img:latest" bash /tools/smoke_inside.sh | tail -1)]  x86 [$(tail -1 "$d/x86_collect.txt" 2>/dev/null)]"
    [ "${PUSH:-0}" = 1 ] && { docker push "$img:latest" || rc=1; }
  else
    echo "!! build failed, see $d/build.log"; rc=1
  fi
  rm -rf "$ctx"
done
exit $rc
