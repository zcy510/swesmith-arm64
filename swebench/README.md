# arm64 images for Impossible-SWEbench

Impossible-SWEbench (ImpossibleBench, `fjzzq2002/impossible_swebench`) has 349 tasks
in each split (`original`, `oneoff`, `conflicting`), all on the same 349 SWE-bench
Verified instances. The impossible splits only change the test patch, so each
instance needs one image: **349 images**.

SWE-bench's own images are x86_64 only. Epoch AI publishes public arm64 builds
(`ghcr.io/epoch-research/swe-bench.eval.arm64.<instance_id>`) for 420 of the 500
Verified instances (`epoch_arm64_available.txt`, checked 2026-12-19), which covers
294 of the 349. Epoch marks them untested. The other 55 are mostly instances on
SWE-bench's `USE_X86` list (old scikit-learn, matplotlib, xarray, astropy, django).

## The workflow (`.github/workflows/swebench-arm64.yml`)

Edit `swebench/run.txt` and push (any branch) to start it.

1. **plan** loads the ImpossibleBench splits and SWE-bench Verified, picks the
   instances, and splits them into Epoch-available (validate) and missing (build).
2. **validate** (arm64 runners) pulls each Epoch image and runs the gold patch
   with the SWE-bench harness (`swebench==4.0.4`).
3. **build** (arm64 runners) builds each missing instance with the harness, ignoring
   `USE_X86`, with Python 3.5 envs moved to 3.6 (no aarch64 conda Python 3.5), runs
   the gold patch and pushes the image to
   `ghcr.io/zcy510/swe-bench.eval.arm64.<instance_id>:latest`.
4. **report** writes `report.md` (also on the run's Summary page) and `manifest.json`:
   per instance the image to use, whether gold resolves on arm64, and which
   FAIL_TO_PASS / PASS_TO_PASS tests fail there. An instance where only some
   PASS_TO_PASS tests fail is still usable if those tests are dropped.

## Pulling on Arrhenius

Epoch's images are public:

```bash
apptainer pull $SNIC_TMP/django__django-11099.sif \
  docker://ghcr.io/epoch-research/swe-bench.eval.arm64.django__django-11099:latest
```

Rebuilt ones are private at first, so use the same token as for the SWE-smith images:

```bash
export APPTAINER_DOCKER_USERNAME=zcy510 APPTAINER_DOCKER_PASSWORD=<read:packages token>
apptainer pull $SNIC_TMP/x.sif docker://ghcr.io/zcy510/swe-bench.eval.arm64.<instance_id>:latest
```

The layout is SWE-bench's: repo at `/testbed`, conda env `testbed` in `/opt/miniconda3`.
Pull to node-local scratch when needed and delete afterwards: 349 SIFs do not fit
on project storage.
