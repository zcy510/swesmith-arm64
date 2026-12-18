#!/bin/bash
# Base layer for every arm64 SWE-smith image. Mirrors swebench's _DOCKERFILE_BASE_PY
# (Ubuntu 22.04 + Miniconda py311_23.11.0-2) with the aarch64 Miniconda installer.
set -euxo pipefail
export DEBIAN_FRONTEND=noninteractive TZ=Etc/UTC
apt-get update
apt-get install -y wget git build-essential libffi-dev libtiff-dev python3 python3-pip \
  python-is-python3 jq curl locales locales-all tzdata
rm -rf /var/lib/apt/lists/*
ARCH=$(uname -m)   # aarch64 on arm64, x86_64 otherwise
wget -q "https://repo.anaconda.com/miniconda/Miniconda3-py311_23.11.0-2-Linux-${ARCH}.sh" -O /tmp/miniconda.sh
bash /tmp/miniconda.sh -b -p /opt/miniconda3
rm /tmp/miniconda.sh
export PATH=/opt/miniconda3/bin:$PATH
conda init --all
conda config --append channels conda-forge
id nonroot >/dev/null 2>&1 || adduser --disabled-password --gecos 'dog' nonroot
