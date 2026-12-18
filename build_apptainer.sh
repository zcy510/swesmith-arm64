#!/bin/bash
# Build arm64 SIFs directly on an Arrhenius GPU node with `apptainer build --fakeroot`
# (only if test_fakeroot.sh says FAKEROOT OK). Needs exported spec dirs (from the
# workflow's "specs" artifact or export_apptainer.sh on the login node).
#   ./build_apptainer.sh <specs_dir> <sif_dir> <repo_name>...
# FROM=docker://ghcr.io/zcy510/swesmith.arm64.base:latest reuses the prebuilt base layer.
set -uo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
SPECS=${1:?usage: build_apptainer.sh <specs_dir> <sif_dir> <repo_name>...}; SIFS=${2:?}; shift 2
[ "$(uname -m)" = aarch64 ] || echo "warning: not on aarch64, the SIF will be $(uname -m)"
mkdir -p "$SIFS"
T=$(mktemp -d "${TMPDIR:-/tmp}/swesmith_build.XXXX"); trap 'rm -rf "$T"' EXIT
export APPTAINER_TMPDIR=$T APPTAINER_CACHEDIR=$T/cache
FROM=${FROM:-docker://ubuntu:22.04}
rc=0
for r in "$@"; do
  d=$(cd "$SPECS/$r" 2>/dev/null && pwd) || { echo "!! no spec for $r"; rc=1; continue; }
  [ -f "$d/requirements.txt" ] || { echo "!! spec for $r not exported yet"; rc=1; continue; }
  python3 "$HERE/prepare_spec.py" "$r" "$d" >/dev/null
  name=$(basename "$(cat "$d/arm64_image")")
  cat > "$T/$r.def" <<DEF
Bootstrap: docker
From: ${FROM#docker://}

%files
  $HERE/base_setup.sh /root/base_setup.sh
  $HERE/setup_env.sh /root/setup_env.sh
  $d /spec

%post
  [ -d /opt/miniconda3 ] || bash /root/base_setup.sh
  export PATH=/opt/miniconda3/bin:\$PATH
  bash /root/setup_env.sh /spec
  echo "source /opt/miniconda3/etc/profile.d/conda.sh && conda activate testbed" > /root/.bashrc

%environment
  export PATH=/opt/miniconda3/bin:\$PATH
DEF
  echo "== $r -> $SIFS/$name.sif"
  if apptainer build --fakeroot -F "$SIFS/$name.sif" "$T/$r.def" > "$d/build.log" 2>&1; then
    apptainer exec "$SIFS/$name.sif" cat /spec/arm64_notes.txt > "$d/arm64_notes.txt" 2>/dev/null
    echo "   built. pytest collect: arm64 [$(apptainer exec --writable-tmpfs --bind "$HERE:/tools:ro" "$SIFS/$name.sif" bash /tools/smoke_inside.sh | tail -1)]  x86 [$(tail -1 "$d/x86_collect.txt" 2>/dev/null)]"
  else
    echo "!! build failed, see $d/build.log"; rc=1
  fi
  rm -rf "$APPTAINER_CACHEDIR"
done
exit $rc
