#!/bin/bash
# 5-minute test: can this node build images itself with `apptainer build --fakeroot`?
# Run on an Arrhenius GPU node (inside srun/salloc). If it prints FAKEROOT OK, you can
# use build_apptainer.sh there and skip Docker, GitHub Actions and GHCR entirely.
set -u
echo "host: $(hostname)  arch: $(uname -m)  apptainer: $(apptainer --version 2>&1)"
echo "user namespaces: $(cat /proc/sys/user/max_user_namespaces 2>/dev/null)"
echo "subuid entry: $(grep "^$(id -un):" /etc/subuid 2>/dev/null || echo none)"
T=$(mktemp -d "${TMPDIR:-/tmp}/fakeroot_test.XXXX"); trap 'rm -rf "$T"' EXIT
export APPTAINER_TMPDIR=$T APPTAINER_CACHEDIR=$T/cache
cat > "$T/test.def" <<'DEF'
Bootstrap: docker
From: ubuntu:22.04
%post
  export DEBIAN_FRONTEND=noninteractive
  apt-get update && apt-get install -y --no-install-recommends git ca-certificates python3-pip
  git --version && pip3 --version
  touch /root/written_as_root
DEF
if apptainer build --fakeroot "$T/test.sif" "$T/test.def" > "$T/build.log" 2>&1 \
   && apptainer exec "$T/test.sif" ls /root/written_as_root >/dev/null 2>&1; then
  echo "FAKEROOT OK: apptainer can build images on this node (apt-get as root works)."
else
  echo "FAKEROOT FAILED. Last lines of the build log:"; tail -n 20 "$T/build.log"
  echo "Use the GitHub Actions route (README step 2) instead."
fi
