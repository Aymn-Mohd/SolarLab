# ORB-SLAM3 diagnosis: where the 7–28 m ATE comes from (simulated, uncalibrated)

> All SolarLab numbers here come from synthetic Isaac Sim 5.1 captures on dev seed 100, or on the dev layouts `L100` of `runs/solarlab_next`. They are uncalibrated. Sealed seeds 0–4 were not used. The public TUM sequence is a real recording, used only to check the pipeline.

## Question

The benchmark report gives ORB-SLAM3 an ATE of 6.7–21.3 m on the three farms. The newer matched-mount `L100` captures give 13–29 m. Is that error caused by the farm scenes, or by a broken configuration?

## What changed in the evaluation

[`maps/paper_eval_slam.py`](../../maps/paper_eval_slam.py) gains `--orb-only RUN_DIR...`. For each run it now produces:

1. **Per-map scoring.** ORB-SLAM3 starts a new Atlas map after it loses tracking. Each map has its own frame, and for mono its own scale. The old scoring fitted one Umeyama alignment over the poses of every map at once. That number measures how fragmented the map is, not how accurately the tracker follows the path. A new tracker build ([`v87/build_orb_v9.sh`](../../v87/build_orb_v9.sh)) writes the active Atlas map id as a 10th column. The ORB-SLAM3 library is the same; only [`v6/orb.cc`](../../v6/orb.cc) changes, behind `-DSOLAR_MAP_ID`. Each map is then aligned on its own (SE(3) for RGB-D, Sim(3) for mono). The table reports the frame-weighted RMS over maps.
2. **Per-corridor scoring.** Each corridor visit inside one map is aligned on its own. Corridor labels come from the capture's `frames.json`. This measures local accuracy, without the 180° headland turns.
3. **Loop closing off.** The same run is repeated with `loopClosing: 0` in `camera.yaml`, giving output directories `orb_*_nolc`.
4. **Depth factor from the capture.** It is read from `done.json`: 1000 for the matched-mount `L100` captures, and 5000 by default for the legacy runs.

The old global number is still reported in the "global ATE, LC on" column. Re-running gives about the same values as the report (Sand RGB-D 6.85 m now vs 6.73 m before), because ORB-SLAM3 is not bit-deterministic.

## Pipeline check on a public sequence

[`maps/orb_public_check.py`](../../maps/orb_public_check.py) runs **TUM RGB-D fr1/xyz** (448 MB, downloaded to the ZBOX at `~/datasets/public_slam_check/tum_fr1_xyz/`, outside the repo). It uses the same tracker binary, ORB extractor settings, camera.yaml template and scoring code. Only the fr1 intrinsics and distortion, 30 fps, and the TUM depth factor 5000 are the dataset's own.

| sequence | mode | tracked | ATE RMSE (LC on / off) |
|---|---|---:|---:|
| TUM fr1/xyz | RGB-D | 100.0% | 0.010 m / 0.011 m |
| TUM fr1/xyz | mono (Sim(3)) | 99.4% | 0.011 m / 0.011 m |

This is about 1 cm, the level published for ORB-SLAM on fr1/xyz. I recall ~0.9 cm for monocular ORB-SLAM keyframes in Mur-Artal et al., 2015, but that citation is from memory and needs checking before it goes in the thesis. Our number uses every online frame pose, not keyframes only. **The tracker build and configuration are not broken.**

## Results on the farms

