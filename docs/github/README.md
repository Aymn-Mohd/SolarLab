<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../../assets/logo-dark.png" />
  <source media="(prefers-color-scheme: light)" srcset="../../assets/logo-light.png" />
  <img src="../../assets/logo-light.png" width="220" alt="SolarLab" />
</picture>

# SolarLab researcher guides

> **Track A: RC3/RC4 baseline.** These guides describe the SolarLab RC3 layout (commit `f14b921`) plus the RC4 / Final Revision changes in this repository. Anything they name is tracked here, unless the text marks it as a private prerequisite. A clone does not include those prerequisites.

SolarLab is a synthetic solar-farm simulator for ground-robot navigation, panel inspection and energy effects of dust, cloud and rain. These guides say what runs, how to run it, what it writes and what is still missing. Every measurement is synthetic unless a page says otherwise.

## Two tracks

| | Track A: RC3 baseline | Track B: development checkout |
| --- | --- | --- |
| What it is | Commit `f14b921` (SolarLab RC3) in this repository | Development checkout `277832e` plus uncommitted work, on a local Linux workstation |
| Is it in the repository? | Yes. A clone gets the tracked files | No. Its uncommitted files, data, runs and hold files are not in any clone |
| Use it for | Anything you cite from GitHub | Reproducing the workstation runs, and the live Isaac and ROS 2 work |
| Lineage | Never merged with Track B | Never merged with Track A |

## Track notes

**Track A evidence.** The checks quoted in these guides ran on the Track B workstation. For every file they execute
(`sim.py`, `test_sim.py`, `requirements.txt`, the `studio/` package and its tests, `studio/cli.js`, `studio/verify.py`,
`maps/samples.mjs`, `maps/days.mjs`, `maps/model.mjs`), the git object is byte-identical in Track A. The environments are
not identical: a clone has no `.cpu` environment and no `node_modules`. Rerun on a clone before you cite a result.

**Track B** is a separate development checkout on a local workstation. It is not in this repository, nothing here depends on
it, and its uncommitted work is not in any clone.


## Guides

| Guide | Read it for |
| --- | --- |
| [Setup](setup.md) | Choosing a mode (offline Studio, SSH, Linux GUI, headless), prerequisites and private inputs |
| [Maps, Studio and exports](maps-and-studio.md) | Commands and expected output for sand, Europe and agri, controls, exports, module and row IDs, units and schema |
| [ROS 2, SLAM and sensors](ros2-slam-sensors.md) | Topics, frames, calibration, timing, RViz, evaluation, reproducibility and troubleshooting |
| [Status and limits](status-and-limits.md) | What is implemented, experimental or unavailable, RC3 versus historical numbers, licence |
| [Row example](examples/rows_example.py) | Standard-library script that summarises all physical rows of a day export |

## Fast path

- **Python energy model (any Track A clone):** create a Python 3.12 environment, install `requirements.txt`, then run `python -m pytest -q test_sim.py`. See [Setup](setup.md).
- **Standalone Studio (any Track A clone, Node 24):** the `studio/` package is self-contained. Build and verify it as described in [Setup](setup.md).
- **Maps and robot runs:** need private inputs and an Isaac Sim 5.1 GPU workstation. Read [Setup](setup.md) first.

## Known issues on RC3

- **Snapshot export fixed.** `maps/samples.mjs` now asserts the RC3/RC4 counts (sand 576/12, agri 200/5, europe 10,824/24) and still recognises legacy RC1 inputs. It is syntax-checked (`node --check`) but was not re-run end to end on RC4 inputs in this pass. See [Maps, Studio and exports](maps-and-studio.md#snapshot-export-fixed-for-rc3rc4).
- **Studio labels are RC4** (Maps Studio title, observation export and day-export manifest).
- **Two Studios share one file name**, and the standalone Studio's version strings are aligned on the 0.7 line (`0.7.0-dev` in `package.json`, `0.7-dev` in the engine; the engine string is pinned by `kimber.test.js` and by saved files). See [two Studios](maps-and-studio.md#two-studios-one-file-name).
- **FAST-LIO2 licence** conflict: the bundled upstream `LICENSE` is GPL-2.0 text and its `package.xml` says BSD. This is upstream's conflict and is not resolved here.

The full list, with file paths, is in [status and limits](status-and-limits.md#known-stale-items).

## Conventions

- Run commands from the repository root. The shell scripts change into the root themselves.
- Examples use seed `100`. Seeds 0 to 4 are not used: the Studio engine rejects seeds below 5.
- Output folders named in examples must not exist yet. Scripts that write with `wx` or `exist_ok=False` refuse to overwrite.
- Paths such as `data/`, `runs/` and `.local/` are ignored by git and are private to the workstation that made them.

## Licence

SolarLab source code is MIT-licensed (root [LICENSE](../../LICENSE), see [docs/licences.md](../licences.md)). Third-party assets keep their own terms, listed in [maps/CREDITS.md](../../maps/CREDITS.md), as do the live weather feeds (Open-Meteo and CAMS, CC-BY-4.0) and external software (Isaac Sim, ROS 2, FAST-LIO2). Redistribution of those parts, model weights and generated data still needs separate review.
