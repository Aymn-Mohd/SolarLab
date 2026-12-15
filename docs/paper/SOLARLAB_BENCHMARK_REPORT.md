# SolarLab: Multi-Scene Isaac Sim Live SLAM, Visual Place Recognition, and Coupled Dust-to-Energy Benchmark (RC2)

> **Provenance & Scope Notice:** All simulation outputs, sensor streams, electrical curves, and cleaning ROI metrics reported in this benchmark are **synthetic and uncalibrated**, generated deterministically on **dev seed 100** (`configs/maps.yaml`, `data/maps/rc2/SolarLab-Maps.usda`, `data/maps/rc2/inputs.json`). Sealed thesis test seeds (`0–4`) and the paused `v0.9` campaign remain untouched.

---

## Abstract

Autonomous inspection and cleaning robots operating in utility-scale solar and agrivoltaic parks face two coupled challenges: (1) **perceptual aliasing and geometric corridor degeneracy** across long, visually self-similar rows under changing solar angles and airborne dust, and (2) **strongly non-linear electrical power losses** when non-uniform dust deposits interact with series-connected photovoltaic (PV) strings and bypass diodes.

This report presents the complete **SolarLab RC2** multi-map benchmark across three contrasting environments integrated into **NVIDIA Isaac Sim 5.1** with the **UGV Ratel X** 6×6 inspection rover (CC-BY-4.0, FLIGHTCLUB) and live **ROS 2 Humble** + **FAST-LIO2** SLAM:
1. **Sand (Dubai):** 60 modules (5 rows, 33.0 kWp), flat low-contrast desert terrain, 101.4 m 4-corridor serpentine.
2. **Agrisolar v2 (Lake Constance):** Rebuilt from scratch with 200 framed glass modules (5 elevated 4.2 m rows, 110.0 kWp), 4K Poly Haven PBR `farm_furrows` and `grass_ground` terrain, 4K HDRI skies (`farm_field_4k.exr` daytime / `sunset_meadow_path_4k.exr` low-sun), pure 3D USDZ crops (CropCraft maize, beans, vines; Tevy potatoes & tomatoes) across 4 phenology stages plus farm landmarks (barn, silos, windpump, tractor, fences), 188.4 m 4-corridor serpentine (verified in PhysX with 0 collisions and 4/4 obstacle-stop ram checks).
3. **Europe (Freiburg):** 10,824 scan-reconstructed modules (24 rows, 128 tables, 2.435 MWp) on sloped terrain upgraded with **4K Poly Haven `grass_ground` PBR** (opaque MaterialX multi-UV shader blending 4K tiled grass diffuse/normal/roughness with feathered gravel service roads), 234.8 m 4-corridor loop with southern gate return.

Adapting the **MarsLab** (`2609.34702v1`) multi-scene SLAM and Visual Place Recognition (VPR) protocols alongside coupled optical-to-electrical and cell-resolved CEC bypass-diode physics, we establish five core results:
- **Live Tightly-Coupled LiDAR–Inertial SLAM (FAST-LIO2)** achieves **0.063 m** (0.06% drift) on Sand, **0.066 m** (0.04% drift) on Agrisolar v2, and **0.220 m** (0.09% drift) on the 235 m sloped Europe farm—**15–191× more accurate than LiDAR-only KISS-ICP (1.01–42.10 m)**, which suffers severe corridor scan-matching slip without IMU fusion.
- **Visual SLAM (ORB-SLAM3)** exhibits high tracking continuity on textured 4K PBR ground (**93.4–100.0% tracked** across Agrisolar v2 and Europe 4K grass) yet still suffers severe multi-corridor turn drift (**6.73–21.29 m ATE**), demonstrating why LiDAR–inertial fusion is essential for long multi-row solar patrols.
- **Visual Place Recognition (VPR)** exposes strong **row-level perceptual aliasing** on uniform desert parks versus landmark-rich agrivoltaic/meadow sites: under Day (12:00) → Low-Sun (17:00) shadow shift on Sand (75% uniform corridor chance), NetVLAD suffers **45.0% Wrong-Row Rate (WRR)** and 57.8% 2 m Recall@1, whereas **BoQ** and **MixVPR** cut Sand WRR to **16.0–16.3%** and achieve **0.0% WRR / 99.1–99.6% R@1** on Agrisolar v2 and **0.0–1.6% WRR / 95.0–99.5% R@1** on Europe 4K grass.
- **Optical-to-Electrical Weather & Dust Coupling** verifies exact mass conservation ($\le 1.6 \times 10^{-16}\text{ kg}$ error across 4,096 settling parcels), 100.0% mechanical wash recovery, rainfall wash recovery curves (5–30 mm/h), full 24-row Europe daily energy profiles (12,159.5 kWh/day), Agrisolar v2 daily energy (776.2 kWh/day across 200 modules), and Agrisolar v2 crop-plane light transmission (**52.2–52.7%** under PV for beans, **40.3–43.6%** for maize borders, and **94.9%** in open vegetable gaps).
- **Cell-Resolved CEC Single-Diode + Bypass-Diode String Physics** (with strictly monotone lower-edge accumulation) demonstrates that linear optical soiling ratios severely underestimate real electrical losses: at matched 90% area-mean optical transmission (10% optical loss), lower-edge dust causes **52.6–52.9% DC loss (5.26–5.29× optical loss)** on `full72` strings because the deposit spans all three substrings simultaneously (`0/36` bypass diodes active). Half-cut `half144` modules halve the penalty (**24.2–24.4%** at SR 0.90; **30.0%** vs. **56.2%** at SR 0.75). Against an uncalibrated placeholder meter-side wash energy cost of **0.060 kWh/string**, a single wash recovers **44.5–132.6 kWh** over 7 days (payback **< 15 minutes of sun**) and yields **85×–1,057× annualized clear-sky solstice/equinox net energy ROI** under biweekly cleaning.

