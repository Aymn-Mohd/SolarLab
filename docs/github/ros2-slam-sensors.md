# ROS 2, SLAM and sensors

> **Track A: RC3 baseline.** These guides describe commit `f14b921` (SolarLab RC3) in this repository. Anything they name is tracked here, unless the text marks it as a private prerequisite. A clone does not include those prerequisites.

There are two ROS 2 interfaces. They use different topic names and frame names, so do not mix their TF trees or their RViz configurations.

| Interface | Source | Topics | Status |
| --- | --- | --- | --- |
| **A. Live Isaac SLAM** | `studio/isaac-slam.sh` and `maps/live_slam.py`, inside Isaac Sim, with FAST-LIO2 | Absolute names (`/velodyne_points`, `/imu/data`, `/rover/...`) | Experimental. Needs Isaac Sim 5.1, a GPU and the FAST-LIO2 build |
| **B. Recorded sensor bag** | `maps/observe.py` output replayed by `maps/bag.py` | `/clock`, `/tf` and `/solarlab/<name>` | Implemented. Needs ROS 2 Humble and the sensor snapshots |

## A. Live Isaac SLAM

Run from the repository root, on a Linux GPU workstation.

```bash
bash studio/isaac-slam.sh sand --check            # headless self-check
bash studio/isaac-slam.sh europe --out runs/slam/my-europe      # headless; writes the FAST-LIO2 log and map
bash studio/isaac-slam.sh agri --rviz             # window; also starts rviz2 with maps/slam.rviz
```

`--out DIR` must not exist yet. The script starts FAST-LIO2 (`.local/v6/fast/fastlio_mapping`) with `maps/lio.yaml` and then Isaac with `maps/live_slam.py`. Its other flags pass to `live_slam.py`: `--rgb-only`, `--sweeps-only`, `--speed` (default 0.5 m/s), `--warmup-s` (default 2.0 s stationary), `--weather clean|dust|wash|live`, `--hour`, `--cloud`, `--wind`, `--aod`, `--rain`, and the simulated sensor noise `--lidar-noise` (0.02 m), `--imu-acc-noise` (0.002), `--imu-gyr-noise` (0.001).

On exit the script copies `fastlio.log` and the FAST-LIO2 map (`fastlio_map.pcd`) into `--out`. The `live_slam.py` header says it also saves `fastlio.tum`, `reference.tum` and `odom.tum`. Check those files in the output folder. Without `--out` or `--check` it needs a display.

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
| `/Odometry` | `nav_msgs/Odometry` | FAST-LIO2 (external) | Depth 50 | Subscribed by `live_slam.py` |
| `/cloud_registered` | `sensor_msgs/PointCloud2` | FAST-LIO2 (external) | Depth 20 | Registered LiDAR map, shown in RViz |
| `/path` | `nav_msgs/Path` | Not in the repository (FAST-LIO2 external; shown in `slam.rviz`) | — | SLAM trajectory, as configured in RViz |

Rates come from the publisher calls in `maps/live_slam.py`. The camera and LiDAR both produce a frame on the 0.1 s simulation tick, so they match each other, not the IMU.

### TF tree (live)

```
map ── base_link ── imu_link ── lidar_link
          └──────── camera_optical
```

`map → base_link` is the simulated pose relative to the start. The offsets below `base_link` come from `maps/live_slam.py`. They are exact by construction, because they are simulator geometry, not a field calibration.

## B. Recorded sensor bag

Build the bag from analytic sensor snapshots, then replay it.

```bash
.local/v8/bin/python -m maps.observe data/maps/rc3/inputs.json SAMPLES_DIR SENSORS_DIR   # SENSORS_DIR must not exist
bash maps/bag.sh SENSORS_DIR BAG_DIR                                                    # BAG_DIR must not exist
source twin/env.sh
ros2 bag play BAG_DIR
```

`SAMPLES_DIR` is an output of `maps/samples.mjs`, which currently fails on RC3 inputs (see [Maps, Studio and exports](maps-and-studio.md#snapshot-export-currently-failing-on-rc3)). `maps/observe.py` reads only `<SAMPLES_DIR>/<park>-mature/dust-rows.csv` and `dust-panels.csv`, and only `samples.mjs` writes them. The day export does not, so this route has no RC3 alternative yet. `maps.observe` and `maps.bag` need the private inputs. `bag.py` checks every message's SHA-256 after it writes the bag and prints `<name> <count> messages PASS`.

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
- **Domains.** `twin/env.sh` sets `ROS_DOMAIN_ID` to 85 by default. `studio/isaac-slam.sh` uses `SOLAR_SLAM_DOMAIN`, default 105. Set the same value in each terminal, or RViz will see nothing. Both scripts set `ROS_LOCALHOST_ONLY=1`.

## Calibration and FAST-LIO2 settings

| Quantity | Value | Where |
| --- | --- | --- |
| IMU origin in `base_link` | (0, 0, 0.40) m | `maps/live_slam.py` `T_BASE_IMU` |
| LiDAR origin in `base_link` | (0, 0, 0.85) m | `T_BASE_LIDAR` |
| Camera origin in `base_link` | (0.35, 0, 0.62) m, rotated by Rz(−90°) then Rx(+90°) | `T_BASE_CAM`, `CAM_LOCAL` |
| LiDAR to IMU extrinsic | (0, 0, 0.45) m, `extrinsic_est_en: false` | `maps/lio.yaml` |
| LiDAR type and channels | type 2 (OS1-like), 32 scan lines, 10 Hz, blind zone 0.4 m | `maps/lio.yaml` |
| Filter and map size | `filter_size_surf` 0.25, `filter_size_map` 0.25, `cube_side_length` 1000 | `maps/lio.yaml` |

The extrinsic is exact in simulation. There is no online extrinsic estimation and no field calibration. A real rover needs its own calibration, which this release does not provide.

## Sensor timing

- **Live:** IMU at 200 Hz (20 samples per 0.1 s tick). LiDAR and camera on the 0.1 s tick (10 Hz). The live run uses simulated time, so wall-clock speed does not change the data.
- **Recorded:** each frame has one timestamp, `ns`, from `summary.json`. Every message in that frame uses it. The RC1 evidence set was documented as 2 Hz analytic snapshots every 7 m (see `maps/README.md`). Check the `ns` spacing in your own `summary.json` before you rely on it.
- The RTX pilot (`v88/drive.py --pilot`) uses 20 Hz simulated RGB-D frames, separate from the recorded bag. It is experimental.

## Evaluation

- `maps/paper_eval_slam.py` computes ATE with Umeyama alignment, RPE and tracking percentage for ORB-SLAM3 (monocular and RGB-D) and for wheel and gyro odometry, against a reference trajectory (its header lists these). It needs the outputs of those runs, which are not in the clone. It was not run in this pass.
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
| `samples.mjs` fails with `576 !== 60` | Stale RC1 counts in the script | Known. See [Maps, Studio and exports](maps-and-studio.md#snapshot-export-currently-failing-on-rc3) |
| WebGL 2 unavailable in the browser Studio | Hardware acceleration off | Enable acceleration in the browser settings and restart |
| Studio download blocked | The browser blocks local downloads | Allow downloads for the local file |
