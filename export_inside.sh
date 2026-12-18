#!/bin/bash
# Runs INSIDE an x86_64 SWE-smith image (via docker run or apptainer exec).
# Dumps what is needed to rebuild the same Python environment on arm64.
#   bash export_inside.sh <out_dir>
set -uo pipefail
OUT=${1:?usage: export_inside.sh <out_dir>}
mkdir -p "$OUT"
export PYTHONDONTWRITEBYTECODE=1
source /opt/miniconda3/etc/profile.d/conda.sh
conda activate testbed || { echo "no testbed env in image" >&2; exit 1; }

python -c 'import platform; print(platform.python_version())' > "$OUT/python_version"
conda env export -n testbed --no-builds > "$OUT/conda_env.yml" 2>/dev/null || true
conda list -n testbed --json > "$OUT/conda_list.json"
# name==version for everything pip sees, minus editable installs (the repo itself)
pip list --exclude-editable --format=freeze 2>/dev/null > "$OUT/pip_freeze.txt"
pip list --editable --format=freeze 2>/dev/null > "$OUT/editable.txt" || true

# requirements.txt = pip_freeze minus pip itself.
# conda_extras.txt = conda packages that are not plain Python packages pip can install
# and are not part of a bare conda python env (e.g. graphviz binaries, libxml2).
python - "$OUT" <<'PY'
import json, re, sys, pathlib
out = pathlib.Path(sys.argv[1])
norm = lambda s: re.sub(r"[-_.]+", "-", s).lower()
freeze = [l.strip() for l in (out / "pip_freeze.txt").read_text().splitlines() if "==" in l]
pip_names = {norm(l.split("==")[0]) for l in freeze}
(out / "requirements.txt").write_text(
    "".join(l + "\n" for l in freeze if norm(l.split("==")[0]) != "pip"))
BASE = set("""_libgcc_mutex _openmp_mutex bzip2 ca-certificates ld_impl_linux-64 libffi
libgcc-ng libgcc libgomp libstdcxx-ng libstdcxx libuuid ncurses openssl pip python
readline setuptools sqlite tk tzdata wheel xz zlib libzlib libnsl libxcrypt expat
libmpdec libsqlite liblzma libexpat libedit krb5 libcxx python_abi""".split())
extras = []
for p in json.loads((out / "conda_list.json").read_text()):
    if p.get("channel") == "pypi" or p["name"] in BASE or norm(p["name"]) in pip_names:
        continue
    extras.append(f'{p["name"]}={p["version"]}')
(out / "conda_extras.txt").write_text("".join(e + "\n" for e in extras))
PY

# Baseline for the smoke test: how many tests pytest collects on x86.
if [ -d /testbed ]; then
  cd /testbed
  git rev-parse HEAD > "$OUT/x86_head" 2>/dev/null || true
  timeout 900 python -m pytest --collect-only -q -p no:cacheprovider > "$OUT/x86_collect_full.txt" 2>&1 || true
  tail -n 3 "$OUT/x86_collect_full.txt" > "$OUT/x86_collect.txt"
  rm -f "$OUT/x86_collect_full.txt"
fi
echo "exported: python $(cat "$OUT/python_version"), $(wc -l < "$OUT/requirements.txt") pip pins, $(wc -l < "$OUT/conda_extras.txt") conda extras"