---

## 1. Live Isaac Sim 5.1 + ROS 2 Humble SLAM & Rover Integration

### 1.1 Architecture & Verification
All three maps (`sand`, `europe`, `agri`) are unified inside a single USD stage (`data/maps/rc2/SolarLab-Maps.usda`) selectable via `/World`'s `map` variant set (with variant selection applied before the first Hydra update to avoid stale `PointInstancer` leakage) and launched through [`studio/isaac-map.sh`](../../studio/isaac-map.sh), [`studio/isaac-slam.sh`](../../studio/isaac-slam.sh), and [`maps/live_slam.py`](../../maps/live_slam.py). The runtime integrates:
- **UGV Ratel X Inspection Rover (`v86/ground.py`):** 6×6 tracked-style wheeled UGV (`UGV_Ratel_X.usdz`, CC-BY-4.0 by FLIGHTCLUB), scaled uniformly at `0.54×` (`0.645 m` wide, `1.024 m` long, `0.717 m` tall), grounded flush at `z = 0` facing `+X` forward, with cleared forward RGB-D camera (`T_BASE_CAM = [0.35, 0, 0.62] m`) and top-mounted RTX LiDAR (`T_BASE_LIDAR = [0, 0, 0.85] m`, `T_BASE_IMU = [0, 0, 0.40] m`, `extrinsic_T = [0, 0, 0.45] m`).
- **Native Isaac Sim 5.1 RTX 3D LiDAR:** Ouster OS1 32-channel 10 Hz (`OS1_REV6_32ch10hz512res`, ~10k–12k returns/scan, 2 cm Gaussian range noise), packed into Velodyne-compatible 24-byte `PointCloud2` packets on `/velodyne_points`.
- **200 Hz Inertial Measurement Unit (`/imu/data`):** Terrain-aligned specific force + angular rate with Gaussian noise ($\sigma_a = 0.002\text{ m/s}^2$, $\sigma_g = 0.001\text{ rad/s}$); all 20 substeps (`0.005 s`) are integrated into the `odom.tum` wheel+gyro dead-reckoning baseline.
- **640 × 480 RTX RGB-D Camera:** $f_x = f_y = 384.0\text{ px}$, fixed exposure (`/rtx/post/histogram/enabled = False`), Beer-Lambert aerial perspective veiling for $\mathrm{AOD} > 0.08$, and metric depth scaled by $5000\text{ px/m}$.
- **Live ROS 2 Humble `fastlio_mapping` (FAST-LIO2):** Executed concurrently over `rmw_fastrtps_cpp` (`ROS_LOCALHOST_ONLY=1`), subscribing to `/velodyne_points` and `/imu/data`, publishing `/Odometry`, `/path`, and `/cloud_registered` (saved directly to standard binary PCD v0.7 `fastlio_map.pcd`), with optional live RViz2 (`maps/slam.rviz`) and `/rover/cmd_vel` teleoperation.
- **Offline Single-File Studio (`SolarLab-Studio.html`, 18 MB):** Embeds compressed UGV Ratel X GLB (`1.63 MB`), Europe's 4K-derived grass PBR tiles + gravel tracks, Agrisolar v2's 200 modules across 4 crop stages, and Sand's 60 modules; verified with automated Playwright QA (`STUDIO QA PASS`: 60 / 10,824 / 200 modules, row/panel CSVs, 24 h ZIP export, dust pulse, night zero, mechanical wash, and solid obstacle checks).