| run | route (m) | mode | tracked % (LC on / off) | Atlas maps (on / off) | global ATE, LC on (old scoring) | global ATE, LC off | per-map ATE, LC on | per-map ATE, LC off | corridor-segment ATE median / max, LC off |
|---|---:|---|---:|---:|---:|---:|---:|---:|---|
| L100_agri_clean | 188.4 | rgbd | 100.0 / 100.0 | 1 / 1 | 14.865 | 0.086 | 14.865 | 0.086 | 0.030 / 0.040 |
| L100_agri_clean | 188.4 | mono | 53.3 / 94.4 | 6 / 7 | 14.524 | 17.683 | 0.434 | 0.361 | 0.184 / 0.456 |
| L100_europe_clean | 257.2 | rgbd | 100.0 / 100.0 | 1 / 1 | 0.125 | 0.320 | 0.125 | 0.320 | 0.060 / 0.108 |
| L100_europe_clean | 257.2 | mono | 96.0 / 96.6 | 6 / 6 | 19.027 | 18.934 | 9.979 | 13.184 | 13.456 / 14.722 |
| L100_sand_clean | 228.9 | rgbd | 99.3 / 100.0 | 2 / 1 | 27.661 | 0.247 | 22.979 | 0.247 | 0.033 / 0.053 |
| L100_sand_clean | 228.9 | mono | 94.0 / 92.5 | 7 / 7 | 20.671 | 20.729 | 0.339 | 0.257 | 0.252 / 0.291 |
| legacy_agri_clean | 188.4 | rgbd | 99.2 / 100.0 | 2 / 1 | 18.753 | 0.261 | 14.391 | 0.261 | 0.017 / 0.021 |
| legacy_agri_clean | 188.4 | mono | 95.4 / 94.3 | 6 / 7 | 18.479 | 17.829 | 7.595 | 0.585 | 0.216 / 0.431 |
| legacy_agri_dust | 188.4 | rgbd | 100.0 / 100.0 | 1 / 1 | 12.841 | 0.240 | 12.841 | 0.240 | 0.015 / 0.018 |
| legacy_agri_dust | 188.4 | mono | 93.5 / 93.6 | 8 / 8 | 18.527 | 18.474 | 0.269 | 0.314 | 0.234 / 0.377 |
| legacy_europe_clean | 234.8 | rgbd | 95.9 / 95.2 | 7 / 8 | 13.678 | 13.993 | 0.043 | 0.029 | 0.020 / 0.023 |
| legacy_europe_clean | 234.8 | mono | 93.4 / 94.1 | 8 / 8 | 11.254 | 11.134 | 7.629 | 6.832 | 6.148 / 7.185 |
| legacy_europe_dust | 234.8 | rgbd | 95.9 / 95.2 | 7 / 8 | 16.327 | 13.989 | 9.568 | 0.035 | 0.015 / 0.023 |
| legacy_europe_dust | 234.8 | mono | 94.2 / 94.5 | 8 / 8 | 11.336 | 11.398 | 0.591 | 2.334 | 0.444 / 5.096 |
| legacy_sand_clean | 101.4 | rgbd | 100.0 / 100.0 | 1 / 1 | 6.852 | 0.117 | 6.852 | 0.117 | 0.034 / 0.050 |
| legacy_sand_clean | 101.4 | mono | 81.4 / 76.1 | 3 / 6 | 8.368 | 7.135 | 3.336 | 0.389 | 0.310 / 0.615 |
| legacy_sand_dust | 101.4 | rgbd | 100.0 / 100.0 | 1 / 1 | 6.878 | 0.115 | 6.878 | 0.115 | 0.030 / 0.036 |
| legacy_sand_dust | 101.4 | mono | 85.9 / 77.5 | 3 / 5 | 7.189 | 8.549 | 4.239 | 0.247 | 0.147 / 0.247 |
| tum_fr1_xyz | 8.0 | rgbd | 100.0 / 100.0 | 1 / 1 | 0.010 | 0.011 | 0.010 | 0.011 | — / — |
| tum_fr1_xyz | 8.0 | mono | 99.4 / 99.4 | 1 / 1 | 0.011 | 0.011 | 0.011 | 0.011 | — / — |

