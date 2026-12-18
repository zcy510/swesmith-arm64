#!/bin/bash
# Runs INSIDE a built arm64 image: pytest collection count, to compare with x86.
export PYTHONDONTWRITEBYTECODE=1
source /opt/miniconda3/etc/profile.d/conda.sh && conda activate testbed
cd /testbed
timeout 900 python -m pytest --collect-only -q -p no:cacheprovider 2>&1 | tail -n 3