**Verified integration checks (ZBOX RTX 4070 Laptop 8 GB, Ubuntu 22.04):**
- `bash studio/isaac-map.sh agri --check` passed `STAGE_READY` across all 3 variants (`agrisolar`, `europe`, `dubai`) with UGV Ratel X.
- Live `/World` variant switching passed headless (`SWITCH_CHECK_OK`) in `maps/live_slam.py`.
- **Agrisolar v2 PhysX verification (`runs/maps/physx_agri_v2/result.json`):** 4/4 obstacle-stop ram tests stopped cleanly at the perimeter fence (`1.83 m`), PV steel column (`1.28 m`), inverter utility box (`1.18 m`), and tool shed (`1.65 m`), and the full **188.37 m** 4-corridor serpentine patrol completed within `0.6 m` tolerance (`max_off_route_m = 0.51 m`, `min_upright_cos = 1.0`, `min_body_z_m = 0.24 m`, zero rollovers, zero ground falls).
- Full live FAST-LIO2 throughput: **95.6%** on Sand (1,957/2,048 scans, 312,501 map pts), **96.8%** on Agrisolar v2 (3,667/3,787 scans, 1,039,689 map pts), and **96.1%** on Europe 4K grass (4,533/4,717 scans, 723,357 map pts).

### 1.2 Controlled Illumination & Dust/Haze Scene Sweeps (MarsLab Fig. 5 & Fig. 6)
From a fixed corridor pose inside each park ($d = 18.0\text{ m}$ on Sand/Agrisolar v2; $d = 22.0\text{ m}$ on Europe), we sweep local solar hour (`07:00, 10:00, 12:00, 15:00, 17:00` at clean `AOD = 0.05` — automatically swapping `sunset_meadow_path_4k.exr` at low sun on Agrisolar v2) and atmospheric dust/haze (`AOD = 0.05` clean, `0.45` moderate, `1.00` heavy at `12:00`).

![Controlled Solar Illumination and Dust/Haze Sweeps across all 3 maps](figures/fig01_scene_sweeps.png)
*Figure 1: Controlled illumination sweep (left, MarsLab Fig. 5) and progressive dust/haze sweep (right, MarsLab Fig. 6) rendered in Isaac Sim 5.1 across Sand (Dubai), Agrisolar v2 (Lake Constance), and Europe 4K grass (Freiburg).*

---

## 2. Multi-Scene SLAM Benchmark (MarsLab Tables IV–V, Figs. 8–10)

### 2.1 Shared Ground-Truth Trajectories
All modalities are evaluated on identical smooth multi-corridor ground-truth trajectories (`maps/routes.py`, rover speed $0.5\text{ m/s}$, 10 Hz sensor logging, TUM format).

| Scene | Modules | Rows | Capacity (kWp) | GT Length (m) | Corridors | RGB-D Frames | LiDAR Scans | FAST-LIO2 Map Pts |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Sand (Dubai)** | 60 | 5 | 33.0 | 101.4 | 4 | 2,028 | 2,048 | 312,501 |
| **Agrisolar v2 (Lake Constance)** | 200 | 5 | 110.0 | 188.4 | 4 | 3,767 | 3,787 | 1,039,689 |
| **Europe 4K Grass (Freiburg)** | 10,824 | 24 | 2,435.4 | 234.8 | 4 | 4,697 | 4,717 | 723,357 |

![Shared Ground-Truth Trajectories across all 3 maps](figures/fig02_gt_trajectories.png)
*Figure 2: Shared multi-corridor ground-truth trajectories colored by corridor index (adapted from MarsLab Fig. 10).*

### 2.2 Quantitative Multi-Modality SLAM Results
All metric estimators are scored by **Umeyama SE(3) ATE RMSE (m)**, 1.0 s translational **RPE (m)**, and **Drift (% of trajectory length)**; monocular ORB-SLAM3 uses **Umeyama Sim(3)** alignment. KISS-ICP is evaluated at 2 Hz (`stride = 5`, 0.25 m/step, `voxel_size = 0.8 m`, skipping stationary warmup) to match its motion model at 0.5 m/s rover speed.

