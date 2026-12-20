# Status and limits

> **Track A: RC3/RC4 baseline.** These guides describe the SolarLab RC3 layout (commit `f14b921`) plus the RC4 / Final Revision changes in this repository. Anything they name is tracked here, unless the text marks it as a private prerequisite. A clone does not include those prerequisites.

Read this page before you cite a number. Synthetic results are model outputs. They are not measurements, and they do not show field accuracy.

## What is implemented, experimental or unavailable

**Implemented** means the code runs and this pass checked the stated evidence. **Experimental** means the code exists, but its outputs are not reviewed or are known to be weak. **Unavailable** means it needs something this checkout does not provide.

| Area | Status | Evidence in this pass |
| --- | --- | --- |
| CPU energy model, `sim.py` | Implemented & clean-clone verified | `test_sim.py`: 9 passed in 0.65s on fresh Python 3.12.16 venv from clean clone; two-process seed-100 determinism 5/5 byte-identical |
| Standalone Studio 0.4 CLI, `studio/cli.js` | Implemented & clean-clone verified | 19 of 19 node tests passed on clean clones (macOS Node v20 & Ubuntu Node v24). Seed-100 default ZIP verified by `verify.py`: `PASS d756f84e339d1074c016 4392 panel records 3.096734 kWh AC` |
| `verify.py` for Studio ZIPs | Implemented | Ran on the seed-100 ZIP above |
| RC3 maps config and layout counts | Implemented | `configs/maps.yaml`; `inputs.json` counts 576/12 (sand), 10,824/24 (Europe), 200/5 (agri) |
| Maps Studio HTML build (`maps/web.mjs`) | Implemented, needs private inputs | Not run on a clone. Needs `inputs.json` and `studio/node_modules` |
| Day export (`maps/days.mjs`) | Implemented | Historical RC1 output on the workstation. The row example ran on it. RC3 run not done (CPU heavy) |
| All-row example (`examples/rows_example.py`) | Implemented | Passed on the historical Europe export (24 rows, 10,824 modules) |
| Snapshot export (`maps/samples.mjs`) | Fixed for RC3/RC4 | Asserts sand 576/12, agri 200/5, europe 10,824/24 and detects legacy RC1 inputs. Syntax-checked only, not re-run end to end on RC4 inputs |
| Isaac stage and driver (`studio/isaac-map.sh`, `v88/drive.py`) | Implemented, needs Isaac 5.1 and GPU | Not run in this pass |
| Live SLAM (`studio/isaac-slam.sh`, `maps/live_slam.py`) | Experimental | Not run in this pass |
| Live weather (`--live-weather`, `--live-hour`; Open-Meteo + CAMS) | Experimental | Needs internet. Not run in this pass. Weather feeds real sky data into synthetic physics, so outputs remain uncalibrated |
| Recorded sensor bag (`maps/bag.sh`, `maps/bag.py`) | Implemented, needs ROS 2 Humble and private snapshots | Not run in this pass |
| RTX pilot RGB-D (`drive.py --pilot`) | Experimental | Not run in this pass |
| Europe patrol (`maps/drive_farm.py`) | Experimental | Not run in this pass |
| Dust and soiling laws | Experimental | Modelling assumptions. Not calibrated |
| Benchmark paper tables and figures (`docs/paper`) | Historical evidence | Earlier runs. Not regenerated here |
| Field calibration of the simulator | Unavailable | None in this checkout |
| Physical rover or panel data | Unavailable | None in this checkout |
| Source licence | Implemented | MIT for SolarLab source (root `LICENSE`). Third-party assets, weather feeds and external software keep their own licences (see below) |

## RC3 versus historical

Use the RC3/RC4 column for new work. The historical column is kept so older files still make sense.

