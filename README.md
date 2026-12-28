<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.png" />
  <source media="(prefers-color-scheme: light)" srcset="assets/logo-light.png" />
  <img src="assets/logo-light.png" width="340" alt="SolarLab" />
</picture>

### A Physics-Coupled Solar-Farm Simulator for Rover and Drone Inspection, Soiling Estimation & Cleaning Scheduling

**Ayman Mohammed**

<p>
  <a href="https://solarlab.aymnmohd.me/">
    <img src="https://img.shields.io/badge/Project_Website-111827?style=for-the-badge&logo=googlechrome&logoColor=white" alt="Project Website" />
  </a>
  &nbsp;
  <a href="docs/github/README.md">
    <img src="https://img.shields.io/badge/Researcher_Guides-D97706?style=for-the-badge&logo=readthedocs&logoColor=white" alt="Researcher Guides" />
  </a>
  &nbsp;
  <a href="DATASET.md">
    <img src="https://img.shields.io/badge/Dataset_Card-2563EB?style=for-the-badge&logo=databricks&logoColor=white" alt="Dataset Card" />
  </a>
  &nbsp;
  <a href="maps/CREDITS.md">
    <img src="https://img.shields.io/badge/Asset_Credits-059669?style=for-the-badge&logo=creativecommons&logoColor=white" alt="Asset Credits" />
  </a>
</p>

<p>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue?style=flat-square" alt="MIT licence" /></a>
  <img src="https://img.shields.io/badge/NVIDIA_Isaac_Sim-5.1-76B900?style=flat-square&logo=nvidia&logoColor=white" alt="NVIDIA Isaac Sim 5.1" />
  <img src="https://img.shields.io/badge/ROS_2-Humble-22314E?style=flat-square&logo=ros&logoColor=white" alt="ROS 2 Humble" />
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.12" />
  <img src="https://img.shields.io/badge/Studio-WebGL_2-0F766E?style=flat-square&logo=webgl&logoColor=white" alt="WebGL 2 Studio" />
  <img src="https://img.shields.io/badge/Weather-Open--Meteo_Live-EA580C?style=flat-square&logo=icloud&logoColor=white" alt="Open-Meteo Live Weather" />
</p>

<br />

<a href="https://solarlab.aymnmohd.me/"><img src="docs/github/overview-v8.jpg" width="780" alt="Watch the SolarLab rover and drone overview film" /></a>