| Scene | Method | Modality | Dust (AOD) | ATE RMSE (m) | RPE (m) | Drift (%) | Tracked (%) | Maps / Resets |
|---|---|---|:---:|---:|---:|---:|---:|:---:|
| **Sand (101.4 m)** | ORB-SLAM3 Mono | RGB (Sim3) | 0.05 | 8.570 | 0.656 | 8.45% | 82.2% | 3 / 0 |
| | ORB-SLAM3 Mono | RGB (Sim3) | 1.00 | 8.453 | 0.727 | 8.33% | 79.6% | 7 / 0 |
| | ORB-SLAM3 RGB-D | RGB-D (SE3) | 0.05 | 6.726 | 0.895 | 6.63% | 100.0% | 1 / 0 |
| | ORB-SLAM3 RGB-D | RGB-D (SE3) | 1.00 | 7.058 | 0.920 | 6.96% | 100.0% | 1 / 0 |
| | Wheel + Gyro Odom | Enc.+IMU | N/A | 0.113 | 0.005 | 0.11% | 100.0% | — |
| | KISS-ICP | 3D LiDAR | N/A | 4.939 | 0.647 | 4.87% | 100.0% | — |
| | **FAST-LIO2 (Live ROS 2)** | **LiDAR+IMU** | **N/A** | **0.063** | **0.026** | **0.06%** | **100.0%** | **—** |
| **Agrisolar v2 (188.4 m)** | ORB-SLAM3 Mono | RGB (Sim3) | 0.05 | 18.478 | 0.539 | 9.81% | 95.4% | 6 / 0 |
| | ORB-SLAM3 Mono | RGB (Sim3) | 1.00 | 18.530 | 0.494 | 9.84% | 93.6% | 8 / 0 |
| | ORB-SLAM3 RGB-D | RGB-D (SE3) | 0.05 | 21.289 | 1.752 | 11.30% | 99.1% | 2 / 0 |
| | ORB-SLAM3 RGB-D | RGB-D (SE3) | 1.00 | 14.796 | 1.413 | 7.85% | 100.0% | 1 / 0 |
| | Wheel + Gyro Odom (200 Hz) | Enc.+IMU | N/A | 0.028 | 0.003 | 0.01% | 100.0% | — |
| | KISS-ICP | 3D LiDAR | N/A | 1.013 | 0.205 | 0.54% | 100.0% | — |
| | **FAST-LIO2 (Live ROS 2)** | **LiDAR+IMU** | **N/A** | **0.066** | **0.038** | **0.04%** | **100.0%** | **—** |
| **Europe 4K Grass (234.8 m)** | ORB-SLAM3 Mono | RGB (Sim3) | 0.05 | 11.087 | 0.686 | 4.72% | 93.4% | 9 / 3 |
| | ORB-SLAM3 Mono | RGB (Sim3) | 1.00 | 10.807 | 0.463 | 4.60% | 93.8% | 8 / 1 |
| | ORB-SLAM3 RGB-D | RGB-D (SE3) | 0.05 | 13.702 | 0.528 | 5.83% | 95.9% | 7 / 0 |
| | ORB-SLAM3 RGB-D | RGB-D (SE3) | 1.00 | 18.386 | 2.293 | 7.83% | 95.5% | 7 / 0 |
| | Wheel + Gyro Odom (200 Hz) | Enc.+IMU | N/A | 0.057 | 0.011 | 0.02% | 100.0% | — |
| | KISS-ICP | 3D LiDAR | N/A | 42.095 | 0.969 | 17.92% | 100.0% | — |
| | **FAST-LIO2 (Live ROS 2)** | **LiDAR+IMU** | **N/A** | **0.220** | **0.062** | **0.09%** | **100.0%** | **—** |

![Multi-Scene SLAM Benchmark Trajectories](figures/fig03_slam_trajectories.png)
*Figure 3: Estimated (red) vs. ground-truth (black) trajectories across all 3 maps and 6 modality/dust conditions (adapted from MarsLab Fig. 8).*

![Reconstructed 3D Maps: Visual SLAM vs. LiDAR SLAM](figures/fig04_3d_maps_visual_vs_lidar.png)
*Figure 4: Reconstructed 3D point-cloud maps colored by elevation, comparing Visual SLAM (ORB-SLAM3 RGB-D backprojection, top) against live LiDAR SLAM (FAST-LIO2, bottom) across all three maps (adapted from MarsLab Fig. 9).*

### 2.3 Key Engineering Insights
1. **Tightly-Coupled LiDAR+IMU Breaks Corridor Degeneracy:** Pure LiDAR scan-to-map registration (KISS-ICP) drifts by **0.54–17.92%** along repeating solar panel corridors and sharp 180° headland U-turns. Fusing 200 Hz IMU pre-integration in FAST-LIO2 reduces ATE by **78× on Sand** (`4.94 m → 0.063 m`), **15× on Agrisolar v2** (`1.01 m → 0.066 m`), and **191× on Europe** (`42.10 m → 0.220 m`), reconstructing clean 3D geometry of all 5 elevated PV canopies, crop rows, perimeter fences, and farm landmarks (`1.04M` points on Agrisolar v2).
2. **4K PBR Ground Dramatically Improves Visual Feature Tracking—But Not Multi-Row Drift:** Upgrading Europe's blurry orthomosaic to 4K `grass_ground` PBR lifted ORB-SLAM3 monocular tracking from ~45–63% (RC1) to **93.4–93.8%** and RGB-D tracking to **95.5–95.9%**, while Agrisolar v2's 3D crops and PBR furrows achieved **93.6–100.0%** tracking. However, across 188–235 m multi-corridor serpentines, visual-only ORB-SLAM3 still accumulates **10.8–21.3 m** of turn and corridor-scale drift without LiDAR–inertial fusion.
3. **High-Rate IMU Gyro Integration:** Integrating all 20 IMU substeps (`200 Hz`, `0.005 s`) per 10 Hz scan in `odom.tum` eliminates the heading lag observed in single-substep odometry, yielding `0.028 m` (Agrisolar v2) and `0.057 m` (Europe) under unbiased synthetic encoder noise (note: real wheel slip on soil/grass is not modeled in kinematic replay).

---

## 3. Visual Place Recognition Benchmark (MarsLab Table VI & Fig. 11)

