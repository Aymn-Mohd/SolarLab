# SolarLab `v1.0.0` — Sealed Stable Release (20 December 2026)

> **Status:** Frozen, sealed stable release of the standalone SolarLab simulation platform. No further feature updates will be added to this release branch. Multimodal AI model research (`SolarFusion-MM`) and thesis evaluation continue separately while keeping sealed test seeds `0–4` untouched.

## What Is Included in `v1.0.0`

- **Three NVIDIA Isaac Sim 5.1 solar-park environments** unified under `/World` USD `map` variants:
  - **Al Maktoum Desert (`sand`):** 576 framed modules, 12 rows (`316.8 kWp`), 228.9 m route.
  - **Agrisolar v2 (`agri`):** 200 elevated framed modules, 5 rows (`110.0 kWp`), 4 crop stages, 4K PBR furrows/grass & HDRI skies, 188.4 m route.
  - **Europe (`europe`):** 10,824 modules, 24 rows (`2.435 MWp`), sloped terrain with 4K Poly Haven `grass_ground` PBR, 234.8 m route.
- **UGV Ratel X 6×6 rover** with PhysX collision/obstacle-stop verification, realistic wheel-slip & gyro-bias odometry profiles (`nominal` / `stressed`), prior-map LiDAR `SolarParkLocalizer`, and live ROS 2 Humble + FAST-LIO2 / ORB-SLAM3 / KISS-ICP / VPR evaluation pipelines.
- **Coupled PVWatts/SAPM + 4,096-parcel dust transport + cell-resolved CEC bypass-diode physics**, plus optional live **Open-Meteo + CAMS** weather integration (`--live-weather`, `--live-hour`).
- **CPU energy & cleaning simulator (`sim.py`, `solar/`, `v3/`)** and **Standalone WebGL 2 Studio (`studio/`)** runnable on any machine with zero GPU or private assets.
- **Engineering review fixes (20 December 2026, commit `4e4b711`):**
  - Tightened nightly energy replay verification (`solar/io.py`) so shifted nightly charges fail even if cumulative energy sums balance.
  - Hardened holdout guards (`tools/power.py`, `v88/power.py`) against invalid seed inputs and optimized Python (`-O`).
  - Preserved the diagnostic RQ3 oracle untouched (`v3/rq3.py`).
  - Isolated the legacy NVIDIA 580.178 library workaround (`private.sh`, `isaac.sh`, `gpucheck.sh`, `v3/gpu.sh`) so native driver `580.196.07` passes without NVML mismatch.
- **Post hoc diagnostic studies & benchmark report updates (`docs/paper/SOLARLAB_BENCHMARK_REPORT.md` §7, `docs/paper/tables.tex`, `docs/reports/`):**
  - ORB-SLAM3 diagnosis (TUM fr1/xyz `0.010 m` RGB-D / `0.011 m` mono; loop closing off `0.09–0.26 m` on Sand/Agri; legacy Europe 7–8 maps at `0.03–0.04 m`; Europe mono fails at `6.1–13.5 m`).
  - Two-way VPR database across 15 layouts (BoQ reverse R@1 `0.3% → 94.1%`, WRR `97.9% → 2.6%`; forward cost `96.2% → 88.6%`).
  - Wheel+gyro odometry stress (`9.1–12.2%` stressed drift; `3.2–13.0%` live PhysX drift; `SolarParkLocalizer` holds `0.09–0.54 m` / `0.15–0.82 m`).
  - 1,038-case edge-band dust profile sweep (`1.02–10.5×` `full72`, `1.02–7.8×` `half144`; `0/36` bypass diodes active in all 564 uniform-across-modules cases).
  - Sand v2 576-module re-render (FAST-LIO2 degenerates to `12.54 m` ATE vs `0.063 m` on legacy 60-module Sand; `SolarParkLocalizer` `0.246 m`; BoQ Day/Low-Sun WRR `0.0%`).
  - Accompanied by sealed journal manuscript **`SolarLab_journal_v4_4.pdf`** (20 pages, 68 citations, zero overfull boxes, 100% embedded fonts, Overleaf ZIP verified offline with Tectonic).

