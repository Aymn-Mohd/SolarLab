# ROS 2, SLAM and sensors

> **Track A: RC4 final revision.** These guides describe SolarLab's unified RC4 baseline in this repository. Anything they name is tracked here, unless the text marks it as a private prerequisite. A clone does not include those prerequisites.

The three rover ROS 2 Humble interfaces share one canonical contract defined in [`maps/ros2_schema.py`](../../maps/ros2_schema.py) (default `ROS_DOMAIN_ID=105`, `ROS_LOCALHOST_ONLY=1`, REP-105 TF tree `map → odom → base_link → sensors`, and RELIABLE QoS for FAST-LIO2 compatibility). Legacy `/solarlab/*` names remain available via `--legacy` (`maps/bag.py`) or `SOLARLAB_ROS_SCHEMA=legacy` (`twin/bridge.py`).

| Interface | Source | Topics | Status |
| --- | --- | --- | --- |
| **A. Live Isaac SLAM + Localizer** | `studio/isaac-slam.sh`, `maps/live_slam.py`, `maps/localizer.py`, `maps/physx_rover.py`, `launch/rover_state_publisher.launch.py` | Canonical (`maps/ros2_schema.py`: `/velodyne_points`, `/imu/data`, `/rover/*`, `/solarlab/localization/*`) | Verified on ZBOX (6×6 PhysX wheel drive, variable-speed, night LiDAR-only, live FAST-LIO2 + `SolarParkLocalizer`) |
| **B. Recorded sensor bag** | `maps/observe.py` output replayed by `maps/bag.py` | Canonical by default (`--legacy` for `/solarlab/*` + `inspection_optical`) | Implemented; `maps/samples.mjs` fixed for RC3/RC4 (`576 / 10,824 / 200` modules) |
| **C. Digital-twin bridge & Nav2/EKF** | `twin/bridge.py`, `twin/nav.sh`, `twin/env.sh` | Canonical by default (`SOLARLAB_ROS_SCHEMA=legacy` for `/solarlab/*`) | Implemented; default `ROS_DOMAIN_ID=105` |

## A. Live Isaac SLAM, 6×6 PhysX Drive & Night Autonomy

Run from the repository root, on a Linux GPU workstation. Rover geometry, sensor extrinsics, PhysX dynamics, renderer anti-aliasing (`4 = DLAA`, `3 = DLSS`), and ROS 2 TF ownership are validated pre-launch from [`configs/solarlab.yaml`](../../configs/solarlab.yaml) and [`configs/robots/ugv_ratel_x.yaml`](../../configs/robots/ugv_ratel_x.yaml).

```bash
bash studio/isaac-slam.sh sand --physics --variable-speed --out runs/slam/sand-physx   # 6x6 PhysX wheel drive + variable speed
bash studio/isaac-slam.sh sand --night --physics --target-row 2 --out runs/slam/night  # pitch-black night LiDAR-only dispatch
bash studio/isaac-slam.sh agri --live-weather --rviz                                   # live weather + FAST-LIO2 + RSP + RViz2
bash studio/isaac-slam.sh europe --night --kinematic --check                           # headless self-check
```

`--out DIR` must not exist yet. The script starts FAST-LIO2 (`.local/v6/fast/fastlio_mapping` with `maps/lio.yaml`), `robot_state_publisher` (`launch/rover_state_publisher.launch.py` with `assets/robots/ugv_ratel_x/ugv_ratel_x.urdf`, unless `--no-rsp`), and Isaac Sim (`maps/live_slam.py`). Supported flags include `--physics` / `--kinematic`, `--night` (22:00 local hour, dark sky, RGB disabled), `--variable-speed` (`0.25–0.85 m/s` with corner slowdowns), `--target-row N` (closed-loop autonomous navigation using `SolarParkLocalizer` estimates only), `--aa dlaa|dlss|fxaa`, `--live-weather`, `--live-hour H`, `--rgb-only`, `--sweeps-only`, `--speed`, `--warmup-s`, and sensor noise flags.

