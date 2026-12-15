<img src="assets/icon.svg" width="64" height="64" alt="">

# SolarLab

SolarLab simulates solar farms so researchers can test how a ground robot navigates repeating panel rows, detects defects and measures the energy lost to dust. A seeded layout lets you repeat a route with different sunlight, weather or sensor settings.

![SolarLab Studio showing the European farm and the meter for an individual module](docs/img/europe-studio.png)

## Explore the farms

| Map | Panels | What to try |
| --- | ---: | --- |
| Sand · Solar Farm | 60 | Compare a dust pulse, rainfall and a full wash on the same modules. |
| Solar Farm in Europe | 10,824 | Follow a 31-lane patrol through 24 physical rows reconstructed from a drone scan. |
| Agriculture PhotoVoltaic | 90 | Inspect raised panels at four crop stages and compare viewing angles. |

In the offline Studio package, open `SolarLab-Studio.html` in a WebGL 2 browser. Pick a farm and a row, then select a module or double-click its glass. The meter shows DC power, temperature and optical transmission. Export the selected row, the whole farm or a 24-hour sweep.

## What you can measure

- **Navigation** — compare wheel and gyro odometry with LiDAR scan matching, then use the reference trajectory to measure drift.
- **Inspection** — pair RGB, depth and thermal images with panel IDs. Test a detector against injected hotspots and count false alarms on unchanged frames.
- **Energy** — compare clean and dusty modules under the same sun and weather. Aggregate module DC power by physical row and track AC energy over time.

The browser uses a clearance map for steering. Isaac Sim supports rendered camera tests and separate wheel-contact experiments. Sensor recordings, rendered frames and electrical estimates have different sampling schedules.

## Run a CPU simulation

Use Python 3.12 to simulate energy production and cleaning without Isaac Sim. From the repository root, run

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest -q test_sim.py
python sim.py --config configs/farm.yaml --seed 100 --out data/my-study
```

Open `data/my-study/100/` to inspect the hourly and daily Parquet tables, layout, mission and run card. To compare two cleaning policies, copy [the farm configuration](configs/farm.yaml), change the cleaning settings and run again with the same seed and a different output directory.

## Run a robot inspection

On a workstation with Isaac Sim 5.1 and the prepared map assets, run one of these commands from the repository root.

```bash
bash studio/isaac-map.sh europe
bash studio/isaac-map.sh sand
bash studio/isaac-map.sh agri
```

Set the default farm in [maps.yaml](configs/maps.yaml) or change the `map` variant on `/World` in Isaac Sim. See the [map guide](maps/README.md) for weather controls, dataset exports and ROS 2 replay.

The source checkout excludes simulator binaries, map assets, model weights, generated datasets and packaged Studio builds. See the [dependency and licensing inventory](docs/licences.md) before sharing derived work.

## Find your way around

| Area | Start here |
| --- | --- |
| Farm conversion, weather and module readings | [Maps](maps/) · [Studio interface](maps/studio.mjs) |
| Robot models, sensor streams and ROS 2 | [Digital twin](twin/) · [Data schema](docs/data_schema.md) |
| Energy and cleaning experiments | [Simulator](sim.py) · [CPU benchmark notes](docs/cpu-benchmark.md) |
| Research design and evaluation | [Architecture](docs/architecture.md) · [Researcher guide](docs/researcher.md) |

## Research scope

SolarLab produces synthetic measurements. The European scan uses an assumed site width of 210 m. Module ratings, dust retention and thermal response are modelling assumptions. Field calibration and validation on a physical rover remain open work.

See the [map asset credits](maps/CREDITS.md) for the survey and terrain sources. The [archived development report](docs/reports/v0.8.5-dev.md) preserves earlier experiments, images and their limitations.