| Item | Historical (RC1) | RC3/RC4 |
| --- | --- | --- |
| Sand modules and rows | 60 modules, 5 rows (old day export, old snapshot asserts) | 576 modules, 12 rows (`dubai-100-mature`) |
| Agri modules and rows | 90 modules, 3 rows | 200 modules, 5 rows (`agrisolar-100-mature`) |
| Europe modules and rows | 10,824 modules, 24 rows | Same. The layout hash `546f808f…` matches |
| Config source of stage | `data/maps/rc1` | `data/maps/rc3` (`configs/maps.yaml` `out`) |
| `maps/prepare.py` | Built the RC1 release (`profile: maps-rc1`, read `data/maps/v6`) | Defaults to `profile: maps-rc4`; `--src` defaults to `data/maps/rc3` if present, else `data/maps/v6` |
| Export manifest `profile` | `Maps RC1` | `Maps RC4` (written by `maps/model.mjs`) |
| Maps Studio title | `SolarLab \| Maps RC1` | `SolarLab \| Maps RC4` (`maps/studio.html`) |
| `README.md` map table | Sand listed as 60 panels | Sand is 576 modules in 12 rows |
| `docs/data_schema.md` | 0.5–0.8 twin and sensor contract for the Gazebo and RTX pipeline | Not the Maps export schema. Use [Maps, Studio and exports](maps-and-studio.md#ids-units-and-schema) |
| Historical development notes (`docs/v06.md`, `docs/v07.md`, `docs/v08.md`) | Earlier development notes | Kept for provenance |

## Stale items (status after RC4)

Items 1 to 4 and 6 to 8 are in the tracked source. They were found while writing these guides and are left for the owner to decide. Item 5 was a documentation error and is corrected in this revision of the root `README.md`:

1. `maps/samples.mjs`: fixed. It asserts the RC3/RC4 counts and falls back to the legacy RC1 counts, printing the detected profile.
2. `maps/prepare.py`: now defaults to `maps-rc4`. The `configs/maps.yaml` comment is outside this pass.
3. `maps/studio.html` and `maps/studio.mjs`: relabelled Maps RC4.
4. `maps/model.mjs` writes `"profile": "Maps RC4"` into every day export manifest.
5. The root `README.md` listed Sand with 60 panels. Corrected: sand is 576 modules in 12 rows, and the RC1 count is kept only as historical.
6. Version labels: `studio/package.json` is `0.7.0-dev`, matching `studio/engine.js` `VERSION = '0.7-dev'` (kept because `kimber.test.js` and saved files pin it).
7. Two different files are both named `SolarLab-Studio.html`: the standalone Studio built to `studio/dist/`, and the Maps Studio built by `maps/web.mjs`.
8. `maps/README.md` is retitled RC4, but sections written for RC1 still carry older figures and are marked historical.

## Limitations of the synthetic results

- **Assumed scale.** Europe's scan has no scale of its own. The farm width is an assumed 210 m.
- **Assumed power.** Module ratings are assumptions: 550 W for sand and agri, 225 W for Europe in the Maps code.
- **Dust.** Retention, transport and emission are modelling choices. Dust quantities are not site loading.
- **Clouds and sun.** The cloud field and the aerosol depth are model inputs. Diffuse shading and terrain occlusion are simplified or absent.
- **Electrical.** No string mismatch, no measured wiring, no building shade, no crop yield and no field calibration. Night rows have blank `sr`.
- **Thermal.** The thermal model is a proxy driven by ambient temperature and incident power. The inspection thermal channel is simulated.
- **Robot.** The rover is kinematic in Studio and in the Isaac driver. The Isaac contact test uses a simplified 31 kg body and was not validated against the URDF dynamics.
- **SLAM.** The live FAST-LIO2 route and the recorded-bag estimates have not been benchmarked here. The RC1 notes report that wheel and gyro odometry beat the ICP demo on the three routes.
- **Repeated patterns.** Rows and panels repeat in space, and seeds share regular geometry. Group experiments by parent seed before you train or test a predictor.
- **Not for field claims.** Real equipment, surveyed nameplates and local meteorological data are needed before any field claim.

## Licence and attribution

SolarLab source code is MIT (root `LICENSE`, see [docs/licences.md](../licences.md)). Third-party assets, live weather (Open-Meteo and CAMS, CC-BY-4.0) and external software keep their own licences. Keep model weights and generated data private until separately reviewed.

Third-party assets keep their own terms. The Europe scan is CC-BY-4.0. Poly Haven textures and HDRIs are CC0. The inspection rover model is CC-BY-4.0. Check [maps/CREDITS.md](../../maps/CREDITS.md) for every asset and its attribution before you publish a figure or a Studio HTML.

Isaac Sim, ROS 2 and FAST-LIO2 are external and have their own licences. [docs/licences.md](../licences.md) records the FAST-LIO2 conflict. It was checked against the bundled upstream copy in the workstation build (`.local/v6/fast`, commit `cc3c9e8`, the pin in `v6/upstream.lock`). Its `LICENSE` file is the GNU GPL version 2 text (SHA-256 `8177f97513213526df2cf6184d8ff986c675afb514d4e68a404010521b880643`), and its `package.xml` declares `<license>BSD</license>`. The conflict is therefore inside upstream, and it is not resolved here. This documentation does not choose a licence for FAST-LIO2. The ikd-Tree dependency was not checked.
