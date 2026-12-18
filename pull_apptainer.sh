#!/bin/bash
# Pull the arm64 images from GHCR into SIF files on an Arrhenius GPU node.
#   ./pull_apptainer.sh <sif_dir> <repo_name>...   (or ALL for every repo in profiles.json)
# Private packages need a GitHub token with read:packages:
#   export APPTAINER_DOCKER_USERNAME=zcy510 APPTAINER_DOCKER_PASSWORD=<token>
# Each SIF is one file (1-3 GB), so this is light on file-count quota; put <sif_dir>
# on project storage, not home.
set -uo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
SIFS=${1:?usage: pull_apptainer.sh <sif_dir> <repo_name>...|ALL}; shift
REGISTRY=${REGISTRY:-ghcr.io/zcy510}
mkdir -p "$SIFS"
T=$(mktemp -d "${TMPDIR:-/tmp}/swesmith_pull.XXXX"); trap 'rm -rf "$T"' EXIT
export APPTAINER_TMPDIR=$T APPTAINER_CACHEDIR=$T/cache
repos=("$@")
[ "${repos[0]:-}" = ALL ] && mapfile -t repos < <(python3 -c "import json;[print(p['repo_name']) for p in json.load(open('$HERE/profiles.json'))]")
ok=0; bad=0
for r in "${repos[@]}"; do
  img=$(python3 "$HERE/prepare_spec.py" "$r" "$T/spec" --registry "$REGISTRY") || { bad=$((bad+1)); continue; }
  sif=$SIFS/$(basename "$img").sif
  [ -f "$sif" ] && { echo "== $r: already have $sif"; ok=$((ok+1)); continue; }
  echo "== $r <- docker://$img:latest"
  if apptainer pull "$sif" "docker://$img:latest"; then ok=$((ok+1)); else echo "!! pull failed"; bad=$((bad+1)); fi
  rm -rf "$APPTAINER_CACHEDIR"
done
echo "pulled/present: $ok   failed: $bad"
