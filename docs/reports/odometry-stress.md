# Wheel + gyro odometry under slip and gyro bias (simulated, uncalibrated)

> Synthetic data only. The error-model values are placeholders, not measurements from the UGV Ratel X. Runs are the ZBOX `runs/final_v2` captures (dev seed 100). Sealed seeds 0–4 were not used.

## What was added

- **[`configs/robots/ugv_ratel_x.yaml`](../../configs/robots/ugv_ratel_x.yaml) `odometry`:** two profiles, selected with `profile:`.

  | profile | slip_scale | longitudinal / lateral slip | gyro bias | bias random walk | encoder noise |
  |---|---:|---|---:|---:|---:|
  | `nominal` (default) | 0 | 0 / 0 | 0 | 0 | 0.6 % |
  | `stressed` | 1 | 4 % / 8 % | 0.002 rad/s (0.11°/s) | 1e-4 rad/s/√s | 2 % |

  `slip_scale` multiplies the existing `dynamics.longitudinal_slip_coeff` (0.04) and `lateral_slip_coeff` (0.08); before this change nothing read them. `nominal` reproduces the old odometry exactly, so live PhysX drives, which already slip physically, are unchanged.
- **[`maps/config_schema.py`](../../maps/config_schema.py):** `Odometry` / `OdometryProfile` dataclasses with strict validation: profile name, non-negative noise, |bias| < 0.1 rad/s, and slip × coefficient < 1.
- **[`maps/physx_rover.py`](../../maps/physx_rover.py) `WheelGyroOdometry`:**
  - Longitudinal slip: the wheels over-read distance, `ds_wheel = ds_true / (1 − s)`.
  - Lateral slip: an outward sideslip of speed `lateral_slip · yaw_rate · track/2` that the encoders cannot see.
  - A z-gyro bias plus a random walk on every axis, added in `step_imu(..., rng)`.
  - Relative encoder noise.

  `odometry_params(robot_cfg, profile)` builds the parameters from the config. `simulate_odometry(gt, dt, params, rng)` feeds a ground-truth planar path through the class; ground truth only generates ideal wheel rates and gyro samples. `maps/live_slam.py` now builds its `RoverDynamicsParams` through `odometry_params` and passes `rng` to `step_imu`.
- **[`maps/eval_localizer.py`](../../maps/eval_localizer.py):**
  - `--odom-profile recorded nominal stressed` re-simulates odometry from `reference.tum` with each profile and replays it through `SolarParkLocalizer`.
  - Every `raw_odom` result now carries `drift`: the unaligned position error at 25/50/100/150/200 m travelled, plus the end error as a percentage of path length.
  - The synthetic suite gains `night_odom_nominal` and `night_odom_stressed`.
- **Tests:** five new cases in `tests/test_physx_rover.py` and `tests/test_config_and_ros_schema.py`, covering slip, bias, random walk, lateral offset sign, nominal vs stressed drift, config loading and validation errors. Result: 40 passed.

## Results: captured PhysX runs

`raw odom` is dead reckoning from the known start pose. The localizer column is `night_lidar_only`: `SolarParkLocalizer` with LiDAR scans plus the given odometry, without camera, VPR or ground truth in the loop. "recorded" is the `odom.tum` logged live during the PhysX drive.