We evaluate **NetVLAD**, **MixVPR**, **BoQ**, and a **Thumbnail (32×24 L2)** baseline at 0.10 m frame spacing (1,014 queries on Sand, 1,884 on Agrisolar v2, 2,349 on Europe) under two appearance-shift protocols:
- **Protocol 1 (Day / Low-Sun):** `12:00` clean queries vs. `17:00` clean database (strong shadow geometry shift; `sunset_meadow_path_4k.exr` on Agrisolar v2).
- **Protocol 2 (Clean → Dusty):** `AOD = 0.05` clean queries vs. `AOD = 1.00` dusty + aerial haze database.

We report MarsLab's strict **2.0 m radius Recall@1, Recall@5, Recall@10** alongside SolarLab's corridor-level **Wrong-Row Rate (WRR %, lower is better)**, counting wrong-row errors strictly when a corridor query retrieves a different valid corridor (`pred_corr >= 0 and pred_corr != q_corr`) against the uniform 4-corridor chance baseline (`75%` across all three maps).

| Scene (Chance WRR) | Method | P1 R@1 (%) | P1 R@5 (%) | P1 R@10 (%) | P1 WRR (%) ↓ | P2 R@1 (%) | P2 R@5 (%) | P2 R@10 (%) | P2 WRR (%) ↓ |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Sand (75%)** | NetVLAD | 57.8 | 85.9 | 91.1 | 45.0 | 85.5 | 99.1 | 99.9 | 16.7 |
| | **MixVPR** | **85.0** | 97.3 | 98.9 | 16.3 | **97.4** | **99.9** | **100.0** | **4.3** |
| | BoQ | 83.9 | **99.3** | **100.0** | **16.0** | 87.1 | 95.6 | 96.5 | 18.0 |
| | Thumbnail | 41.0 | 50.3 | 66.3 | 34.0 | 55.3 | 71.3 | 81.1 | 37.2 |
| **Agrisolar v2 (75%)** | NetVLAD | 97.6 | 99.5 | 99.8 | 0.3 | 98.1 | 99.9 | 100.0 | 1.7 |
| | MixVPR | 97.3 | 99.3 | 99.7 | **0.0** | 99.3 | **100.0** | **100.0** | **0.0** |
| | **BoQ** | **99.1** | **100.0** | **100.0** | **0.0** | **99.6** | **100.0** | **100.0** | **0.0** |
| | Thumbnail | 76.5 | 77.3 | 77.4 | **0.0** | 66.5 | 71.4 | 74.2 | 1.0 |
| **Europe 4K Grass (75%)** | NetVLAD | 89.1 | 97.4 | 99.1 | 7.9 | 65.6 | 81.1 | 86.5 | 24.0 |
| | **MixVPR** | 96.7 | 98.8 | 99.3 | 1.4 | **96.9** | **99.5** | **99.9** | 1.6 |
| | **BoQ** | **99.5** | **100.0** | **100.0** | **0.0** | 95.0 | 99.3 | 99.7 | **1.0** |
| | Thumbnail | 47.4 | 55.5 | 61.9 | 46.5 | 45.1 | 51.5 | 57.6 | 56.8 |

![VPR Quantitative Metrics](figures/fig05_vpr_metrics.png)
*Figure 5: 2 m radius Recall@1 (top) and corridor Wrong-Row Rate WRR % vs. uniform chance (bottom) across both protocols.*

![VPR Qualitative Query vs Top-1 Retrieved Pairs](figures/fig06_vpr_qualitative.png)
*Figure 6: Qualitative VPR examples under Protocol 2 (Clean 12:00 query vs. Dusty AOD 1.00 Top-1 retrieval; green = within 2 m, red = failure; adapted from MarsLab Fig. 11).*

**Finding:** Solar-angle shadow shifts on identical desert rows (Sand P1) remain the hardest regime for global descriptors: NetVLAD misidentifies the row on **45.0%** of corridor queries vs. **16.7%** under heavy dust. By contrast, Agrisolar v2's heterogeneous 3D crop beds and farm landmarks break row aliasing completely (**0.0% WRR** and **97.3–99.6% R@1** for BoQ and MixVPR even across the daytime-to-sunset HDRI shift), while Europe's 4K grass texture and distinct row horizons let BoQ and MixVPR hold WRR to **0.0–1.6%**.

---

## 4. Detailed Dust & Optical-to-Electrical Weather Study

Using the shared deterministic plant model (`maps/model.mjs`, `v8/dust/engine.mjs`) on `data/maps/rc2/inputs.json`, we evaluate atmospheric attenuation, particle deposition kinetics, rainfall washing, 24-hour diurnal yields, Europe's 24 physical rows, and Agrisolar v2's 4 crop phenology stages.