On exit the script copies `fastlio.log` and `fastlio_map.pcd` into `--out`. `live_slam.py` also saves `fastlio.tum`, `reference.tum`, `reference_map.tum`, `odom.tum`, `localized.tum` (from `SolarParkLocalizer`), and `done.json` (including live localization ATE, wrong-row rate, wheel slip, physics clock per tick, and target-row arrival error).

### Live 6×6 PhysX verification (ZBOX, RTX 4070, 19 Dec 2026)

Closed-loop PhysX wheel drive, live FAST-LIO2 and `SolarParkLocalizer` in the map frame, with no ground truth in the loop. Outputs are in `runs/final_v2/<case>/done.json`.

| Case | Command flags | Route | Loc. ATE | Wrong row | Max cross-track | Wheel slip | Result |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Sand, day | `sand --physics --variable-speed` | 228.9 m | 0.149 m | 0 % | 0.34 m | 7.9 % | Route finished |
| Sand, night dispatch | `sand --physics --night --variable-speed --target-row 2` | — | 0.091 m | 0 % | — | 10.8 % | Row 2 reached in 55 s, true arrival error 0.37 m |
| Agrisolar, night | `agri --physics --night --variable-speed` | 188.4 m | 0.531 m | 0 % | 0.32 m | 2.4 % | Route finished |
| Europe, night | `europe --physics --night --variable-speed` | 234.8 m | 0.733 m | 0 % | 1.08 m | 16.2 % | Route finished |

Physics advanced exactly 0.10 s per tick in every run (`physx_sim_dt_s`). Localizer runtime was 1.0–2.3 ms per frame.

Known limits:
- **Agrisolar:** along-row error builds to 0.6–0.9 m mid-corridor and corrects at the row ends.
- **Europe:** single headland excursions reach 2.5 m, although the median error is 0.14 m.

Fixes made in this revision:
- **Physics clock:** `world.step(render=True)` had been adding a `rendering_dt` of hidden physics steps to every tick, which made odometry under-count motion by 1.9×. Physics substeps now run with `render=False`, followed by `World.render()`.
- **Odometry noise:** `sigma_ds` was raised from 0.05 to 0.3, because skid-steer wheels over-report travel when stalled in headland turns.
- **Arrival tolerance:** the controller now stops at 0.25 m, inside the 0.35 m arrival tolerance.
- **Wrong-row metric:** it now uses the route's corridor numbering.

### Topics published or used

| Topic | Type | Publisher | Rate or depth | Notes |
| --- | --- | --- | --- | --- |
| `/clock` | `rosgraph_msgs/Clock` | `live_slam.py` | Per tick | Simulation time |
| `/tf` | `tf2_msgs/TFMessage` | `live_slam.py` | Depth 50 | `map → base_link → imu_link → lidar_link` and `base_link → camera_optical` |
| `/tf_static` | `tf2_msgs/TFMessage` | `live_slam.py` | Depth 10 | Static sensor offsets |
| `/velodyne_points` | `sensor_msgs/PointCloud2` | `live_slam.py` | 10 Hz, depth 20 | Frame `lidar_link`. Fields `x y z intensity time ring`. Input to FAST-LIO2 |
| `/imu/data` | `sensor_msgs/Imu` | `live_slam.py` | 200 Hz (20 samples per 0.1 s tick), depth 200 | Frame `imu_link`. Input to FAST-LIO2 |
| `/rover/rgb/image_raw` | `sensor_msgs/Image` | `live_slam.py` | Per camera tick (0.1 s) | Frame `camera_optical`, 640×480 by default |
| `/rover/depth/image_raw` | `sensor_msgs/Image` | `live_slam.py` | Per camera tick | Same frame and tick as RGB |
| `/rover/rgb/camera_info` | `sensor_msgs/CameraInfo` | `live_slam.py` | Per camera tick | Camera intrinsics for RGB |
| `/rover/odom` | `nav_msgs/Odometry` | `live_slam.py` | Depth 20 | Wheel and gyro estimate |
| `/rover/GT_Trajectory` | `nav_msgs/Path` | `live_slam.py` | Depth 10 | Ground truth. Frame `camera_init` |
| `/rover/joint_states` | `sensor_msgs/JointState` | `live_slam.py` | 10 Hz | 6-wheel UGV Ratel X joint positions/velocities consumed by `robot_state_publisher` |
| `/solarlab/localization/pose` | `geometry_msgs/PoseStamped` | `live_slam.py` (`SolarParkLocalizer`) | 10 Hz | Live map-frame pose estimate (day, haze, variable-speed, or night LiDAR-only) |
| `/solarlab/localization/status` | `std_msgs/String` (JSON) | `live_slam.py` (`SolarParkLocalizer`) | 10 Hz | `corridor_id`, `corridor_conf`, `scan_score`, `vpr_used`, `mode`, `runtime_ms` |
| `/Odometry` | `nav_msgs/Odometry` | FAST-LIO2 (external) | Depth 50 | Subscribed by `live_slam.py` |
| `/cloud_registered` | `sensor_msgs/PointCloud2` | FAST-LIO2 (external) | Depth 20 | Registered LiDAR map, shown in RViz |
| `/path` | `nav_msgs/Path` | Not in the repository (FAST-LIO2 external; shown in `slam.rviz`) | — | SLAM trajectory, as configured in RViz |