Legacy = `runs/paper/slam` (the benchmark report's runs, uint16 depth at factor 5000, which wraps at 13.1 m). L100 = `runs/solarlab_next/robotics/captures/slam/*_L100_h12_aod0p05` (matched mount `T_BASE_CAM=[0.35,0,0.62]`, mm depth valid to 65 m).

## Findings

1. **RGB-D: false loop closures cause most of the error.** In the Sand and Agri RGB-D runs, which stay in one or two Atlas maps, turning loop closing off drops ATE from 6.9–27.7 m to 0.09–0.26 m: Sand legacy 6.85→0.12 m, Agri legacy dust 12.84→0.24 m, Sand L100 27.66→0.25 m, Agri L100 14.86→0.09 m. With loop closing on, the per-corridor breakdown shows a single corridor with a ~3 m error while the others stay at 0.02–0.05 m. For example, Sand legacy corridors 0/1/2/3 score 0.04/0.04/3.22/0.04 m. A wrong loop closure has moved the trajectory inside that corridor. Solar rows look alike, so place recognition (DBoW2) accepts matches to the wrong row. This is the same row aliasing the VPR benchmark measures.
2. **RGB-D on legacy Europe: the map splits into pieces.** It breaks into 7–8 Atlas maps, with ~96% of frames tracked. Each piece is accurate (0.03–0.04 m per map, 0.02 m per corridor), but the global ATE stays at 13.7–14.0 m with loop closing on or off, because the pieces are never joined. Europe L100 stays in one map and scores 0.13 m with loop closing on, and 0.32 m with it off. On that route loop closing helps, which is the expected behaviour without false loops.
3. **Mono: the map always splits, and scale is lost between pieces.** Every mono run has 3–8 maps, so the global Sim(3) ATE stays at 7–21 m. On Sand and Agri the per-map ATE is 0.25–0.6 m and the per-corridor median is 0.15–0.31 m. **Europe mono really fails:** it scores 6–13 m even per corridor, in both the legacy and L100 captures. The per-map number is a local measure. It does not say that a mono system would be usable on the full route.
4. **The depth wrap is a real configuration bug, but not the main cause.** Legacy captures wrap depth beyond 13.1 m (6.8–13.4% of pixels). Even so, the RGB-D per-corridor error on legacy captures (0.015–0.034 m) is no worse than on the fixed L100 captures (0.03–0.06 m), because ORB-SLAM3 RGB-D uses only close points (ThDepth = 40 × baseline ≈ 3.1 m) as metric.

**Answer:** the configuration is sound, as fr1/xyz shows. The 7–28 m comes from the farm scenes, through two mechanisms: false loop closures between rows that look alike, and tracking loss that splits the Atlas into pieces. The old single global alignment then reported these as metres of drift. Switching loop closing off is a diagnostic, not a fix. A deployed visual SLAM would need loop checks that know which row it is in, for example from LiDAR or odometry, or it should use a LiDAR–inertial method. FAST-LIO2 stays at 0.05–0.22 m on the same routes.

**Addendum (Sand v2 re-render, `runs/paper_v2`).** RGB-D with loop closing on vs off: 22.67 → 0.26 m (clean) and 25.48 → 0.20 m (dust), with a corridor median of 0.04 / 0.03 m. Mono per-map ATE: 0.74 m (clean) and 1.58 m (dust). The entries are `v2_sand_*` in `docs/paper/orb_study.json`. The same pattern holds as above.

## Not verified

- Only one public sequence was run. EuRoC MH_01 and TUM fr2/desk were not tried.
- ORB-SLAM3 is not deterministic run to run; each configuration was run once.
- The final keyframe trajectory after global bundle adjustment was not scored. The tracker records online per-frame poses only.
- The TUM citation above is from memory.

## Reproduce (ZBOX)

```bash
cd ~/Desktop/SolarLab-72h/SolarLab
bash v87/build_orb_v9.sh                                  # .local/v9/track (adds the Atlas map id column)
# one study dir per run with symlinks to the capture (nav/rgb, nav/depth, rgb.txt, depth.txt, groundtruth.txt, done.json, frames.json)
PYTHONPATH=. .local/v8/bin/python maps/paper_eval_slam.py x runs/orb_study/results/legacy_sand_clean --orb-only runs/orb_study/runs/legacy_sand_clean
PYTHONPATH=. .local/v8/bin/python maps/orb_public_check.py ~/datasets/public_slam_check/tum_fr1_xyz/rgbd_dataset_freiburg1_xyz runs/orb_study/tum_fr1_xyz
PYTHONPATH=. .local/v8/bin/python maps/orb_study_table.py runs/orb_study    # -> runs/orb_study/orb_study_all.json (copied to docs/paper/orb_study.json)
```