| Scene | Modules | Rows | Installed (kWp) | Noon Clean DC (kW) | AOD = 1.0 (% DC) | Cloud 100% (% DC) | Daily Clean DC (kWh) | Specific Yield (kWh/kWp) | Settled Dust (g) | Mass Error (kg) | Wash Recovery |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|:---:|
| **Sand (Dubai)** | 60 | 5 | 33.0 | 26.84 | 48.2% | 21.6% | 189.0 | 5.73 | 40.76 | $1.46 \times 10^{-16}$ | 100.0% |
| **Agrisolar v2 (Lake Constance)** | 200 | 5 | 110.0 | 86.78 | 44.9% | 18.0% | 776.2 | 7.06 | 40.62 | $1.60 \times 10^{-16}$ | 100.0% |
| **Europe (Freiburg)** | 10,824 | 24 | 2,435.4 | 1,727.97 | 32.8% | 13.2% | 12,159.5 | 4.99 | 40.90 | $1.60 \times 10^{-16}$ | 100.0% |

### Highlights
- **Atmospheric Attenuation:** Higher airmass at Freiburg/Lake Constance amplifies Beer-Lambert AOD attenuation (`32.8%` residual noon DC at `AOD = 1.0` on Europe vs. `48.2%` on Dubai). Under 100% cloud cover (diffuse-only irradiance), output drops to `13.2–21.6%` of clear-sky DC.
- **Dust Settling & Rainfall Wash:** Across 4,096 representative parcels emitted over 6 s and settled through 30 s, mass conservation holds to machine precision ($\le 1.6 \times 10^{-16}\text{ kg}$). After 60 minutes of simulated rainfall, DC loss recovery reaches **62.1%** at 5 mm/h, **95.0%** at 15 mm/h, and **99.8%** at 30 mm/h, while full mechanical washing restores **100.000%** of clean DC output.
- **Europe 24-Row Profile:** Individual module aggregation over all 10,824 modules produces 24 physical rows ranging from **400.7 kWh/day** (rows 4–5, shorter western tables) to **545.7 kWh/day** (row 13), totaling **12,159.5 kWh/day** DC (`11,552.7 kWh/day` AC).
- **Agrisolar v2 4 Crop Stages & Crop-Plane Light:** Across `seedling`, `mid`, `mature`, and `harvested` stages on the rebuilt 5-row (200-module, 110 kWp) park (open-sky daily insolation = **7.88 kWh/m²/day**), mean daily ground light transmission is **52.2–52.7%** for under-canopy **beans**, **40.3–43.6%** for south-border **maize**, and **94.9%** for open **wheat / vegetable** beds, quantifying the elevated-PV PAR microclimate across crop zones.

![Optical-to-Electrical Weather, Dust Kinetics, 24-Row Europe, and Agrisolar v2 Crop Study](figures/fig07_weather_dust_diurnal.png)
*Figure 7: (a) AOD and cloud attenuation; (b) 4,096-parcel dust settling kinetics; (c) rainfall wash recovery (5–30 mm/h) vs. mechanical wash; (d) 24-hour diurnal specific DC yield; (e) Europe 24-row daily energy; (f) Agrisolar v2 crop-plane daily light across 4 phenology stages.*

---

## 5. Cell-Resolved CEC Bypass-Diode Mismatch & Clear-Sky Cleaning ROI Study

Using `v8/energy/electrical.py` (`LG400N2T-A5` CEC single-diode model with Bishop reverse breakdown, 3 Shockley bypass diodes/module, 12 modules/string = 4.8 kWp STC, `Fronius Primo 10.0-1` multi-MPPT inverter) and `pvlib` clear-sky irradiance at all three site latitudes/tilts, we compare **Clean**, **Uniform**, **One-Substring**, and **monotone Lower-Edge** deposits (filling the bottom cell row to $\tau_{\min} = 0.40$ first before spilling upward to row $r-2$ so higher optical soiling never increases DC power) at matched area-mean optical transmission (**90% SR** and **75% SR**) on both **`full72`** and **`half144`** (half-cut cell) topologies.

### 5.1 Optical vs. Electrical Mismatch Multiplier (Noon Clear-Sky)