Rates come from the publisher calls in `maps/live_slam.py`. The camera and LiDAR both produce a frame on the 0.1 s simulation tick, so they match each other, not the IMU.

### TF tree (REP-105 unified)

```
map ── odom ── base_link ── imu_link ── lidar_link
  │               ├── camera_link ── camera_optical
  │               ├── thermal_link / gnss_link / 6 wheel links (robot_state_publisher)
  └── camera_init (FAST-LIO2 origin)
```

`map → odom` is published by `SolarParkLocalizer`, `odom → base_link` is published by odometry when `ros2.publish_odom_tf: true`, and `base_link → sensors/wheels` is owned by `robot_state_publisher` (or `/tf_static` when `--no-rsp` is passed). No child frame has two parents.

## B. Recorded sensor bag

Build the bag from analytic sensor snapshots, then replay it.

```bash
.local/v8/bin/python -m maps.observe data/maps/rc3/inputs.json SAMPLES_DIR SENSORS_DIR   # SENSORS_DIR must not exist
bash maps/bag.sh SENSORS_DIR BAG_DIR                                                    # BAG_DIR must not exist
source twin/env.sh
ros2 bag play BAG_DIR
```

`SAMPLES_DIR` is produced by `node maps/samples.mjs data/maps/rc3/inputs.json SAMPLES_DIR`, which now supports the RC3/RC4 module counts (`576 / 10,824 / 200` modules, `12 / 24 / 5` rows) as well as legacy RC1 inputs. `maps/bag.py` writes canonical topics/frames from `maps/ros2_schema.py` by default (pass `--legacy` for the older `/solarlab/*` and `inspection_optical` names), verifies every message's SHA-256, and prints `<name> <count> messages PASS canonical`.

`bag.py` expects `sand/`, `europe/` and `agri/` folders under `SENSORS_DIR`, each with `summary.json` and one `NNN.npz` per frame.

### Topics in the recorded bag

| Topic | Type | Frame | Content |
| --- | --- | --- | --- |
| `/clock` | `rosgraph_msgs/Clock` | — | Frame timestamp (`ns` from `summary.json`) |
| `/tf` | `tf2_msgs/TFMessage` | `map`, `lidar`, `inspection_optical` | `map → lidar` is the estimated LiDAR pose. `lidar → inspection_optical` is the camera mount |
| `/solarlab/lidar` | `sensor_msgs/PointCloud2` | `lidar` | `x y z intensity` in metres |
| `/solarlab/imu` | `sensor_msgs/Imu` | `lidar` | Accelerations (m/s²) and angular rates (rad/s). No orientation |
| `/solarlab/meters` | `std_msgs/String` (JSON) | — | Layout, snapshot case, row DC power in W per row, GNSS ENU and wheel angles |
| `/solarlab/camera_info` | `sensor_msgs/CameraInfo` | `inspection_optical` | 160×120 inspection camera, `K = [80, 0, 79.5, 0, 80, 59.5, 0, 0, 1]` |
| `/solarlab/rgb` | `sensor_msgs/Image` | `inspection_optical` | `rgb8` |
| `/solarlab/depth` | `sensor_msgs/Image` | `inspection_optical` | `16UC1`, metres × 5000 (divide by 5000 to get metres) |
| `/solarlab/instance` | `sensor_msgs/Image` | `inspection_optical` | `16UC1` instance IDs |
| `/solarlab/semantic` | `sensor_msgs/Image` | `inspection_optical` | `mono8` semantic classes |
| `/solarlab/thermal` | `sensor_msgs/Image` | `inspection_optical` | `16UC1`, centikelvin (divide by 100 for kelvin) |

