# Status and limits

> **Track A: RC3 baseline.** These guides describe commit `f14b921` (SolarLab RC3) in this repository. Anything they name is tracked here, unless the text marks it as a private prerequisite. A clone does not include those prerequisites.

Read this page before you cite a number. Synthetic results are model outputs. They are not measurements, and they do not show field accuracy.

## What is implemented, experimental or unavailable

**Implemented** means the code runs and this pass checked the stated evidence. **Experimental** means the code exists, but its outputs are not reviewed or are known to be weak. **Unavailable** means it needs something this checkout does not provide.

| Area | Status | Evidence in this pass |
| --- | --- | --- |
| CPU energy model, `sim.py` | Implemented | `test_sim.py`: 9 passed on the workstation (Python 3.12.16, pinned packages). `sim.py --help` lists `--config`, `--seed`, `--out` |
| Standalone Studio 0.4 CLI, `studio/cli.js` | Implemented | 18 of 18 node tests passed. Seed-100 default ZIP verified by `verify.py`: `PASS … 4392 panel records 3.096734 kWh AC` |
| `verify.py` for Studio ZIPs | Implemented | Ran on the seed-100 ZIP above |
| RC3 maps config and layout counts | Implemented | `configs/maps.yaml`; `inputs.json` counts 576/12 (sand), 10,824/24 (Europe), 200/5 (agri) |
| Maps Studio HTML build (`maps/web.mjs`) | Implemented, needs private inputs | Not run on a clone. Needs `inputs.json` and `studio/node_modules` |
| Day export (`maps/days.mjs`) | Implemented | Historical RC1 output on the workstation. The row example ran on it. RC3 run not done (CPU heavy) |
| All-row example (`examples/rows_example.py`) | Implemented | Passed on the historical Europe export (24 rows, 10,824 modules) |
| Snapshot export (`maps/samples.mjs`) | **Broken for RC3** | Fails on RC3 inputs: `576 !== 60`. Asserts still use RC1 counts. Use the day export instead (`maps/days.mjs`, not run in this revision) |
| Isaac stage and driver (`studio/isaac-map.sh`, `v88/drive.py`) | Implemented, needs Isaac 5.1 and GPU | Not run in this pass |
| Live SLAM (`studio/isaac-slam.sh`, `maps/live_slam.py`) | Experimental | Not run in this pass |
| Recorded sensor bag (`maps/bag.sh`, `maps/bag.py`) | Implemented, needs ROS 2 Humble and private snapshots | Not run in this pass |
| RTX pilot RGB-D (`drive.py --pilot`) | Experimental | Not run in this pass |
| Europe patrol (`maps/drive_farm.py`) | Experimental | Not run in this pass |
| Dust and soiling laws | Experimental | Modelling assumptions. Not calibrated |
| Benchmark paper tables and figures (`docs/paper`) | Historical evidence | Earlier runs. Not regenerated here |
| Field calibration of the simulator | Unavailable | None in this checkout |
| Physical rover or panel data | Unavailable | None in this checkout |
| Project licence for redistribution | Unavailable | No licence assigned (see below) |

## RC3 versus historical

Use the RC3 column for new work. The historical column is kept so older files still make sense.

| Item | Historical (RC1) | RC3 |
| --- | --- | --- |
| Sand modules and rows | 60 modules, 5 rows (old day export, old snapshot asserts) | 576 modules, 12 rows (`dubai-100-mature`) |
| Agri modules and rows | 90 modules, 3 rows | 200 modules, 5 rows (`agrisolar-100-mature`) |
| Europe modules and rows | 10,824 modules, 24 rows | Same. The layout hash `546f808f…` matches |
| Config source of stage | `data/maps/rc1` | `data/maps/rc3` (`configs/maps.yaml` `out`) |
| `maps/prepare.py` | Builds the RC1 release (`profile: maps-rc1`, reads `data/maps/v6`) | Not the RC3 path. The comment in `configs/maps.yaml` still points at it |
| Export manifest `profile` | `Maps RC1` | Still `Maps RC1` (label written by `maps/model.mjs`) |
| Maps Studio title | `SolarLab \| Maps RC1` | Still shows RC1 in the template (`maps/studio.html`) |
| `README.md` map table | Sand listed as 60 panels | Table not yet updated to 576 |
| `docs/data_schema.md` | 0.5–0.8 twin and sensor contract for the Gazebo and RTX pipeline | Not the Maps export schema. Use [Maps, Studio and exports](maps-and-studio.md#ids-units-and-schema) |
| Historical development notes (`docs/v06.md`, `docs/v07.md`, `docs/v08.md`) | Earlier development notes | Kept for provenance |

## Known stale items

Items 1 to 4 and 6 to 8 are in the tracked source. They were found while writing these guides and are left for the owner to decide. Item 5 was a documentation error and is corrected in this revision of the root `README.md`:

1. `maps/samples.mjs` asserts RC1 counts (sand 60 panels and 5 rows, agri 90 panels and 3 rows). It fails on RC3 inputs.
2. `maps/prepare.py` and the `configs/maps.yaml` comment describe the RC1 build path.
3. `maps/studio.html` shows the title "SolarLab | Maps RC1", and `maps/studio.mjs` contains the string "Maps RC1".
4. `maps/model.mjs` writes `"profile": "Maps RC1"` into every day export manifest.
5. The root `README.md` listed Sand with 60 panels. Corrected: sand is 576 modules in 12 rows, and the RC1 count is kept only as historical.
6. Version labels disagree: `studio/package.json` says `0.4.0`, while `studio/engine.js` exports `VERSION = '0.7-dev'`, which appears in ZIP manifests.
7. Two different files are both named `SolarLab-Studio.html`: the standalone Studio built to `studio/dist/`, and the Maps Studio built by `maps/web.mjs`.
8. `maps/README.md` is the RC1 guide. Some numbers and paths in it predate RC3.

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

No project licence has been assigned (see [docs/licences.md](../licences.md)). Keep the repository private until the owner decides on distribution.

Third-party assets keep their own terms. The Europe scan is CC-BY-4.0. Poly Haven textures and HDRIs are CC0. The inspection rover model is CC-BY-4.0. Check [maps/CREDITS.md](../../maps/CREDITS.md) for every asset and its attribution before you publish a figure or a Studio HTML.

Isaac Sim, ROS 2 and FAST-LIO2 are external and have their own licences. [docs/licences.md](../licences.md) records the FAST-LIO2 conflict. It was checked against the bundled upstream copy in the workstation build (`.local/v6/fast`, commit `cc3c9e8`, the pin in `v6/upstream.lock`). Its `LICENSE` file is the GNU GPL version 2 text (SHA-256 `8177f97513213526df2cf6184d8ff986c675afb514d4e68a404010521b880643`), and its `package.xml` declares `<license>BSD</license>`. The conflict is therefore inside upstream, and it is not resolved here. This documentation does not choose a licence for FAST-LIO2 or for SolarLab. The ikd-Tree dependency was not checked.