| Site | Topology | Dust Pattern | Optical SR | Optical Loss | DC Loss (%) | Mismatch Mult. | Bypass Active | 7-Day AC Gain (kWh) | Payback (days) |
|---|---|---|---:|---:|---:|---:|:---:|---:|---:|
| **Sand (Dubai)** | `full72` | Uniform | 0.90 / 0.75 | 10% / 25% | 10.3% / 25.7% | 1.03× / 1.03× | 0 / 0 | 17.8 / 44.5 | 0.024 / 0.009 |
| | `full72` | One-Substring | 0.90 / 0.75 | 10% / 25% | 23.7% / 34.5% | 2.37× / 1.38× | 0 / **12** | 41.2 / 60.3 | 0.010 / 0.007 |
| | `full72` | **Lower-Edge** | **0.90 / 0.75** | **10% / 25%** | **52.6% / 56.2%** | **5.26× / 2.25×** | **0 / 0** | **91.4 / 97.5** | **0.005 / 0.004** |
| | `half144` | **Lower-Edge** | **0.90 / 0.75** | **10% / 25%** | **24.2% / 30.0%** | **2.42× / 1.20×** | **0 / 0** | **42.1 / 52.1** | **0.010 / 0.008** |
| **Agrisolar v2** | `full72` | Uniform | 0.90 / 0.75 | 10% / 25% | 10.2% / 25.5% | 1.02× / 1.02× | 0 / 0 | 24.1 / 60.1 | 0.018 / 0.007 |
| | `full72` | One-Substring | 0.90 / 0.75 | 10% / 25% | 23.9% / 34.5% | 2.38× / 1.38× | 0 / **12** | 56.5 / 81.8 | 0.007 / 0.005 |
| | `full72` | **Lower-Edge** | **0.90 / 0.75** | **10% / 25%** | **52.9% / 56.3%** | **5.29× / 2.25×** | **0 / 0** | **124.9 / 132.6** | **0.003 / 0.003** |
| | `half144` | **Lower-Edge** | **0.90 / 0.75** | **10% / 25%** | **24.4% / 29.9%** | **2.44× / 1.20×** | **0 / 0** | **57.6 / 70.5** | **0.007 / 0.006** |
| **Europe** | `full72` | Uniform | 0.90 / 0.75 | 10% / 25% | 10.2% / 25.5% | 1.02× / 1.02× | 0 / 0 | 23.9 / 59.7 | 0.018 / 0.007 |
| | `full72` | One-Substring | 0.90 / 0.75 | 10% / 25% | 23.8% / 34.5% | 2.38× / 1.38× | 0 / **12** | 55.9 / 81.1 | 0.008 / 0.005 |
| | `full72` | **Lower-Edge** | **0.90 / 0.75** | **10% / 25%** | **52.9% / 56.2%** | **5.29× / 2.25×** | **0 / 0** | **123.6 / 131.4** | **0.003 / 0.003** |
| | `half144` | **Lower-Edge** | **0.90 / 0.75** | **10% / 25%** | **24.4% / 30.0%** | **2.44× / 1.20×** | **0 / 0** | **57.1 / 69.9** | **0.007 / 0.006** |

### 5.2 Clear-Sky Solstice/Equinox Seasonal Cleaning ROI (Biweekly vs. 30-Day Uncleaned)
Using the placeholder rover energy budget (`85 W` rover × `180 s` travel+inspection + `50 Wh/string` wash at `90%` charger efficiency = **60.28 Wh = 0.0603 kWh/wash**, or **1.447 kWh/string/year** for 24 biweekly washes) evaluated on clear-sky solstice/equinox representative days (upper-bound clear-sky benchmark, not cloud-attenuated TMY weather):

| Site (Daily Soiling Rate) | Topology | Dust Pattern | Clear-Sky Annual Clean AC (kWh) | Recovered AC (kWh) | Wash Cost (kWh) | Net Gain (kWh) | Clear-Sky ROI Ratio |
|---|---|---|---:|---:|---:|---:|---:|
| **Sand (0.45%/day)** | `full72` | Uniform | 8,955.8 | 317.2 | 1.45 | 315.8 | 219× |
| | `full72` | **Lower-Edge** | 8,955.8 | **991.0** | 1.45 | **989.5** | **685×** |
| | `half144` | Lower-Edge | 8,954.7 | 236.3 | 1.45 | 234.9 | 163× |
| **Agrisolar v2 (0.22%/day)** | `full72` | Uniform | 8,694.6 | 150.1 | 1.45 | 148.7 | 104× |
| | `full72` | **Lower-Edge** | 8,694.6 | **1,529.4** | 1.45 | **1,528.0** | **1,057×** |
| | `half144` | Lower-Edge | 8,693.7 | 491.0 | 1.45 | 489.6 | 339× |
| **Europe (0.18%/day)** | `full72` | Uniform | 8,741.3 | 123.5 | 1.45 | 122.0 | 85× |
| | `full72` | **Lower-Edge** | 8,741.3 | **1,389.7** | 1.45 | **1,388.2** | **961×** |
| | `half144` | Lower-Edge | 8,740.3 | 612.3 | 1.45 | 610.9 | 423× |

![Cell-Resolved Bypass-Diode Mismatch and Seasonal Cleaning ROI](figures/fig08_bypass_mismatch_roi.png)
*Figure 8: (a) Noon string P–V curves (Dubai, SR = 0.75) highlighting bypass knee and half-cut recovery; (b) electrical-to-optical mismatch multiplier; (c) 7-day AC recovery per string wash; (d) annualized clear-sky solstice/equinox net AC recovery for biweekly cleaning.*

**Core Physics Takeaway:** Lower-edge dust banding—the most common real-world rain-runoff deposition mode—cannot be bypassed on standard `full72` portrait modules because it spans all three substrings in series, amplifying a 10% optical loss into a **52.6–52.9% electrical collapse (5.26–5.29×)**. Half-cut `half144` modules isolate the upper parallel half and halve the penalty (**24.2–24.4%** at SR 0.90; **29.9–30.0%** vs. **56.2–56.3%** at SR 0.75), directly connecting visual dust-pattern detection to energy-aware autonomous cleaning schedules.

---

## 6. Limitations & Reproducibility