The bag uses `lidar` and `inspection_optical` as frame names, and it has no ground-truth topic. The true base pose is stored in `summary.json` (`history[*].poses.base`). Use it for evaluation only, never as an estimator input.

Encodings: depth and thermal are written by `v8/sensors.py` (`round(z × 5000)` and `round(100 × (273.15 + T))`). The sensor noise in thermal is 0.05 K standard deviation in the analytic model.

## RViz

- **Live.** `bash studio/isaac-slam.sh <map> --rviz` opens `maps/slam.rviz`. Its fixed frame is `camera_init`, which FAST-LIO2 uses. Displays: TF, Live 3D SLAM Map (`/cloud_registered`), Live LiDAR Scan (`/velodyne_points`), SLAM Trajectory (`/path`), Ground Truth (`/rover/GT_Trajectory`) and Forward RGB Camera (`/rover/rgb/image_raw`).
- **Replay.** Open RViz2 with the same ROS environment (`source twin/env.sh`), set the fixed frame to `map` and add `/solarlab/lidar` as a `PointCloud2`, with decay time 20 s. The RC3 guide `maps/README.md` gives the same steps.
- **Domains.** Both `twin/env.sh` and `studio/isaac-slam.sh` now default to `ROS_DOMAIN_ID=105` (`maps/ros2_schema.py` `DEFAULT_DOMAIN_ID = 105`) and `ROS_LOCALHOST_ONLY=1`.

## Calibration and FAST-LIO2 settings

| Quantity | Value | Where |
| --- | --- | --- |
| IMU origin in `base_link` | (0, 0, 0.40) m | `maps/live_slam.py` `T_BASE_IMU` |
| LiDAR origin in `base_link` | (0, 0, 0.85) m | `T_BASE_LIDAR` |
| Camera origin in `base_link` | (0.35, 0, 0.62) m, rotated by Rz(−90°) then Rx(+90°) | `T_BASE_CAM`, `CAM_LOCAL` |
| LiDAR to IMU extrinsic | (0, 0, 0.45) m, `extrinsic_est_en: false` | `maps/lio.yaml` |
| LiDAR type and channels | type 2 (OS1-like), 32 scan lines, 10 Hz, blind zone 0.4 m | `maps/lio.yaml` |
| Filter and map size | `filter_size_surf` 0.25, `filter_size_map` 0.25, `cube_side_length` 1000 | `maps/lio.yaml` |
| Depth image encoding | uint16 millimetres (factor 1000, valid to 65.5 m), written to `done.json` as `depth_map_factor` | `maps/live_slam.py` `DEPTH_MAP_FACTOR` |
| Wheel radius | **inconsistent:** 0.165 m in `configs/robots/ugv_ratel_x.yaml` (passed to PhysX by `live_slam.py`), 0.135 m as the `RoverDynamicsParams` default and in the Studio viewer | unresolved, see note below |
| Odometry error profile | `nominal` (default, 0.6 % encoder noise) or `stressed` (4 % / 8 % slip, 0.002 rad/s gyro bias + random walk, 2 % encoder noise); placeholders, not calibrated | `configs/robots/ugv_ratel_x.yaml` `odometry` |

Captures before 20 Dec 2026 (`runs/paper/slam`) wrote depth at factor 5000, which wraps beyond 13.1 m. `paper_eval_slam.py` now reads the factor from `done.json` and falls back to 5000 for those legacy runs. The wheel-radius mismatch was found on 20 Dec 2026 and was not resolved. Results that depend on the radius (wheel odometry, viewer wheel spin) use the value named in each report.

The extrinsic is exact in simulation. There is no online extrinsic estimation and no field calibration. A real rover needs its own calibration, which this release does not provide.

## Sensor timing