## Clean-Clone Installation & Reproducibility Verification (20 December 2026)

All checks below were executed on a **fresh clone** from `https://github.com/Aymn-Mohd/SolarLab.git`:

| Check | Environment | Result |
|---|---|---|
| CPU simulator clean install (`pip install -r requirements.txt`) | Ubuntu 22.04, fresh Python `3.12.16` venv | `pytest -q test_sim.py`: **9 passed in 0.65s** |
| Two-process determinism (`PYTHONHASHSEED=1` vs `2`, `sim.py --seed 100`) | Ubuntu 22.04, fresh Python `3.12.16` venv | **PASS** — 5/5 output files byte-identical (SHA-256) |
| Standalone Studio clean install (`npm ci && npm test && npm run build`) | macOS (Node `v20.18.0`) & Ubuntu 22.04 (Node `v24`) | **19/19 tests pass**; `verify.py`: **`PASS d756f84e339d1074c016 4392 panel records 3.096734 kWh AC`** (identical across OSes) |
| Frozen experiment integrity (`sha256sum -c v3/freeze.sha256`) | Clean clone + read-only ZBOX private fixtures | **18/18 PASS** |
| Full pytest verification suite | Clean clone + read-only ZBOX private fixtures | **156 passed in 81.22s** |
| Engineering & research evaluation loop (`tools/eval_loop.py --stage dev`) | Clean clone + read-only ZBOX private fixtures | **77/77 engineering PASS**; 6/7 research PASS (expected light-dust brightness note retained) |
| Independent v1 dataset audit (`python -m tools.audit`) | Clean clone + read-only ZBOX private fixtures | **3,006,720 hourly records audited**, `max_wh_error = 1.78e-15` |
| Native GPU check (`bash gpucheck.sh`) | Ubuntu 22.04, RTX 4070 Laptop, driver `580.196.07` | **PASS** — `GPU 0: NVIDIA GeForce RTX 4070 Laptop GPU` |
| Sealed thesis test seeds `0–4` | All hosts | **Untouched** |

## Quick Clean-Clone Reproduction

```bash
git clone --branch v1.0.0 https://github.com/Aymn-Mohd/SolarLab.git
cd SolarLab

# 1. CPU energy simulator (Python 3.12)
python3.12 -m venv .venv && source .venv/bin/activate
python -m pip install -r requirements.txt pytest
python -m pytest -q test_sim.py

# 2. Standalone Studio (Node 20+)
cd studio && npm ci && npm test && npm run build
mkdir -p ../runs/studio && node cli.js default ../runs/studio/sample.zip
cd .. && python3 studio/verify.py runs/studio/sample.zip
```

Workstation reproduction (requiring private ZBOX fixtures under `data/`, `runs/`, `.baseline/`, and `.local/`):

```bash
sha256sum -c v3/freeze.sha256
.cpu/bin/python -m pytest -q -rs test_sim.py tests v3/test_*.py tools/test_power.py tools/test_regression.py v8/energy/tests v8/farm/tests v88/test_layout.py
.cpu/bin/python tools/eval_loop.py --stage dev
.cpu/bin/python -m tools.audit
bash gpucheck.sh
```

## Pinned Internal Package Versions (Do Not Change)

- `pyproject.toml`: `solarlab-energy == 0.3.0` (pinned by `solar/io.py`, `v3/install.sh`, `v3/package.py`).
- `studio/package.json` / `studio/engine.js`: `0.7.0-dev` / `0.7-dev` (pinned by `studio/kimber.test.js` and archive manifests).
- Repository release tag: **`v1.0.0`**.

## Licence & Scope

SolarLab source code is licensed under **MIT** (`LICENSE`). All simulation results are synthetic and uncalibrated against physical hardware. Third-party assets (`maps/CREDITS.md`), weather feeds (Open-Meteo/CAMS, CC-BY-4.0), external software (Isaac Sim 5.1, ROS 2 Humble, FAST-LIO2), model weights, and generated datasets retain their respective licences and remain excluded from the public repository.