### Known Limitations
- **Synthetic & Uncalibrated:** Radiometric appearance, aerial haze extinction ($\beta = 0.042\max(0, \mathrm{AOD}-0.05)$), CEC parameters, and rover energy costs (`60.28 Wh/wash`) are uncalibrated synthetic baselines pending physical rig/rover calibration (RQ3). Seasonal ROI uses clear-sky solstice/equinox representative days (upper bound vs. cloudy TMY weather).
- **Kinematic Trajectory Replay:** Headless SLAM benchmarks execute smooth terrain-aligned kinematic trajectories (`0.5 m/s`) rather than closed-loop PhysX wheel-slip control; separate PhysX collision and obstacle-stop patrols were independently verified on Europe (`4,460.9 m`, 0 clearance violations in RC1) and Agrisolar v2 (`188.37 m`, 4/4 obstacle stops and 0 rollovers in RC2).
- **No Global Loop Closure in FAST-LIO2:** Reported FAST-LIO2 results represent pure tightly-coupled LiDAR–inertial odometry without backend pose-graph loop closure; Europe's `0.220 m` ATE over `234.8 m` reflects pure open-loop drift.

### Exact Reproduction Commands (on ZBOX)
```bash
cd ~/Desktop/SolarLab-72h/SolarLab

# 1. Rebuild Agrisolar v2, Europe 4K Grass PBR, Unified USD Stage & Offline Studio
PYTHONPATH=. .local/v8/bin/python maps/agri_v2.py data/maps/agri_v2_site
PYTHONPATH=. .local/v8/bin/python -m maps.build configs/maps.yaml
bash maps/inputs.sh runs/maps/studio_rc2
node maps/web.mjs runs/maps/studio_rc2
cp runs/maps/studio_rc2/inputs.json data/maps/rc2/inputs.json
PLAYWRIGHT_BROWSERS_PATH="$PWD/.local/browsers" PYTHONPATH=. .local/viewqa/bin/python maps/check_web.py runs/maps/studio_rc2

# 2. Interactive Desktop Live Isaac Sim + ROS 2 Humble + FAST-LIO2 + RViz2
bash studio/isaac-map.sh agri              # or sand / europe
bash studio/isaac-slam.sh agri --rviz      # or sand / europe

# 3. Headless Live SLAM + Sweep Captures (example: agri & europe)
bash studio/isaac-slam.sh agri --sweeps-only --out runs/paper/sweeps/agri
bash studio/isaac-slam.sh agri --out runs/paper/slam/agri_clean --hour 12 --aod 0.05 --weather clean --check-switch
bash studio/isaac-slam.sh agri --rgb-only --out runs/paper/slam/agri_dust --hour 12 --aod 1.0 --weather dust
bash studio/isaac-slam.sh agri --rgb-only --out runs/paper/slam/agri_h17 --hour 17 --aod 0.05 --weather clean

# 4. SLAM & VPR Benchmarks
PYTHONPATH=. .local/v8/bin/python maps/paper_eval_slam.py runs/paper/slam runs/paper/results --maps sand agri europe
flock .local/gpu.lock env PYTHONPATH=. .local/v6/cuda/bin/python maps/paper_eval_vpr.py runs/paper/slam runs/paper/results --stride 2

# 5. Dust & Solar Energy Studies
node maps/paper_energy_weather.mjs data/maps/rc2/inputs.json runs/paper/energy
PYTHONPATH=. .cpu/bin/python maps/paper_energy_electrical.py runs/paper/energy

# 6. Regenerate All 300 DPI Figures, LaTeX Tables, and CSVs
PYTHONPATH=. .local/v8/bin/python maps/paper_figures.py runs/paper docs/paper/figures
PYTHONPATH=. .local/v8/bin/python maps/paper_tables.py runs/paper docs/paper
```

### Packaged Files
- **Paper Report:** `docs/paper/SOLARLAB_BENCHMARK_REPORT.md`
- **IEEE LaTeX Tables:** `docs/paper/tables.tex`
- **Figures (300 DPI PNG + Vector PDF):** `docs/paper/figures/fig01_scene_sweeps.{png,pdf}` through `fig08_bypass_mismatch_roi.{png,pdf}`
- **Beauty & Rover Renders:** `docs/paper/agri_v2_renders/` (`agri_v2_{ground,rover,rover_closeup,cam_view,overview,wide,sunset}.png`, `sand_rover_ratel.png`, `europe_rover_ratel.png`, `europe_grass_{ground,wide}.png`)
- **Asset Credits & Licenses:** `maps/CREDITS.md`
- **Structured Summary CSVs:** `docs/paper/csv/*.csv`
- **Raw Benchmark JSONs:** `docs/paper/{slam_benchmark,vpr_benchmark,weather_soiling,electrical_bypass_study}.json`
- **Integrity Manifests:** `SHA256SUMS` (in `~/Downloads/SolarLab-Maps-RC2/` and `~/Downloads/SolarLab-Paper-Benchmark/`)
