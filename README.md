# arm64 SWE-smith images for Arrhenius

SWE-smith only publishes x86_64 images (`swebench/swesmith.x86_64.*`), and the
Arrhenius GPU nodes are arm64 (aarch64) with no x86 emulation. These scripts rebuild
SWE-smith's **133 Python repo images** for arm64 with the same layout as the
originals: the repo at `/testbed`, with every task branch, and the conda env `testbed`
at `/opt/miniconda3`. One image per repo covers all of that repo's task instances, so
the ~50k SWE-smith Python tasks need only these 133 images.

## How it works

1. **Export (x86).** Each original x86 image is started once, and we record its
   exact Python version, every pip package pin (`requirements.txt`), any non-Python
   conda packages (`conda_extras.txt`) and how many tests `pytest --collect-only`
   finds (`x86_collect.txt`). This is the "spec" for the repo.
2. **Rebuild (arm64).** Starting from Ubuntu 22.04 + Miniconda (aarch64), we clone
   the repo's SWE-smith mirror into `/testbed`, create the env with the same Python,
   install the same pins and then run the repo's own install commands from SWE-smith.
   If an exact pin has no arm64 build, it falls back to the newest version and writes
   that to `/spec/arm64_notes.txt` inside the image.
3. **Check.** `pytest --collect-only` in the new image should find the same number of
   tests as on x86. The report marks each repo ✅ (same), ⚠️ (differs) or ❌ (failed).
4. **Use.** Pull each image on a GPU node as a single `.sif` file.

**Tested so far** (arm64 under emulation, 2026-12-18): `pallets__click` (634/634
tests collected, same as x86) and `scrapy__scrapy` (3258/3258, needs apt packages),
both with every pin installed exactly. The x86 export also worked for pandas, hydra
and pipdeptree. The pilot run on real arm64 machines gives the actual success rate.

## Which route to take

| Route | Where it builds | Good for |
|---|---|---|
| **A. Apptainer fakeroot** | the GPU node itself | everything, if step 0 says it works; nothing to upload |
| **B. GitHub Actions** (recommended) | GitHub's free arm64 machines, pushes to GHCR | the full 133 repos, in parallel |
| **C. Docker on your Mac** | Apple-Silicon Mac | debugging one repo that failed |

### Step 0: test fakeroot on a GPU node (5 minutes)

Clone this repo on Arrhenius first: `git clone https://github.com/zcy510/swesmith-arm64 ~/swesmith-arm64`.

```bash
srun -A ehpc-aif-2026pg01-1268-gpu -p gpu --gpus 1 -t 00:30:00 --pty bash
cd ~/swesmith-arm64
./test_fakeroot.sh
```

If it prints `FAKEROOT OK`, route A works. Either way, route B works too.

## Route B: GitHub Actions (start here)

You only need a browser for this.

1. **Check Actions is on.** Open https://github.com/zcy510/swesmith-arm64/actions.
   On a new repo it's on by default.
2. **Start a build.** Either click `swesmith-arm64`, then *Run workflow* (leave the
   repo list empty to use `build_list.txt`), or edit `build_list.txt` on GitHub and
   commit: any change to that file starts a build. It starts as the 10-repo pilot.
3. **Watch it.** Actions tab, then the `swesmith-arm64` run. Per repo, an x86 job
   exports the spec and an arm64 job builds, tests and pushes the image. When it
   finishes, the run's **Summary** page shows the report table. The `report` artifact
   has the per-repo notes and build logs, and `specs-all` has every exported spec.
4. **Full build.** Replace the repo list in `build_list.txt` with the single word `ALL`
   and commit. That's 133 × 2 jobs, 20 at a time. Expect a few hours.

Images land at `ghcr.io/zcy510/swesmith.arm64.<owner>_1776_<repo>.<sha8>:latest`
(see your GitHub profile, Packages tab). They are private at first.
GitHub's container registry is currently free for this, private or public.

### Pulling them on Arrhenius

Private packages need a token. Create a classic token with only `read:packages` at
https://github.com/settings/tokens, then on a GPU node:

```bash
export APPTAINER_DOCKER_USERNAME=zcy510 APPTAINER_DOCKER_PASSWORD=<the token>
cd ~/swesmith-arm64
./pull_apptainer.sh /path/on/project/storage/swesmith_sifs pallets__click.fde47b4b   # one repo
./pull_apptainer.sh /path/on/project/storage/swesmith_sifs ALL                       # all
```

Each SIF is one 1–3 GB file, so it barely touches your file-count quota. Put the
directory on project storage rather than `/home`. The pull script cleans its cache
after each image.

## Route A: build on the GPU node (only if step 0 said FAKEROOT OK)

The GPU node can't run the x86 images, so the specs come from elsewhere: either the
`specs-all` artifact of a workflow run (unzip it into `specs/`), or the login node,
which is x86:

```bash
# login node (x86): export specs, one image at a time, temp files on scratch
TMP=/path/to/scratch ./export_apptainer.sh specs $(grep -v '^#' pilot_repos.txt)
# GPU node (arm64): build SIFs from those specs
./build_apptainer.sh specs /path/on/project/storage/swesmith_sifs $(grep -v '^#' pilot_repos.txt)
```

Each build prints the arm64 and x86 test counts side by side. Logs and notes go to
`specs/<repo>/build.log` and `specs/<repo>/arm64_notes.txt`.

## Route C: Docker on an Apple-Silicon Mac

Docker Desktop builds arm64 natively. You need a spec first (from `specs-all`, or
`./export_docker.sh specs <repo>`; Docker Desktop can run the x86 image under
emulation for that).

```bash
./build_docker.sh specs pallets__click.fde47b4b                      # build + test only
echo <token with write:packages> | docker login ghcr.io -u zcy510 --password-stdin
PUSH=1 ./build_docker.sh specs pallets__click.fde47b4b               # build + push
```

## Using an image

SIFs are read-only. Run tasks with a writable layer, for example:

```bash
apptainer exec --writable-tmpfs --pwd /testbed img.sif bash -lc \
  'git checkout <instance_id> && source /opt/miniconda3/bin/activate testbed && pytest ...'
```

`--writable-tmpfs` is small (64 MB by default). For heavier writes use
`--overlay overlay.img` or build a sandbox with `apptainer build --sandbox`.

## Files

| File | What it does |
|---|---|
| `profiles.json` | the 133 SWE-smith Python repos: commit, install commands, image names (`gen_profiles.py` regenerates it) |
| `pilot_repos.txt`, `build_list.txt` | the pilot list; what the workflow builds |
| `export_inside.sh` | runs inside an x86 image and writes the spec |
| `export_docker.sh`, `export_apptainer.sh` | run that export with Docker (Actions, Mac) or Apptainer (login node) |
| `prepare_spec.py` | adds the repo's mirror URL, install commands and image names to a spec |
| `base_setup.sh`, `Dockerfile.base` | Ubuntu 22.04 + Miniconda base |
| `setup_env.sh`, `Dockerfile.repo` | per-repo build from a spec |
| `build_docker.sh`, `build_apptainer.sh` | build with Docker or Apptainer fakeroot |
| `smoke_inside.sh`, `report.py` | test count inside an image; report table |
| `test_fakeroot.sh`, `pull_apptainer.sh` | GPU-node fakeroot test; pull from GHCR to SIF |
| `.github/workflows/swesmith-arm64.yml` | the GitHub Actions workflow |

Only SWE-smith's Python repos are covered. Its other languages, R2E-Gym and SWE-Gym
use different image layouts (or one image per task) and are out of scope here.
