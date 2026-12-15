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

## Research scope

SolarLab produces synthetic measurements. The European scan uses an assumed site width of 210 m. Module ratings, dust retention and thermal response are modelling assumptions. Field calibration and validation on a physical rover remain open work.

See the [map asset credits](maps/CREDITS.md) for the survey and terrain sources. The [archived development report](docs/reports/v0.8.5-dev.md) preserves earlier experiments, images and their limitations.