**[Watch the 2 min 56 s film](https://solarlab.aymnmohd.me/)** · [Download 1080p](https://github.com/Aymn-Mohd/SolarLab/releases/download/overview-v8/SolarLab-YouTube-v8.mp4) · [Chapters and credits](docs/github/film.md)

<details><summary>SolarLab Studio live view</summary>
<img src="docs/img/studio-live-hero.jpg" width="960" alt="SolarLab Studio RC4 showing Al Maktoum Solar Park under live Open-Meteo weather" />
<br />
<sub><em>SolarLab Studio RC4 — Al Maktoum Solar Park (576 framed modules) with per-module electrical metering, 4,096-parcel dust transport, and live Open-Meteo + CAMS weather telemetry.</em></sub>
</details>

</div>

<br />

> **SolarLab** is a configuration-driven NVIDIA Isaac Sim 5.1, ROS 2 Humble, and WebGL 2
> platform for agrisolar and utility-scale PV inspection research. It couples photorealistic
> solar-farm environments, the **UGV Ratel X** rover and **Kestrel 7** drone, physically grounded
> RGB-D / RTX LiDAR / IMU / thermal sensors, 4,096-parcel dust settling & wash transport,
> per-module PVWatts/SAPM electrical modeling, live **Open-Meteo + CAMS** weather,
> and overnight cleaning energy accounting in one reproducible stack.

---

> [!IMPORTANT]
> **Synthetic Research Scope & Workstation Assets**
>
> All electrical, soiling, thermal, and sensor measurements are synthetic; physical
> test-rig and rover calibration remain open work (RQ3). This source checkout excludes
> Isaac Sim binaries, heavy USD/4K terrain assets, model weights, generated datasets,
> and packaged `SolarLab-Studio.html` builds. See [Setup](docs/github/setup.md) and
> [Status & Limits](docs/github/status-and-limits.md) before citing results.

## Overview

Every run pairs a declarative site & experiment configuration
([`configs/maps.yaml`](configs/maps.yaml) or [`configs/farm.yaml`](configs/farm.yaml))
with a shared PV + dust physics engine ([`maps/model.mjs`](maps/model.mjs) and
[`sim.py`](sim.py)). The same physical state drives **three synchronized interfaces**:
a pure-Python CPU simulator for seeded energy/cleaning studies, a standalone single-file
WebGL 2 **SolarLab Studio** for interactive inspection and 24-hour CSV/ZIP export, and
an **NVIDIA Isaac Sim 5.1 + ROS 2 Humble** runtime for live RTX rendering, PhysX
navigation checks, and FAST-LIO2 / ORB-SLAM3 / KISS-ICP / VPR benchmarking.

```mermaid
flowchart LR
    CFG["configs/maps.yaml\n& configs/farm.yaml"] --> CORE["SolarLab Shared Physics\n(PVWatts/SAPM + 4,096-Parcel Dust)"]
    WX["Open-Meteo + CAMS\n(Live Weather & AOD)"] -. "optional --live-weather" .-> CORE
    CORE --> CPU["CPU Energy & Cleaning\n(sim.py -> Parquet / Policies)"]
    CORE --> STUDIO["SolarLab Studio RC4\n(WebGL 2 -> Row/Panel CSV & 24h ZIP)"]
    CORE --> ISAAC["Isaac Sim 5.1 Runtime\n(/World map variants + UGV Ratel X)"]

    ISAAC --> SENSOR["RGB-D / OS1-32 RTX LiDAR / 200 Hz IMU"]
    ISAAC --> GT["Ground Truth Trajectory"]
    SENSOR --> ROS["ROS 2 Humble"]
    GT --> ROS
    ROS --> SLAM["FAST-LIO2 / KISS-ICP / ORB-SLAM3 / VPR"]
```

### Highlights

- **Three diverse solar-park environments** — switch live via `/World` USD `map` variants across **Al Maktoum Desert (`sand`)**, **European Grassland (`europe`)**, and **Agrisolar (`agri`)** with 4K PBR terrain, HDRI skies, and clean framed glass PV modules.
- **UGV Ratel X 6×6 rover** — consistent visual + PhysX collision footprint across Isaac Sim and WebGL Studio, traversing multi-corridor serpentine routes and headlands with clearance-checked navigation.
- **Per-module electrical & dust coupling** — unique module IDs, row-level and panel-level `dc_w`, `clean_dc_w`, `ac_w`, `sr`, `cell_c`, `poa_w_m2`, `transmission`, and `beam_shade` coupled to 4,096 airborne/settled dust parcels, rainfall wash, and full wash.
- **Real-time Open-Meteo + CAMS weather** — one-click **Live weather** in Studio and `--live-weather` / `--live-hour` in Isaac Sim inject live temperature, humidity, cloud cover, wind, rain, DNI/DHI irradiance, AOD, and mineral dust (µg/m³) with zero API keys.
- **Multi-modal robotics sensing** — synchronized `640×480` RGB-D with Beer-Lambert AOD aerial haze, 32-channel Ouster OS1 RTX LiDAR (`10 Hz`), 200 Hz noisy IMU, analytic thermal/semantic/instance/GNSS/2-D scan streams, and TUM/PCD/MCAP exports.
- **Live ROS 2 Humble + FAST-LIO2 SLAM** — single-command launcher with optional RViz2, `/rover/cmd_vel` teleoperation, live `/Odometry` & `/cloud_registered` mapping, and reproducible benchmark evaluation.
- **CPU-only energy & cleaning benchmark** — zero-GPU Python 3.12 simulator (`sim.py`) for 120-day seeded soiling trajectories, night-cleaning net-kWh comparisons, and causal GRU/Kalman estimators.

---

## Atmosphere, Dust & Live Weather Defaults

By default, runs use deterministic **pvlib Ineichen clear-sky** irradiance (`seed 100`, `hour 12`, `cloud 0`, `aod 0`, `rain 0`) so experiments remain strictly reproducible. Dust deposition runs a 4,096-parcel advection/settling model with exponential rainfall wash and full wash resets; **seeds `0–4` are kept permanently sealed** for final thesis evaluation.

Enabling **Live weather** (`Live weather` button in Studio, or `--live-weather` in Isaac Sim) fetches real-time conditions and today's 24-hour hourly forecast from **Open-Meteo Weather & Solar Radiation** and **Copernicus CAMS Air Quality** (CC-BY-4.0, no API key), driving live solar elevation/azimuth, DNI/DHI irradiance without double-attenuation, SAPM wind-cooled cell temperature, sky/sun intensity, and CAMS AOD haze. In Studio, scrubbing **Local hour** previews today's live hourly curve; touching any manual atmospheric slider cleanly reverts to manual override.

---

## 🏜️ Research Environments

All three parks are packaged inside `data/maps/rc3/SolarLab-Maps.usda` as switchable `/World` `map` variants and bundled into `SolarLab-Studio.html`.

<table>
<tr>
<td width="33%" align="center" valign="top">

<img src="docs/img/env-sand.jpg" width="100%" alt="Sand - Solar Farm (Al Maktoum v2)" />

**`sand` — Al Maktoum Desert**<br />
**576 modules · 12 rows (`316.8 kWp`)**<br />
3×3 utility blocks, dual asphalt avenues, 6 corner inverter skids, west substation yard, seamless desert sand PBR (`24.755°N, 55.365°E`).

</td>
<td width="33%" align="center" valign="top">

<img src="docs/img/env-europe.jpg" width="100%" alt="Solar Farm in Europe" />

**`europe` — Solar Farm in Europe**<br />
**10,824 modules · 24 rows**<br />
Converted aerial drone scan on sloped terrain with 4K Poly Haven `grass_ground` PBR, access roads, buildings, container & trees (`47.999°N, 7.842°E`).

</td>
<td width="33%" align="center" valign="top">

<img src="docs/img/env-agri.jpg" width="100%" alt="Agriculture PhotoVoltaic (Agrisolar v2)" />

**`agri` — Agrisolar v2**<br />
**200 modules · 5 elevated rows (`110 kWp`)**<br />
4 crop stages (`seedling`–`harvested`), instanced 3D USDZ maize/bean/veg crops, 4K `farm_furrows` + `grass_ground` PBR, daytime & sunset 4K HDRIs (`47.850°N, 9.180°E`).

</td>
</tr>
</table>

<p align="center">
<img src="docs/img/isaac-sim-europe.jpg" width="960" alt="The europe map open in Isaac Sim 5.1, with the Ratel X rover between panel rows and the instanced USD stage tree" /><br />
<sub>The <code>europe</code> map in NVIDIA Isaac Sim 5.1 (RTX Real-Time): the rover drives between rows, and the stage tree shows the instanced panels, beams, posts and fence.</sub>
</p>

Counts reflect the RC3/RC4 baseline. See [Maps, Studio & Exports](docs/github/maps-and-studio.md) for module ID conventions (`rNNN_pNNN` vs 4-digit Europe IDs), row totals, and export schemas.

---

## Requirements

| Component | Requirement |
|:---|:---|
| **Operating system** | Ubuntu 22.04 LTS for Isaac Sim / ROS 2; macOS or Linux for CPU sim & browser Studio |
| **NVIDIA Isaac Sim** | 5.1 standalone (`$HOME/isaac-sim/.../python.sh`) |
| **ROS 2** | Humble Hawksbill (optional; required for live FAST-LIO2 SLAM, bags & digital-twin bridge) |
| **Python** | 3.12 for CPU energy simulation, tests, and evaluation scripts |
| **Node.js** | 20+ for Studio bundling (`maps/web.mjs`) and shared JS physics runtime (`maps/runtime.mjs`) |
| **GPU** | NVIDIA RTX GPU (verified on RTX 4070 Laptop 8 GB VRAM) |
| **Map & rover assets** | Prepared local USD/texture inputs under `data/maps/` (not stored in git; see [Setup](docs/github/setup.md)) |

> [!IMPORTANT]
> Keep Isaac Sim's bundled Python environment, the CPU Python 3.12 venv, and system ROS 2
> separate. Do not source `/opt/ros/humble/setup.bash` in the shell launching Isaac Sim;
> [`studio/isaac-slam.sh`](studio/isaac-slam.sh) isolates the ROS 2 bridge libraries automatically.

---

## Installation

### 1. Clone SolarLab

```bash
git clone https://github.com/Aymn-Mohd/SolarLab.git
cd SolarLab
```

### 2. Install CPU Energy Simulator Dependencies (Any Machine)

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest -q test_sim.py   # expect: 9 passed
```

### 3. Isaac Sim 5.1 & ROS 2 Humble Workstation Setup (Optional)

For 3D map rendering, UGV Ratel X drives, and live FAST-LIO2 SLAM, prepare the local
map inputs under `data/maps/rc3/` and point `ISAAC_PYTHON` at your Isaac Sim 5.1
launcher if installed outside `$HOME/isaac-sim/isaac-sim-standalone-5.1.0-linux-x86_64/python.sh`:

```bash
export ISAAC_PYTHON=/path/to/isaacsim/python.sh
```

See the full workstation guide in [`docs/github/setup.md`](docs/github/setup.md) and
[`maps/README.md`](maps/README.md).

---

## 🚀 Quick Start

<table>
<tr>
<td width="50%" valign="top">

### CPU Simulation (Any Machine)

Run a seeded 120-day PV energy & cleaning simulation without a GPU:

```bash
source .venv/bin/activate
python sim.py \
  --config configs/farm.yaml \
  --seed 100 \
  --out data/my-study
```

Outputs hourly & daily Parquet tables, layout JSON, mission log, and run card under `data/my-study/100/`.

</td>
<td width="50%" valign="top">

### Isaac Sim + Live Weather & SLAM (GPU)

Launch interactive inspection or live ROS 2 FAST-LIO2 SLAM on any map (`sand`, `europe`, `agri`):

```bash
# Interactive map + real-time Open-Meteo weather
bash studio/isaac-map.sh sand --live-weather

# Preview today's real midday weather (12:00)
bash studio/isaac-map.sh sand --live-weather --live-hour 12

# Live RTX LiDAR + ROS 2 Humble FAST-LIO2 + RViz2
bash studio/isaac-slam.sh sand --live-weather --rviz
```

</td>
</tr>
</table>

> [!TIP]
> **Browser Studio (zero install):** Open the packaged `SolarLab-Studio.html` in any
> WebGL 2 browser, select `Sand - Solar Farm`, `Solar Farm in Europe`, or
> `Agriculture PhotoVoltaic`, toggle **Live weather** for real-time Open-Meteo + CAMS
> readings, double-click any module to inspect its power/temperature/SR, and export
> single-row CSVs, full-farm CSVs, or a 24-hour ZIP dataset.

### Drone (UAV Kestrel 7): lidar, ROS 2 and MAVLink

The drone is available on `main` after the v1.0.0 release. Isaac Sim flights require the [local map assets](docs/github/setup.md). For a CPU-only flight without map assets, run `python3 -m maps.drone --survey --fast --mavlink off`.

A simulated 7-inch quadcopter flies the same three maps with a 3D lidar (Isaac RTX, Ouster OS0 profile), an RGB-D camera, IMU, GNSS and a rangefinder.

```bash
pip install --target .local/pydeps pymavlink==2.4.50          # once; MAVLink only
bash studio/isaac-drone.sh sand --ros2 --rviz                  # window + ROS 2 + MAVLink
bash studio/isaac-drone.sh agri --survey                       # fly the built-in survey
bash studio/isaac-drone.sh sand --out runs/drone-shot --stills 20   # headless pictures
python3 -m maps.drone                                          # no Isaac: synthetic farm + MAVLink
```

- **MAVLink** goes to `udp 127.0.0.1:14550`: arm, takeoff, land, return-to-launch, position and velocity setpoints, and missions.
- **ROS 2** publishes `/drone/lidar/points`, `/drone/imu/data`, `/drone/odom`, `/drone/gps/fix`, camera, altimeter, battery and TF. It accepts `/drone/cmd_vel`, `/drone/goal_pose` and `/drone/command` (`arm`, `takeoff`, `land`, `rtl`, `hold`, `survey`, `disarm`).

Limits: this is SolarLab's own flight controller speaking MAVLink, not PX4 or ArduPilot. It flies on the simulator's true state, and `/drone/odom` is that truth. Only panels and the ground are checked for collisions, and there is no obstacle avoidance. MAVLink has no authentication, so keep it on localhost.

### Headless Verification & Capture Commands

```bash
# Headless 3-variant Isaac Sim self-check with live weather
bash studio/isaac-map.sh sand --check --live-weather

# Headless beauty stills + rows.csv / panels.csv / live_weather.json
bash studio/isaac-map.sh sand --out runs/my_live_capture --weather clean --live-weather --live-hour 12

# Headless live ROS 2 FAST-LIO2 benchmark capture (TUM + PCD + RGB-D)
bash studio/isaac-slam.sh sand --out runs/my_slam_run --weather clean
```

---

## Configuration

[`configs/maps.yaml`](configs/maps.yaml) controls the active Isaac Sim map and asset
locations; [`configs/farm.yaml`](configs/farm.yaml) controls the CPU farm geometry,
PVWatts/SAPM rating, dust deposition, and cleaning policy.

```yaml
# configs/maps.yaml (excerpt)
map: sand
out: data/maps/rc3
maps:
  sand:
    title: Sand - Solar Farm
    site: data/maps/desert_v2_site/dubai-100-mature
  europe:
    title: Solar Farm in Europe
    site: data/v88/verified2/europe-100-mature
  agri:
    title: Agriculture PhotoVoltaic
    site: data/maps/agri_v2_site/agrisolar-100-mature
```

| CLI Flag (`isaac-map.sh` / `isaac-slam.sh`) | Purpose |
|:---|:---|
| `sand` \| `europe` \| `agri` | Override the default `map` in `configs/maps.yaml` |
| `--live-weather` | Fetch real-time Open-Meteo + CAMS weather & auto-refresh every 5 min in GUI |
| `--live-hour 0..23` | With `--live-weather`, preview today's real Open-Meteo hourly forecast at hour `H` |
| `--weather live\|clean\|dust\|wash` | Select dynamic dust loop (`live`) or frozen surface state for headless captures |
| `--hour`, `--cloud`, `--aod`, `--wind`, `--rain` | Manual atmospheric overrides when `--live-weather` is off |
| `--out NEW_DIR` | Run headless capture (refuses to overwrite existing directories) |
| `--check` / `--rviz` | Run fast headless self-check / launch RViz2 with [`maps/slam.rviz`](maps/slam.rviz) |

---

## 📡 ROS 2 Humble Interfaces & Topics

Kestrel 7 uses the separate `/drone/*` topics listed [above](#drone-uav-kestrel-7-lidar-ros-2-and-mavlink). The rover has **three ROS 2 Humble interfaces** (all with `ROS_LOCALHOST_ONLY=1`). Do not mix their TF trees or RViz configs; see [`docs/github/ros2-slam-sensors.md`](docs/github/ros2-slam-sensors.md) for calibration and domain details.

### A. Live Isaac Sim + FAST-LIO2 SLAM (`studio/isaac-slam.sh` / `maps/live_slam.py`, `ROS_DOMAIN_ID=105`)

| Topic | Type | Direction / Source | Frame | Notes |
|:---|:---|:---|:---|:---|
| `/rover/cmd_vel` | `geometry_msgs/Twist` | Subscribed (`live_slam.py`) | `base_link` | Manual teleop velocity override |
| `/rover/rgb/image_raw` | `sensor_msgs/Image` | Published (`live_slam.py`) | `camera_optical` | `rgb8`, `640×480`, `10 Hz`, Beer-Lambert AOD haze |
| `/rover/depth/image_raw` | `sensor_msgs/Image` | Published (`live_slam.py`) | `camera_optical` | Metric depth image, `10 Hz` |
| `/rover/rgb/camera_info` | `sensor_msgs/CameraInfo` | Published (`live_slam.py`) | `camera_optical` | Pinhole intrinsics for RGB-D |
| `/velodyne_points` | `sensor_msgs/PointCloud2` | Published (`live_slam.py`) | `lidar_link` | 32-ch OS1 RTX LiDAR (`x y z intensity time ring`), `10 Hz` |
| `/imu/data` | `sensor_msgs/Imu` | Published (`live_slam.py`) | `imu_link` | `200 Hz` accel/gyro with seeded noise |
| `/rover/odom` | `nav_msgs/Odometry` | Published (`live_slam.py`) | `odom` | Wheel + gyro odometry estimate |
| `/rover/GT_Trajectory` | `nav_msgs/Path` | Published (`live_slam.py`) | `camera_init` | Ground truth trajectory (topic only) |
| `/Odometry` | `nav_msgs/Odometry` | FAST-LIO2 → `live_slam.py` | `camera_init` | Live LiDAR-inertial SLAM odometry |
| `/cloud_registered` | `sensor_msgs/PointCloud2` | FAST-LIO2 → `live_slam.py` | `camera_init` | Live registered 3-D map (`fastlio_map.pcd`) |
| `/path` | `nav_msgs/Path` | FAST-LIO2 (external) | `camera_init` | Live SLAM path displayed in [`maps/slam.rviz`](maps/slam.rviz) |
| `/tf` | `tf2_msgs/TFMessage` | Published (`live_slam.py`) | `map` → sensors | `map → base_link → imu_link → lidar_link`, `base_link → camera_optical` |
| `/tf_static` | `tf2_msgs/TFMessage` | Published (`live_slam.py`) | static mounts | Static sensor extrinsics |
| `/clock` | `rosgraph_msgs/Clock` | Published (`live_slam.py`) | — | Isaac simulation clock |

### B. Recorded Map Sensor Bag (`maps/observe.py` + `maps/bag.py`, `ROS_DOMAIN_ID=85`)

| Topic | Type | Frame | Content |
|:---|:---|:---|:---|
| `/clock` | `rosgraph_msgs/Clock` | — | Snapshot timestamp (`ns` from `summary.json`) |
| `/tf` | `tf2_msgs/TFMessage` | `map`, `lidar`, `inspection_optical` | Estimated `map → lidar` pose and `lidar → inspection_optical` mount |
| `/solarlab/lidar` | `sensor_msgs/PointCloud2` | `lidar` | `x y z intensity` point cloud in metres |
| `/solarlab/imu` | `sensor_msgs/Imu` | `lidar` | Linear accelerations (m/s²) and angular rates (rad/s) |
| `/solarlab/meters` | `std_msgs/String` | — | JSON snapshot: layout, per-row DC power (W), GNSS ENU, wheel angles |
| `/solarlab/camera_info` | `sensor_msgs/CameraInfo` | `inspection_optical` | `160×120` inspection camera intrinsics |
| `/solarlab/rgb` | `sensor_msgs/Image` | `inspection_optical` | `rgb8` inspection frame |
| `/solarlab/depth` | `sensor_msgs/Image` | `inspection_optical` | `16UC1`, metres × 5000 |
| `/solarlab/instance` | `sensor_msgs/Image` | `inspection_optical` | `16UC1` panel/object instance IDs |
| `/solarlab/semantic` | `sensor_msgs/Image` | `inspection_optical` | `mono8` semantic class mask |
| `/solarlab/thermal` | `sensor_msgs/Image` | `inspection_optical` | `16UC1`, centikelvin (`K × 100`) |

### C. Digital-Twin Lifecycle Bridge & Nav2/EKF Stack (`twin/bridge.py`, `twin/nav.py`, `twin/nav.sh`, `ROS_DOMAIN_ID=85`)

| Topic / Service | Type | Frame | Content |
|:---|:---|:---|:---|
| `/solarlab/rgb`, `/solarlab/depth`, `/solarlab/semantic`, `/solarlab/instance` | `sensor_msgs/Image` | `camera_link` | Multi-modal visual & mask streams (`rgb8`, `16UC1`, `mono8`) |
| `/solarlab/thermal` | `sensor_msgs/Image` | `thermal_link` | `16UC1` thermal frame |
| `/solarlab/camera_info`, `/solarlab/thermal_info` | `sensor_msgs/CameraInfo` | `camera_link` / `thermal_link` | RGB-D and thermal intrinsics |
| `/solarlab/lidar` | `sensor_msgs/PointCloud2` | `lidar_link` | 3-D point cloud (`x y z intensity`) |
| `/solarlab/scan` | `sensor_msgs/LaserScan` | `lidar_link` | 360° 2-D laser scan (`0.05–35 m`) |
| `/solarlab/imu` | `sensor_msgs/Imu` | `imu_link` | IMU accelerations and angular velocities |
| `/solarlab/gnss` | `sensor_msgs/NavSatFix` | `gnss_link` | Simulated GNSS fix with covariance |
| `/solarlab/wheel` | `nav_msgs/Odometry` | `odom` → `base_link` | Noisy wheel odometry |
| `/solarlab/gt/odom` | `nav_msgs/Odometry` | `map` → `gt_base` | Ground-truth odometry (evaluation only) |
| `/solarlab/joint_states` | `sensor_msgs/JointState` | `base_link` | 4-wheel joint positions (`wheel_0`–`wheel_3`) |
| `/solarlab/electrical` | `solarlab_msgs/Electrical` | `map` | Per-channel volts, amps, watts, irradiance, cell temperature |
| `/solarlab/environment` | `solarlab_msgs/Environment` | `map` | Sun angles, cloud, per-row SR, corridor/row ID, mission & battery Wh |
| `/clock`, `/tf`, `/tf_static`, `/diagnostics` | Standard ROS 2 types | `map` → `odom` → `base_link` | Simulation clock, TF tree, static sensor mounts, bridge diagnostics |
| `/cmd_vel`, `/local_costmap/costmap`, `/odometry/filtered` | `Twist` / `OccupancyGrid` / `Odometry` | Nav2 / EKF | Used by `twin/nav.py`, `twin/nav.sh` (`robot_localization` + Nav2) |
| `/solarlab_twin/reset` *(service)* | `std_srvs/srv/Trigger` | — | Checkpoint and restart bridge in a fresh sibling directory |

### UGV Ratel X Sensor Mounts (Live Isaac Sim)

| Sensor | Mount Offset (`base_link`, m) | Default Specification |
|:---|:---|:---|
| Forward RGB-D Camera | `[+0.35, 0.00, +0.62]` | `640×480`, `12 mm` focal / `20 mm` aperture, `0.04–25 m` valid depth |
| 3-D RTX LiDAR (Ouster OS1) | `[0.00, 0.00, +0.85]` | 32 channels, `10 Hz`, `±22.5°` vertical FOV, `0.45–95 m`, `σ = 0.02 m` |
| IMU | `[0.00, 0.00, +0.40]` | `200 Hz`, extrinsic `[0, 0, 0.45]` to `lidar_link` ([`maps/lio.yaml`](maps/lio.yaml)) |

---

## System Ownership & Frames

```mermaid
flowchart TD
    MAP["map"] -->|"Isaac Sim /tf (relative pose)"| BASE["base_link (UGV Ratel X)"]
    BASE -->|"static [0.00, 0.00, 0.40]"| IMU["imu_link (200 Hz)"]
    IMU -->|"static [0.00, 0.00, 0.45]"| LIDAR["lidar_link (OS1-32 RTX)"]
    BASE -->|"static [+0.35, 0.00, +0.62]"| CAM["camera_optical (RGB-D)"]
    INIT["camera_init"] -. "FAST-LIO2 /Odometry & /cloud_registered" .-> LIO["SLAM Pose & Map"]
```

- **Shared physics authority:** [`maps/model.mjs`](maps/model.mjs) computes identical per-module DC/AC power, SAPM cell temperature, and 4,096-parcel dust transmission for both the browser Studio and the Isaac Sim session bridge ([`maps/runtime.mjs`](maps/runtime.mjs) + [`maps/native.py`](maps/native.py)).
- **Non-destructive USD layers:** Isaac Sim runs edits in the USD session layer only; source stages and captured datasets are never overwritten (`exist_ok=False` / `wx`).
- **GPU coordination:** All ZBOX GPU launchers coordinate through `.local/gpu.lock` (`flock`) and respect `runs/usage-hold/PAUSED`.

---

## Project Structure

<details open>
<summary><b>Repository layout</b></summary>

```text
SolarLab/
├── README.md
├── DATASET.md                      # SolarLab v1 paired dataset card & split contract
├── sim.py                          # Standalone CPU PVWatts/SAPM & cleaning simulator
├── evaluate.py                     # CPU benchmark evaluator
├── test_sim.py                     # Core simulator unit tests (pytest)
├── configs/
│   ├── maps.yaml                   # Active Isaac Sim map selector (sand / europe / agri)
│   └── farm.yaml                   # CPU farm geometry, weather & cleaning configuration
├── docs/
│   ├── github/                     # Researcher guides (setup, maps/Studio, ROS 2/SLAM, limits)
│   ├── img/                        # README & documentation visuals
│   ├── architecture.md             # System architecture notes
│   ├── data_schema.md              # Parquet / CSV / TUM schemas
│   └── licences.md                 # Dependency and third-party licensing inventory
├── maps/
│   ├── desert_v2.py                # Al Maktoum Desert v2 USD/site builder
│   ├── agri_v2.py                  # Agrisolar v2 USD/site builder (4K PBR + 3D crops)
│   ├── farm.py                     # European aerial scan converter & collision builder
│   ├── prepare.py                  # Unified /World map variant stage assembler
│   ├── model.mjs                   # Shared PVWatts/SAPM + 4,096-parcel dust solver
│   ├── live_weather.mjs / .py      # Open-Meteo + CAMS live weather & solar geometry
│   ├── runtime.mjs / native.py     # Isaac Sim live weather & dust-parcel session bridge
│   ├── live_slam.py                # Isaac Sim 5.1 + ROS 2 Humble + FAST-LIO2 runtime
│   ├── studio.html / .mjs / web.mjs# Single-file WebGL 2 SolarLab Studio builder
│   ├── paper_eval_slam.py / vpr.py # Multi-map SLAM & VPR benchmark evaluators
│   └── CREDITS.md                  # Full CC0 / CC-BY-4.0 / Apache-2.0 asset attributions
├── solar/                          # Reference-anchored Kalman filter, GRU & cleaning control
├── studio/
│   ├── isaac-map.sh                # Launch Isaac Sim map inspection (GUI / headless / live weather)
│   ├── isaac-slam.sh               # Launch Isaac Sim + ROS 2 Humble + FAST-LIO2 (+ RViz2)
│   └── engine.js                   # Inverter & AC power model
├── twin/                           # ROS 2 digital-twin bridge, Nav2/EKF & sensor replay
├── v8/                             # Dust parcel engine (v8/dust/engine.mjs) & pose transforms
├── v86/                            # UGV Ratel X rover USD loader & materials
└── v88/                            # Headless/GUI Isaac Sim driver (drive.py) & GPU lock wrapper
```

</details>

---

## Revision 20 Dec 2026: corrections and follow-up studies (simulated, uncalibrated)

These studies revise some numbers in the benchmark report. The old numbers are kept in the report and marked as superseded.

| Study | Key result | Report |
|---|---|---|
| ORB-SLAM3 diagnosis | The config is sound: TUM fr1/xyz scores 0.010 m (RGB-D) and 0.011 m (mono). The 7–28 m farm ATE comes from false loop closures between similar rows plus Atlas fragmentation. With loop closing off, RGB-D Sand/Agri drop to 0.09–0.26 m. Mono per-map ATE is 0.25–0.6 m, but Europe mono still fails (6–13 m). | [`docs/reports/orb-slam3-diagnosis.md`](docs/reports/orb-slam3-diagnosis.md) |
| VPR two-way database | Reverse-direction queries: BoQ R@1 rises from 0.3 % to 94.1 % and WRR falls from 97.9 % to 2.6 % at the same image budget. Forward queries lose 96.2 → 88.6 % R@1. | [`docs/reports/vpr-two-way.md`](docs/reports/vpr-two-way.md) |
| Wheel + gyro odometry error model | `stressed` profile: 9–12 % end drift; recorded PhysX odometry: 3.2–13 %. The old 0.03–0.11 m figures came from ideal replay. The LiDAR localizer holds 0.09–0.82 m. | [`docs/reports/odometry-stress.md`](docs/reports/odometry-stress.md) |
| Edge-band dust sweep | The lower-edge multiplier depends on the assumed profile: 1.0–10.5× on `full72` and 1.0–7.8× on `half144`. The published 5.26× is one point in that range. Bypass diodes switch on only when the dust differs between modules. | [`docs/reports/edge-band-sweep.md`](docs/reports/edge-band-sweep.md) |
| Sand re-render | Re-rendered on the current 576-module, 228.9 m desert map with the standard mount; this is a different map, not only a mount change. **FAST-LIO2 degenerates on it: 12.5 m ATE, against 0.063 m on the legacy 60-module map.** BoQ Day/Low-sun WRR improves from 16 % to 0 %. | [`docs/paper/SOLARLAB_BENCHMARK_REPORT.md`](docs/paper/SOLARLAB_BENCHMARK_REPORT.md) §7 |

The Studio viewer now spins the wheels by distance travelled divided by wheel radius. It also draws a red odometry ghost and trail that drift away from the true pose, using an illustrative slip and gyro-bias model (`studio/odometry.js`).

**Known inconsistency:** the wheel radius is 0.165 m in `configs/robots/ugv_ratel_x.yaml` but 0.135 m in `RoverDynamicsParams` and the viewer. This is not resolved.

---

## 🔭 Roadmap & Future Work

- [x] Rebuild **Al Maktoum Desert (`sand`, 576 modules)** and **Agrisolar v2 (`agri`, 200 modules)** with 4K PBR terrain, framed glass PV modules, and 3D crops.
- [x] Upgrade **Europe (`europe`, 10,824 modules)** ground with 4K Poly Haven `grass_ground` PBR while preserving terrain relief and collisions.
- [x] Replace placeholder rover across all 3 maps and Studio with **UGV Ratel X 6×6**.
- [x] Integrate live **Open-Meteo + CAMS** real-time weather and solar irradiance in both Studio RC4 and Isaac Sim (`--live-weather` / `--live-hour`).
- [x] Benchmark live **Isaac Sim + ROS 2 Humble FAST-LIO2**, KISS-ICP, ORB-SLAM3, and VPR across all three parks.
- [ ] Train and benchmark multimodal soiling estimation (**`SolarFusion-MM`** uncertainty-aware power+weather+vision fusion + QLoRA **Gemma 4** local VLM comparator) on strict seed splits (`0–4` sealed).
- [ ] Calibrate electrical, thermal, and visual soiling models against physical test-rig and real rover measurements (RQ3).
- [ ] Add closed-loop wheel-terrain dynamics with slip/rutting and multi-rover fleet coordination.
- [ ] Provide containerized (Docker) CPU & ROS 2 evaluation images.

---

## Licence & Credits

SolarLab's own source code is released under the [**MIT Licence**](LICENSE), Copyright (c) 2026 Ayman Mohammed.

**Exception:** [`v6/orb.cc`](v6/orb.cc), the ORB-SLAM3 adapter, links ORB-SLAM3 and is [**GPL-3.0-or-later**](v6/COPYING).

The MIT Licence does not cover third-party work. With thanks to:

| Work | Author | Licence |
|---|---|---|
| [UGV Ratel X](https://sketchfab.com/3d-models/ugv-ratel-x-e36e98026ccc4ced8c62bac33ee2fa5c) rover model (modified) | [FLIGHTCLUB](https://sketchfab.com/flightclubua) | CC BY 4.0 |
| [Solar Farm HD](https://sketchfab.com/3d-models/solar-farm-hd-dfd12813fbdb4c23b895407ca7b0aaf2) Europe scan (modified, panels replaced) | [Adroneltd](https://sketchfab.com/Adroneltd) | CC BY 4.0 |
| Weather and air quality data | [Open-Meteo](https://open-meteo.com), Copernicus Atmosphere Monitoring Service / ECMWF | CC BY 4.0 |
| [CropCraft](https://github.com/Romea/cropcraft) crop models | Romea / CropCraft authors | Apache-2.0 |
| HDRI skies, ground textures, plants and props | [Poly Haven](https://polyhaven.com), [tevy.dev](https://tevy.dev), [Kenney](https://kenney.nl) | CC0 1.0 |
| [three.js](https://github.com/mrdoob/three.js) (bundled into Studio builds) | three.js authors | MIT |

NVIDIA Isaac Sim, ROS 2, FAST-LIO2, ORB-SLAM3, KISS-ICP and the place-recognition models are installed separately and keep their own licences. Full records: [`maps/CREDITS.md`](maps/CREDITS.md) and [`docs/licences.md`](docs/licences.md). Model weights and generated datasets are not published.

---

## Release Status (`v1.0.0` — Sealed)

**SolarLab `v1.0.0` (20 December 2026)** is the frozen, sealed stable release of the simulation platform. See [`RELEASE.md`](RELEASE.md) for the clean-clone reproducibility verification, checksummed release manifests, and synchronized workstation/GitHub state. Sealed thesis test seeds `0–4` remain untouched. Further multimodal AI modeling (`SolarFusion-MM`) and thesis experiments proceed in separate repositories without modifying this sealed platform release.
