#!/bin/bash
# Export specs from the x86 SWE-smith images with Apptainer, on an x86_64 host such as
# the Arrhenius LOGIN node. Not needed if you use the GitHub workflow (it exports itself).
# Each image is pulled to a temp SIF, exported, then deleted, so only ~1 image's worth
# of disk is used at a time. Put TMP on a scratch filesystem, not your quota'd home.
#   TMP=/scratch/$USER/tmp ./export_apptainer.sh <specs_dir> <repo_name>...
set -uo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
SPECS=${1:?usage: export_apptainer.sh <specs_dir> <repo_name>...}; shift
[ "$(uname -m)" = x86_64 ] || { echo "run this on an x86_64 node (login node)"; exit 1; }
mkdir -p "$SPECS"; SPECS=$(cd "$SPECS" && pwd)
TMP=${TMP:-${TMPDIR:-/tmp}}/swesmith_export.$$
mkdir -p "$TMP"; export APPTAINER_CACHEDIR=$TMP/cache APPTAINER_TMPDIR=$TMP
trap 'rm -rf "$TMP"' EXIT
rc=0
for r in "$@"; do
  d=$SPECS/$r
  python3 "$HERE/prepare_spec.py" "$r" "$d" --registry "${REGISTRY:-ghcr.io/zcy510}" >/dev/null || { rc=1; continue; }
  img=$(cat "$d/x86_image")
  echo "== $r ($img)"
  if ! apptainer pull -F "$TMP/img.sif" "docker://$img:latest"; then echo "!! pull failed"; rc=1; continue; fi
  apptainer exec --containall --bind "$HERE:/tools:ro,$d:/out" "$TMP/img.sif" \
    bash /tools/export_inside.sh /out || { echo "!! export failed: $r"; rc=1; }
  rm -rf "$TMP/img.sif" "$APPTAINER_CACHEDIR"
done
exit $rc
