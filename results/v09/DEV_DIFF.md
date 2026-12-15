# SolarLab v0.9 Dev Seed 100 Diff (EXPLORATORY)

Label: EXPLORATORY (dev seed 100 only; sealed test seeds 0 to 4 untouched).
Compares pre-v0.9 (v0.8.5 / RC2) headline numbers against v0.9 Phase A fixed pipeline on dev seed 100.

| Item | Metric | Old Value (v0.8.5 / RC2) | New Value (v0.9 dev 100) | Cause |
|---|---|---:|---:|---|
| B1 | Agrisolar noon solar elevation | 60.32 deg | 41.82 deg | Agrisolar used summer solstice 2027-06-21 instead of equinox 2027-03-20; coordinates updated to Lake Constance 47.60 N, 9.40 E |
| B1 | Agrisolar daily clean DC (equinox) | 776.2 kWh (RC2) / 349.3 kWh (v0.8.5) | 535.7 kWh | Recomputed on shared date 2027-03-20 at 47.60 N, 9.40 E |
| B1 | Agrisolar specific yield | 7.06 kWh/kWp | 4.87 kWh/kWp | Aligned with Freiburg (5.01 kWh/kWp) on shared equinox date |
| B2 | Annual clean AC, Europe (4.8 kWp string) | 8,741.3 kWh (clear-sky) | 5,432.0 kWh (PVGIS TMY) | Replaced 4-day clear-sky quadrature with 8,760-hour PVGIS TMY weather |
| B2 | Annual recovered AC, full72 edge (Europe / Agri / Sand) | 1,389.7 / 1,529.4 / 991.0 kWh (non-monotone) | 1,287.6 / 1,668.9 / 3,833.7 kWh (monotone) | Direct daily I-V solve (step 0.005) over TMY clean vs 30-day uncleaned; removed row-jump bug and fixed-interval saturation reversal |
| B2 | Annual recovered AC, half144 edge (Europe / Agri / Sand) | 612.3 / 491.0 / 236.3 kWh (non-monotone) | 1,113.2 / 1,250.5 / 2,361.4 kWh (monotone) | Same direct daily I-V TMY solve; strictly monotone in soiling rate |
| B3 | Agrisolar daily DC map vs crop-stage mature | 776.2 vs 817.2 kWh (RC2); 349.3 vs 371.6 kWh (v0.8.5) | 535.70 vs 535.70 kWh (rel diff 0.0) | Unified into single computeDailyEnergy code path in maps/paper_energy_weather.mjs |
| B4 | FAST-LIO2 processed vs tracked (Sand / Agri / Europe) | Tracked 100.0 % (hardcoded); processed omitted | Tracked 99.85 / 99.92 / 99.94 %; Processed 99.80 / 99.92 / 99.91 % | Separated columns; paced IMU bursts (2 ms per 5 msgs) and scan sync; distinguished published scans from empty RTX ticks |
| B4 | FAST-LIO2 clean ATE (Agri / Europe) | 0.066 m / 0.220 m | 0.040 m / 0.116 m | Paced 200 Hz IMU delivery eliminated /imu/data depth-10 queue drops on turns |
| B5 | Europe corridor count | 3 in tables.tex vs 4 in scene table | 4 (3 panel corridors + 1 gate lane; emp. chance 68.1 %) | Single canonical source in maps/routes.py (Route.corridor_summary) |
| B6 | Wash payback text | Hand-written "< 15 minutes" | Generated from data (e.g., 2.2 to 21.1 sun-minutes across sites/patterns at SR 0.90) | Computed directly from daily AC gain and equinox daylight hours |
| B7 | KISS-ICP clean ATE (Sand / Agri / Europe) | 4.939 / 1.013 / 42.095 m | 4.127 / 0.301 / 22.414 m | 10 Hz (stride 1), voxel_size 0.5, default adaptive threshold, exact reconstructed scan timestamps |
| B8 | ORB-SLAM3 depth encoding cap | uint16 wrap-around for 13.11 to 25.0 m | Capped < 13.0 m (zero wrap-around) | Fixed uint16 overflow in maps/live_slam.py; verified 0.005 to 0.007 m local ATE and false loop closures as real effect |
| B9 | Wheel+gyro odometry ATE on Europe | 18.371 m (7.82 %, 10 Hz single-substep bug) | 0.063 m (0.027 %, 200 Hz SO(3)) | Integrated all 200 Hz gyro substeps in SO(3); idealized zero-slip synthetic baseline caveat recorded |
| 5.3 | VPR Protocol 3 (Reverse + 0.5 m offset) WRR (Europe / Sand / Agri) | Not measured | Europe: NetVLAD 28.3 %, MixVPR 21.6 %, BoQ 17.4 %; Sand/Agri: 91.7 to 98.5 % | New Protocol 3 exposes 180-degree opposite-corridor aliasing on symmetric serpentines vs landmark-rich Europe loop |