- **Live:** IMU at 200 Hz (20 samples per 0.1 s tick). LiDAR and camera on the 0.1 s tick (10 Hz). The live run uses simulated time, so wall-clock speed does not change the data.
- **Recorded:** each frame has one timestamp, `ns`, from `summary.json`. Every message in that frame uses it. The RC1 evidence set was documented as 2 Hz analytic snapshots every 7 m (see `maps/README.md`). Check the `ns` spacing in your own `summary.json` before you rely on it.
- The RTX pilot (`v88/drive.py --pilot`) uses 20 Hz simulated RGB-D frames, separate from the recorded bag. It is experimental.

## Evaluation

- `maps/paper_eval_slam.py` computes ATE with Umeyama alignment, RPE and tracking percentage for ORB-SLAM3 (monocular and RGB-D) and for wheel and gyro odometry, against a reference trajectory (its header lists these). It needs the outputs of those runs, which are not in the clone.
- `paper_eval_slam.py --orb-only RUN_DIR...` (20 Dec 2026) also scores ORB-SLAM3 per Atlas map and per corridor, and repeats each run with loop closing off. The old single global alignment mostly measured false loop closures between similar rows and Atlas fragmentation, not tracking accuracy. See [`docs/reports/orb-slam3-diagnosis.md`](../reports/orb-slam3-diagnosis.md).
- `maps/eval_localizer.py --odom-profile recorded nominal stressed` re-simulates wheel and gyro odometry with each error profile and replays it through `SolarParkLocalizer`. See [`docs/reports/odometry-stress.md`](../reports/odometry-stress.md). The old wheel + gyro benchmark numbers (0.03–0.11 m) came from ideal kinematic replay and match only the `nominal` profile.
- For live runs, use `/rover/GT_Trajectory` or the `reference.tum` and `odom.tum` outputs named in the `live_slam.py` header. Align the two trajectories before you compare them. `paper_eval_slam.py` uses Umeyama alignment for this.
- The RC1 notes in `maps/README.md` report that wheel and gyro odometry beat the point-to-plane ICP demo on the three routes. Those numbers are historical and were not rerun here.

## Reproducibility

- Use seed 100. Seeds 0 to 4 are rejected by the Studio engine.
- Recorded bags are deterministic for fixed inputs: `bag.py` checks message hashes, and `maps/regress.sh` compares CSV bytes against a reference.
- Live SLAM uses simulated sensor noise with fixed parameters, but GPU rendering, FAST-LIO2 threading and the wall-clock pace can change results. This was not tested across machines.
- Record the exact command, the `inputs.json` file, `lio.yaml`, `fastlio.log` and the git commit hash with every run.

## Troubleshooting

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| `exit 2`, no window | No `DISPLAY` and no `--out` or `--check` | Use a graphical session, or add `--out` or `--check` |
| `exit 75` | Hold marker, or `.local/gpu.lock` held | Check with the workstation owner. Do not delete the marker or the lock |
| `Another SolarLab GPU job holds the lock.` | A GPU job is running | Wait for it to finish |
| `--out` already exists | Output folders must be new | Choose a new name |
| RViz empty | Wrong fixed frame or ROS domain | Use `camera_init` for live and `map` for the bag. Match `ROS_DOMAIN_ID` in all terminals |
| `ros2` cannot find topics | ROS overlay not sourced | `source twin/env.sh` (needs `/opt/ros/humble` and `.local/rosinstall`) |
| Native weather fails with a `node` error | Headless runs call `/usr/bin/node` | Install Node at that path, or use the browser Studio for electrical views |
| FAST-LIO2 starts, no `/cloud_registered` | LiDAR or IMU topic names do not match `maps/lio.yaml` | Check `/velodyne_points` and `/imu/data` with `ros2 topic list` |
| `samples.mjs` fails with count mismatch | Passing an unsupported custom park layout | RC3/RC4 (`576/10,824/200`) and legacy RC1 (`60/10,824/90`) counts are both supported in `maps/samples.mjs` |
| WebGL 2 unavailable in the browser Studio | Hardware acceleration off | Enable acceleration in the browser settings and restart |
| Studio download blocked | The browser blocks local downloads | Allow downloads for the local file |