| run | odometry | raw odom ATE (m) | drift @25 / 50 / 100 / 200 m (m) | end drift (% of path) | localizer night LiDAR-only ATE (m) | localizer wrong-row % |
|---|---|---:|---|---:|---:|---:|
| sand_physx_varspeed (227.4 m) | recorded | 12.643 | 0.111 / 0.407 / 9.565 / 18.358 | 11.10 | 0.150 | 0.15 |
| sand_physx_varspeed (227.4 m) | nominal | 0.036 | 0.009 / 0.004 / 0.019 / 0.026 | 0.01 | 0.120 | 0.17 |
| sand_physx_varspeed (227.4 m) | stressed | 14.503 | 1.586 / 4.986 / 5.354 / 16.378 | 12.23 | 0.087 | 0.12 |
| agri_night (186.8 m) | recorded | 1.970 | 0.598 / 0.605 / 1.584 / — | 3.18 | 0.531 | 0.00 |
| agri_night (186.8 m) | nominal | 0.043 | 0.034 / 0.004 / 0.02 / — | 0.03 | 0.540 | 0.00 |
| agri_night (186.8 m) | stressed | 10.405 | 1.46 / 4.747 / 6.927 / — | 10.19 | 0.534 | 0.00 |
| europe_night (204.0 m) | recorded | 15.592 | 7.325 / 8.689 / 12.093 / 28.009 | 13.02 | 0.818 | 0.28 |
| europe_night (204.0 m) | nominal | 0.305 | 0.146 / 0.084 / 0.159 / 0.65 | 0.33 | 0.239 | 0.37 |
| europe_night (204.0 m) | stressed | 8.171 | 2.011 / 1.105 / 4.985 / 20.113 | 9.14 | 0.234 | 0.37 |

## Results: synthetic park (Mac, `--synthetic`, 156.7 m serpentine)

| odometry | raw odom ATE | drift @25 / 50 / 100 / 150 m | end drift | localizer ATE |
|---|---:|---|---:|---:|
| nominal profile | 0.042 m | 0.010 / 0.014 / 0.073 / 0.044 m | 0.03 % | 0.031 m |
| stressed profile | 2.48 m | 1.46 / 4.31 / 1.90 / 4.36 m | 3.50 % | 0.030 m |

## Findings

1. **Stressed odometry drifts by metres.** In the PhysX runs the error reaches 1.5–2.0 m after 25 m, 5.0–6.9 m after 100 m, and 16–20 m after 200 m: 9–12 % of path length, against 0.01–0.33 % for the nominal profile. Heading error from the gyro bias dominates; the error swings up and down along the serpentine instead of growing steadily, because a heading error partly cancels when the rover reverses direction in the next corridor.
2. **The odometry recorded in PhysX is already about as bad as "stressed":** 3.2–13.0 % end drift (12.6 m ATE on Sand, 15.6 m on Europe), because the PhysX wheels slip in headland turns. The benchmark report's wheel + gyro figures (0.03–0.11 m, 0.01–0.11 % drift) come from kinematic replay with ideal encoders. They match the `nominal` profile here and are **not representative of a real rover**. They should not be compared with FAST-LIO2 as if they were.
3. **The LiDAR localizer absorbs the drift:** 0.09–0.54 m ATE on the PhysX runs with either simulated profile (0.15–0.82 m with the recorded odometry), and 0.03 m on the synthetic park. Wrong-row frames stay at 0–0.4 %. Europe is worse with the recorded odometry (0.82 m) than with either simulated profile (0.23–0.24 m). This suggests the PhysX odometry has error structure, such as stalls in turns, that the simple profile does not reproduce.

## Limits

- The profile values are placeholders. They are not calibrated on the UGV Ratel X (RQ3).
- `OdomDelta` carries only (ds, dyaw), so in the synthetic replay lateral slip reaches raw odometry but not the localizer. This is noted as a `shortcut:` in the code.
- Each run uses a single seed (`--seed 0`). Drift checkpoints are single draws, not means.
- The live `isaac-slam.sh --kinematic` path with `profile: stressed` was not rerun in Isaac Sim. Only the offline replay was.

## Reproduce

```bash
PYTHONPATH=. python3 maps/eval_localizer.py --synthetic --out runs/localizer/synthetic.json          # Mac or ZBOX
# ZBOX (needs site data + pxr):
PYTHONPATH=. .local/v8/bin/python maps/eval_localizer.py runs/final_v2/agri_night --map agri \
    --odom-profile recorded nominal stressed --out runs/odom_stress/agri_night.json
```
