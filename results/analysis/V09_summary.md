# SolarLab v0.9 Analysis Summary (MAIN)

Commit: 59e2817
Primary scene: europe. Secondary scenes: sand, agri.
Seeds included: [0, 1, 2, 3, 4].
Bootstrap settings: B = 2000, numpy default_rng(0), percentile 95 % CI.

## Pre-registered hypothesis verdicts

- H1 (MAIN): PARTIAL. FAST-LIO2 median ATE vs KISS-ICP, ORB-SLAM3 RGB-D, and wheel+gyro (AOD 0.05).
  - europe: vs kiss_icp: diff -25.1725 m (95 % CI -28.9810 to -19.2975 m, disjoint=True, met=True); vs orb_rgbd: diff -14.6870 m (95 % CI -15.4154 to -12.7585 m, disjoint=True, met=True); vs wheel_gyro: diff +0.0777 m (95 % CI +0.0476 to +0.1136 m, disjoint=False, met=False)
  - sand: vs kiss_icp: diff -5.4613 m (95 % CI -10.3035 to -4.0285 m, disjoint=True, met=True); vs orb_rgbd: diff -6.7642 m (95 % CI -6.9281 to -5.5440 m, disjoint=True, met=True); vs wheel_gyro: diff +0.0393 m (95 % CI +0.0363 to +0.0403 m, disjoint=False, met=False)
  - agri: vs kiss_icp: diff -0.2997 m (95 % CI -0.3231 to -0.2487 m, disjoint=True, met=True); vs orb_rgbd: diff -17.5174 m (95 % CI -18.5903 to -14.3976 m, disjoint=True, met=True); vs wheel_gyro: diff +0.0131 m (95 % CI +0.0116 to +0.0155 m, disjoint=False, met=False)
- H2 (MAIN): NOT SUPPORTED (0 of 3 scenes). Dust AOD 1.00 raises ORB-SLAM3 RGB-D ATE vs AOD 0.05.
  - europe: AOD 0.05 med 14.8237 m (12.8952 to 15.5521) vs AOD 1.00 med 16.5165 m (14.3472 to 16.8656), diff +1.6928 m (95 % CI -0.5894 to +3.6213 m, met=False)
  - sand: AOD 0.05 med 6.8285 m (5.6083 to 6.9924) vs AOD 1.00 med 7.0581 m (6.7499 to 7.1615), diff +0.2296 m (95 % CI -0.1619 to +1.4498 m, met=False)
  - agri: AOD 0.05 med 17.5594 m (14.4396 to 18.6323) vs AOD 1.00 med 16.2144 m (12.1368 to 19.2603), diff -1.3450 m (95 % CI -6.0035 to +1.8719 m, met=False)
- H3 (MAIN): NOT SUPPORTED (0 of 3 scenes). Dust AOD 1.00 increases FAST-LIO2 ATE less than ORB-SLAM3 RGB-D.
  - europe: FAST-LIO2 delta +4.5985 m vs ORB-SLAM3 RGB-D delta +1.6928 m, diff +2.9057 m (95 % CI +0.6797 to +6.7593 m, met=False)
  - sand: FAST-LIO2 delta +0.0019 m vs ORB-SLAM3 RGB-D delta +0.2296 m, diff -0.2277 m (95 % CI -1.4482 to +0.1641 m, met=False)
  - agri: FAST-LIO2 delta -0.0007 m vs ORB-SLAM3 RGB-D delta -1.3450 m, diff +1.3443 m (95 % CI -1.8739 to +6.0015 m, met=False)
- H4 (MAIN): NOT SUPPORTED (0 of 3 scenes). MixVPR WRR lower than NetVLAD WRR on Protocol 3.
  - europe: MixVPR 21.37 % vs NetVLAD 29.79 % (empirical chance 68.01 %), diff -8.06 pp (95 % CI -21.79 to +3.20 pp, met=False)
  - sand: MixVPR 97.50 % vs NetVLAD 96.83 % (empirical chance 75.00 %), diff +0.67 pp (95 % CI -1.03 to +2.72 pp, met=False)
  - agri: MixVPR 98.06 % vs NetVLAD 93.86 % (empirical chance 75.00 %), diff +4.09 pp (95 % CI +0.50 to +8.19 pp, met=False)
- H5 (MAIN): SUPPORTED (synthetic CEC model; PV rig check: CALIBRATION BLOCKED: no real data).
  - europe: full72 uniform 10.20 %, full72 edge 54.10 % (5.30x uniform), half144 edge 28.69 % (47.0 % relative reduction, met=True)
  - sand: full72 uniform 10.21 %, full72 edge 53.50 % (5.24x uniform), half144 edge 28.54 % (46.6 % relative reduction, met=True)
  - agri: full72 uniform 10.21 %, full72 edge 54.19 % (5.31x uniform), half144 edge 28.72 % (47.0 % relative reduction, met=True)

## Caveats and Scope Notes

- Wheel+gyro odometry uses kinematic replay with unbiased white noise and zero wheel slip; its low synthetic ATE reflects an idealized sensor assumption.
- Energy ROI is an energy-only bound and excludes water, labour and capital costs.
- Calibration against real rover and PV rig measurements is logged as CALIBRATION BLOCKED: no real data.
- LiDAR dust extinction coefficient k_l = 0.042 is labelled ASSUMED.
