#!/bin/bash
# Builds the repo environment inside the arm64 image, from a spec dir made by
# prepare_spec.py + export_inside.sh. Same layout as the x86 SWE-smith images:
# repo at /testbed (all task branches), conda env "testbed".
#   bash setup_env.sh [spec_dir]      (default /spec)
# Anything that had to deviate from the x86 env is written to <spec_dir>/arm64_notes.txt.
set -uxo pipefail
SPEC=${1:-/spec}
NOTES=$SPEC/arm64_notes.txt
: > "$NOTES"
note() { echo "$*" | tee -a "$NOTES"; }
die() { note "FATAL $*"; exit 1; }

source /opt/miniconda3/etc/profile.d/conda.sh
git clone -o origin "$(cat "$SPEC/mirror_url")" /testbed || die "git clone failed"
cd /testbed

PYV=$(cat "$SPEC/python_version")
if ! conda create -n testbed "python=$PYV" -y; then
  note "PYTHON $PYV not available for this arch, using ${PYV%.*}"
  conda create -n testbed "python=${PYV%.*}" -y || die "conda create failed"
fi
conda activate testbed

# Non-Python conda packages (system libs/binaries). Exact version, then any version.
if [ -s "$SPEC/conda_extras.txt" ]; then
  while read -r spec; do
    [ -z "$spec" ] && continue
    conda install -y "$spec" && continue
    if conda install -y "${spec%%=*}"; then note "CONDA_UNPINNED $spec"; else note "CONDA_SKIPPED $spec"; fi
  done < "$SPEC/conda_extras.txt"
fi

# Builds from source (sdists, `pip install -e .`) get fresh build backends in an
# isolated env, newer than when the x86 image was built. Pin them back:
# setuptools/wheel to the x86 env's versions (newer setuptools has no pkg_resources),
# flit_core<4 (4.x rejects the old [tool.flit.metadata] table).
grep -iE '^(setuptools|wheel)==' "$SPEC/requirements.txt" > /tmp/build_constraints.txt
echo 'flit_core<4' >> /tmp/build_constraints.txt
export PIP_BUILD_CONSTRAINT=/tmp/build_constraints.txt

# Python packages: exact pins from the x86 env, all at once (--no-deps: the list is
# already the full closure). If that fails, one by one, falling back to unpinned.
if ! pip install --no-deps -r "$SPEC/requirements.txt"; then
  note "BULK_INSTALL_FAILED, retrying one by one"
  while read -r line; do
    [ -z "$line" ] && continue
    pip install --no-deps "$line" && continue
    env -u PIP_BUILD_CONSTRAINT pip install --no-deps "$line" && { note "BUILT_WITHOUT_SETUPTOOLS_PIN $line"; continue; }
    name=${line%%==*}
    if env -u PIP_BUILD_CONSTRAINT pip install --no-deps "$name"; then note "PIN_FAILED_UNPINNED $line -> $(pip show "$name" 2>/dev/null | awk '/^Version/{print $2}')"
    else note "PIP_SKIPPED $line"; fi
  done < "$SPEC/requirements.txt"
fi

# The profile's own install commands (pip install -e ., apt-get ..., etc.), as on x86.
set -e
source "$SPEC/install.sh"
set +e

pip check > /tmp/pipcheck.txt 2>&1 || { note "PIP_CHECK_ISSUES"; sed 's/^/  /' /tmp/pipcheck.txt >> "$NOTES"; }
conda clean -afy >/dev/null 2>&1 || true
pip cache purge >/dev/null 2>&1 || true
note "DONE python=$(python -c 'import platform;print(platform.python_version())') arch=$(uname -m)"
