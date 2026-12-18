# Setup

> **Track A: RC3 baseline.** These guides describe commit `f14b921` (SolarLab RC3) in this repository. Anything they name is tracked here, unless the text marks it as a private prerequisite. A clone does not include those prerequisites.

## Choose a mode

| Mode | Where you work | Needs | Can do | Cannot do |
| --- | --- | --- | --- | --- |
| **Mac offline Studio** | A Mac with a WebGL 2 browser | A built `SolarLab-Studio.html`, from the owner's private package or your own private build | Browse the three farms, export CSV and ZIP files | Isaac Sim, ROS 2, rebuilding the map (no data in a clone) |
| **SSH to a Linux workstation** | A terminal session over SSH with key authentication | The workstation checkout and its private data | Headless runs (`--check`, `--out`), CSV exports, background jobs | Any window. Without `--out` or `--check`, `studio/isaac-map.sh` exits 2 when there is no display |
| **Linux native GUI** | An Ubuntu desktop with an NVIDIA GPU and a display | Isaac Sim 5.1, ROS 2 Humble, private assets | Interactive stage, live SLAM with RViz | Nothing extra |
| **Headless Linux** | A GPU host with no display | The same as the GUI mode | Stills, RGB-D pilot frames, live SLAM with `--out` or `--check` | Interactive driving |

Isaac Sim 5.1 and the robot runs are Linux with an NVIDIA GPU in this setup. The Mac path is the browser Studio only.

## Track A: what a clone gives you

A clone of this repository contains the source, configuration, the Studio source, the energy model, the tests and the documentation. It does **not** contain:

- `data/` (site scans, USDZ assets, textures, built maps, generated inputs),
- `runs/` and `results/` (outputs and history),
- `.local/` (Python environments with USD, the FAST-LIO2 build, the GPU lock),
- `studio/node_modules/` and `studio/dist/`, which you create with `npm ci` and `npm run build`,
- the Isaac Sim installation and the ROS 2 overlay.

Those are listed in `.gitignore`. Without them the Studio HTML cannot be built and no Isaac command can run.

## Python energy model (CPU)

Works on any Track A clone with Python 3.12 (the pinned packages are in `requirements.txt`).

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest -q test_sim.py
python sim.py --help
```

Expected: `9 passed` from pytest, and `sim.py --help` lists `--config`, `--seed` and `--out`. The workstation ran the same test with an equivalent pinned environment (Python 3.12.16, pandas 2.2.3, pvlib 0.16.1) and got `9 passed in 2.16s`. This page does not show a clone run.

Use `python sim.py --config configs/farm.yaml --seed 100 --out data/my-study` for a full run. It writes into `--out` and creates the folder. Treat the full run as heavier than the tests.

## Standalone Studio (Node, no Python)

The `studio/` package is separate from the Maps Studio. It needs Node 24 and npm.

```bash
cd studio
npm ci                                  # one-time download of pinned dependencies (three, fflate, esbuild, prettier)
npm test                                # 18 tests; expect 18 pass, 0 fail
npm run build                           # writes studio/dist/SolarLab-Studio.html
mkdir -p ../runs/studio
node cli.js default ../runs/studio/sample.zip   # refuses to overwrite an existing file
cd ..
python3 studio/verify.py runs/studio/sample.zip
```

On the workstation `node --test test.js` (the same suite `npm test` runs) passed 18 of 18. The default seed-100 export printed `PASS d756f84e339d1074c016 4392 panel records 3.096734 kWh AC`. The Studio engine and CLI are byte-identical on both tracks, so the same command should give the same run ID on Track A; that is not yet verified on a clone. `verify.py` uses only the Python standard library.

## Maps Studio (offline HTML)

The Maps Studio HTML is built from private inputs. The clone has the source (`maps/studio.html`, `maps/web.mjs`, `maps/studio.mjs`) but not the inputs.

1. Put the built stage and site folders in place as described in [Maps, Studio and exports](maps-and-studio.md#build-the-maps-studio-html) (private data).
2. Install the Studio npm dependencies once: `cd studio && npm ci`. `maps/web.mjs` bundles from `studio/node_modules`.
3. Build with a new output folder: `node maps/web.mjs OUT`. It writes `OUT/SolarLab-Studio.html` and refuses to overwrite it. That file has the same name as the standalone Studio build; see [two Studios](maps-and-studio.md#two-studios-one-file-name).

Open the HTML in a recent Chromium browser with WebGL 2 and hardware acceleration on. Double-click it or use Finder, Open With. No server or network is needed. If the panel says WebGL 2 is unavailable, turn on hardware acceleration and restart the browser.

## Isaac Sim, ROS 2 and private prerequisites (Linux)

| Item | Expected location or setting | Used by |
| --- | --- | --- |
| Isaac Sim 5.1 standalone | `$HOME/isaac-sim/isaac-sim-standalone-5.1.0-linux-x86_64`, or set `ISAAC_PYTHON` | `studio/isaac-map.sh`, `studio/isaac-slam.sh`, `v8/kit.sh` |
| NVIDIA GPU and driver | Works with Isaac Sim 5.1 | All Isaac runs |
| ROS 2 Humble | `/opt/ros/humble`, plus the overlay in `.local/rosinstall` and `.local/overlay` | `twin/env.sh`, `studio/isaac-slam.sh --rviz` |
| FAST-LIO2 build | `.local/v6/fast/fastlio_mapping` (built locally, not in git) | `studio/isaac-slam.sh` |
| Python with USD and OpenCV | `.local/v8/bin/python` | `studio/isaac-map.sh`, `python -m maps.build`, `python -m maps.studio`, `python -m maps.observe` |
| Node 24 | On `PATH`, and `/usr/bin/node` | `maps/runtime.mjs` (native weather) |
| Private map data | `data/maps/rc3/` and the site folders listed in `configs/maps.yaml` | Everything that opens a map |

`twin/env.sh` sources ROS Humble and the local overlay. Set the same `ROS_DOMAIN_ID` in every terminal that talks to the SLAM run.

## Guards that stop runs

Several scripts stop with exit code 75 for workstation reasons:

- `runs/usage-hold/PAUSED` exists: the scripts exit 75 before any work starts.
- `.local/gpu.lock` is held by another GPU job: `studio/isaac-slam.sh` prints "Another SolarLab GPU job holds the lock." and exits 75.

Do not delete these files to get past a failure. Ask the workstation owner, then retry when the job has finished.

## Common first commands

```bash
bash studio/isaac-map.sh --check          # loads each map in turn and exits; needs the GPU and private stage
bash studio/isaac-map.sh europe           # opens a window; needs DISPLAY
```

The second command opens a window. Without `DISPLAY` it exits 2 and prints "Launch from the ZBOX graphical desktop." That message names the workstation; any graphical session with `DISPLAY` set works. Neither command was run in this documentation pass, because it needs the GPU and the private stage.
