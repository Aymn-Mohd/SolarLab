# SolarLab v0.9 Generated Macros (RESULTS_MACROS.md)

Source commit: 59e2817
Rounding: Decimal round-half-up. No hand-typed numbers.

| Macro | Value | Source File | Definition |
|---|---|---|---|
| `\vZeroNineCommit` | `59e2817` | `git HEAD` | Short git commit hash of v0.9 bundle generation |
| `\sceneEuropeCorridors` | `4` | `maps/routes.py` | Traversed corridor count on europe |
| `\sceneEuropeRouteLenM` | `234.9` | `maps/routes.py` | Ground-truth trajectory length (m) on europe |
| `\sceneEuropeChanceWrrPct` | `68.1` | `maps/routes.py` | Empirical corridor chance WRR (%) on europe |
| `\sceneEuropeDailyDcKwh` | `12190.7` | `results/v09/energy/weather_soiling.json` | Equinox (2027-03-20) daily clean DC (kWh) on europe |
| `\sceneEuropeSpecYield` | `5.01` | `results/v09/energy/weather_soiling.json` | Equinox specific yield (kWh/kWp) on europe |
| `\sceneSandCorridors` | `4` | `maps/routes.py` | Traversed corridor count on sand |
| `\sceneSandRouteLenM` | `101.4` | `maps/routes.py` | Ground-truth trajectory length (m) on sand |
| `\sceneSandChanceWrrPct` | `75.0` | `maps/routes.py` | Empirical corridor chance WRR (%) on sand |
| `\sceneSandDailyDcKwh` | `189.0` | `results/v09/energy/weather_soiling.json` | Equinox (2027-03-20) daily clean DC (kWh) on sand |
| `\sceneSandSpecYield` | `5.73` | `results/v09/energy/weather_soiling.json` | Equinox specific yield (kWh/kWp) on sand |
| `\sceneAgriCorridors` | `4` | `maps/routes.py` | Traversed corridor count on agri |
| `\sceneAgriRouteLenM` | `188.4` | `maps/routes.py` | Ground-truth trajectory length (m) on agri |
| `\sceneAgriChanceWrrPct` | `75.0` | `maps/routes.py` | Empirical corridor chance WRR (%) on agri |
| `\sceneAgriDailyDcKwh` | `535.7` | `results/v09/energy/weather_soiling.json` | Equinox (2027-03-20) daily clean DC (kWh) on agri |
| `\sceneAgriSpecYield` | `4.87` | `results/v09/energy/weather_soiling.json` | Equinox specific yield (kWh/kWp) on agri |
| `\slamEuropeFastlioCleanAteMed` | `0.137` | `results/v09/slam_runs.csv` | Median ATE (m) for europe fast_lio2 AOD 0.05 |
| `\slamEuropeFastlioCleanAteLo` | `0.107` | `results/v09/slam_runs.csv` | 95% CI low ATE (m) for europe fast_lio2 AOD 0.05 |
| `\slamEuropeFastlioCleanAteHi` | `0.173` | `results/v09/slam_runs.csv` | 95% CI high ATE (m) for europe fast_lio2 AOD 0.05 |
| `\slamEuropeFastlioModDustAteMed` | `0.296` | `results/v09/slam_runs.csv` | Median ATE (m) for europe fast_lio2 AOD 0.45 |
| `\slamEuropeFastlioModDustAteLo` | `0.089` | `results/v09/slam_runs.csv` | 95% CI low ATE (m) for europe fast_lio2 AOD 0.45 |
| `\slamEuropeFastlioModDustAteHi` | `0.888` | `results/v09/slam_runs.csv` | 95% CI high ATE (m) for europe fast_lio2 AOD 0.45 |
| `\slamEuropeFastlioHighDustAteMed` | `4.735` | `results/v09/slam_runs.csv` | Median ATE (m) for europe fast_lio2 AOD 1.00 |
| `\slamEuropeFastlioHighDustAteLo` | `3.799` | `results/v09/slam_runs.csv` | 95% CI low ATE (m) for europe fast_lio2 AOD 1.00 |
| `\slamEuropeFastlioHighDustAteHi` | `8.476` | `results/v09/slam_runs.csv` | 95% CI high ATE (m) for europe fast_lio2 AOD 1.00 |
| `\slamEuropeKissicpCleanAteMed` | `25.309` | `results/v09/slam_runs.csv` | Median ATE (m) for europe kiss_icp AOD 0.05 |
| `\slamEuropeKissicpCleanAteLo` | `19.434` | `results/v09/slam_runs.csv` | 95% CI low ATE (m) for europe kiss_icp AOD 0.05 |
| `\slamEuropeKissicpCleanAteHi` | `29.118` | `results/v09/slam_runs.csv` | 95% CI high ATE (m) for europe kiss_icp AOD 0.05 |
| `\slamEuropeKissicpModDustAteMed` | `19.841` | `results/v09/slam_runs.csv` | Median ATE (m) for europe kiss_icp AOD 0.45 |
| `\slamEuropeKissicpModDustAteLo` | `18.342` | `results/v09/slam_runs.csv` | 95% CI low ATE (m) for europe kiss_icp AOD 0.45 |
| `\slamEuropeKissicpModDustAteHi` | `24.292` | `results/v09/slam_runs.csv` | 95% CI high ATE (m) for europe kiss_icp AOD 0.45 |
| `\slamEuropeKissicpHighDustAteMed` | `19.614` | `results/v09/slam_runs.csv` | Median ATE (m) for europe kiss_icp AOD 1.00 |
| `\slamEuropeKissicpHighDustAteLo` | `18.570` | `results/v09/slam_runs.csv` | 95% CI low ATE (m) for europe kiss_icp AOD 1.00 |
| `\slamEuropeKissicpHighDustAteHi` | `22.831` | `results/v09/slam_runs.csv` | 95% CI high ATE (m) for europe kiss_icp AOD 1.00 |
| `\slamEuropeOrbRgbdCleanAteMed` | `14.824` | `results/v09/slam_runs.csv` | Median ATE (m) for europe orb_rgbd AOD 0.05 |
| `\slamEuropeOrbRgbdCleanAteLo` | `12.895` | `results/v09/slam_runs.csv` | 95% CI low ATE (m) for europe orb_rgbd AOD 0.05 |
| `\slamEuropeOrbRgbdCleanAteHi` | `15.552` | `results/v09/slam_runs.csv` | 95% CI high ATE (m) for europe orb_rgbd AOD 0.05 |
| `\slamEuropeOrbRgbdHighDustAteMed` | `16.517` | `results/v09/slam_runs.csv` | Median ATE (m) for europe orb_rgbd AOD 1.00 |
| `\slamEuropeOrbRgbdHighDustAteLo` | `14.347` | `results/v09/slam_runs.csv` | 95% CI low ATE (m) for europe orb_rgbd AOD 1.00 |
| `\slamEuropeOrbRgbdHighDustAteHi` | `16.866` | `results/v09/slam_runs.csv` | 95% CI high ATE (m) for europe orb_rgbd AOD 1.00 |
| `\slamEuropeOrbMonoCleanAteMed` | `11.237` | `results/v09/slam_runs.csv` | Median ATE (m) for europe orb_mono AOD 0.05 |
| `\slamEuropeOrbMonoCleanAteLo` | `11.130` | `results/v09/slam_runs.csv` | 95% CI low ATE (m) for europe orb_mono AOD 0.05 |
| `\slamEuropeOrbMonoCleanAteHi` | `11.320` | `results/v09/slam_runs.csv` | 95% CI high ATE (m) for europe orb_mono AOD 0.05 |
| `\slamEuropeOrbMonoHighDustAteMed` | `11.366` | `results/v09/slam_runs.csv` | Median ATE (m) for europe orb_mono AOD 1.00 |
| `\slamEuropeOrbMonoHighDustAteLo` | `10.578` | `results/v09/slam_runs.csv` | 95% CI low ATE (m) for europe orb_mono AOD 1.00 |
| `\slamEuropeOrbMonoHighDustAteHi` | `11.493` | `results/v09/slam_runs.csv` | 95% CI high ATE (m) for europe orb_mono AOD 1.00 |
| `\slamEuropeWheelGyroCleanAteMed` | `0.059` | `results/v09/slam_runs.csv` | Median ATE (m) for europe wheel_gyro AOD 0.05 |
| `\slamEuropeWheelGyroCleanAteLo` | `0.058` | `results/v09/slam_runs.csv` | 95% CI low ATE (m) for europe wheel_gyro AOD 0.05 |
| `\slamEuropeWheelGyroCleanAteHi` | `0.064` | `results/v09/slam_runs.csv` | 95% CI high ATE (m) for europe wheel_gyro AOD 0.05 |
| `\slamSandFastlioCleanAteMed` | `0.064` | `results/v09/slam_runs.csv` | Median ATE (m) for sand fast_lio2 AOD 0.05 |
| `\slamSandFastlioCleanAteLo` | `0.063` | `results/v09/slam_runs.csv` | 95% CI low ATE (m) for sand fast_lio2 AOD 0.05 |
| `\slamSandFastlioCleanAteHi` | `0.065` | `results/v09/slam_runs.csv` | 95% CI high ATE (m) for sand fast_lio2 AOD 0.05 |
| `\slamSandFastlioModDustAteMed` | `0.064` | `results/v09/slam_runs.csv` | Median ATE (m) for sand fast_lio2 AOD 0.45 |
| `\slamSandFastlioModDustAteLo` | `0.064` | `results/v09/slam_runs.csv` | 95% CI low ATE (m) for sand fast_lio2 AOD 0.45 |
| `\slamSandFastlioModDustAteHi` | `0.066` | `results/v09/slam_runs.csv` | 95% CI high ATE (m) for sand fast_lio2 AOD 0.45 |
| `\slamSandFastlioHighDustAteMed` | `0.066` | `results/v09/slam_runs.csv` | Median ATE (m) for sand fast_lio2 AOD 1.00 |
| `\slamSandFastlioHighDustAteLo` | `0.065` | `results/v09/slam_runs.csv` | 95% CI low ATE (m) for sand fast_lio2 AOD 1.00 |
| `\slamSandFastlioHighDustAteHi` | `0.067` | `results/v09/slam_runs.csv` | 95% CI high ATE (m) for sand fast_lio2 AOD 1.00 |
| `\slamSandKissicpCleanAteMed` | `5.526` | `results/v09/slam_runs.csv` | Median ATE (m) for sand kiss_icp AOD 0.05 |
| `\slamSandKissicpCleanAteLo` | `4.093` | `results/v09/slam_runs.csv` | 95% CI low ATE (m) for sand kiss_icp AOD 0.05 |
| `\slamSandKissicpCleanAteHi` | `10.368` | `results/v09/slam_runs.csv` | 95% CI high ATE (m) for sand kiss_icp AOD 0.05 |
| `\slamSandKissicpModDustAteMed` | `4.871` | `results/v09/slam_runs.csv` | Median ATE (m) for sand kiss_icp AOD 0.45 |
| `\slamSandKissicpModDustAteLo` | `3.508` | `results/v09/slam_runs.csv` | 95% CI low ATE (m) for sand kiss_icp AOD 0.45 |
| `\slamSandKissicpModDustAteHi` | `6.102` | `results/v09/slam_runs.csv` | 95% CI high ATE (m) for sand kiss_icp AOD 0.45 |
| `\slamSandKissicpHighDustAteMed` | `5.726` | `results/v09/slam_runs.csv` | Median ATE (m) for sand kiss_icp AOD 1.00 |
| `\slamSandKissicpHighDustAteLo` | `5.449` | `results/v09/slam_runs.csv` | 95% CI low ATE (m) for sand kiss_icp AOD 1.00 |
| `\slamSandKissicpHighDustAteHi` | `7.769` | `results/v09/slam_runs.csv` | 95% CI high ATE (m) for sand kiss_icp AOD 1.00 |
| `\slamSandOrbRgbdCleanAteMed` | `6.829` | `results/v09/slam_runs.csv` | Median ATE (m) for sand orb_rgbd AOD 0.05 |
| `\slamSandOrbRgbdCleanAteLo` | `5.608` | `results/v09/slam_runs.csv` | 95% CI low ATE (m) for sand orb_rgbd AOD 0.05 |
| `\slamSandOrbRgbdCleanAteHi` | `6.992` | `results/v09/slam_runs.csv` | 95% CI high ATE (m) for sand orb_rgbd AOD 0.05 |
| `\slamSandOrbRgbdHighDustAteMed` | `7.058` | `results/v09/slam_runs.csv` | Median ATE (m) for sand orb_rgbd AOD 1.00 |
| `\slamSandOrbRgbdHighDustAteLo` | `6.750` | `results/v09/slam_runs.csv` | 95% CI low ATE (m) for sand orb_rgbd AOD 1.00 |
| `\slamSandOrbRgbdHighDustAteHi` | `7.162` | `results/v09/slam_runs.csv` | 95% CI high ATE (m) for sand orb_rgbd AOD 1.00 |
| `\slamSandOrbMonoCleanAteMed` | `8.027` | `results/v09/slam_runs.csv` | Median ATE (m) for sand orb_mono AOD 0.05 |
| `\slamSandOrbMonoCleanAteLo` | `7.384` | `results/v09/slam_runs.csv` | 95% CI low ATE (m) for sand orb_mono AOD 0.05 |
| `\slamSandOrbMonoCleanAteHi` | `8.446` | `results/v09/slam_runs.csv` | 95% CI high ATE (m) for sand orb_mono AOD 0.05 |
| `\slamSandOrbMonoHighDustAteMed` | `7.019` | `results/v09/slam_runs.csv` | Median ATE (m) for sand orb_mono AOD 1.00 |
| `\slamSandOrbMonoHighDustAteLo` | `6.444` | `results/v09/slam_runs.csv` | 95% CI low ATE (m) for sand orb_mono AOD 1.00 |
| `\slamSandOrbMonoHighDustAteHi` | `8.593` | `results/v09/slam_runs.csv` | 95% CI high ATE (m) for sand orb_mono AOD 1.00 |
| `\slamSandWheelGyroCleanAteMed` | `0.025` | `results/v09/slam_runs.csv` | Median ATE (m) for sand wheel_gyro AOD 0.05 |
| `\slamSandWheelGyroCleanAteLo` | `0.024` | `results/v09/slam_runs.csv` | 95% CI low ATE (m) for sand wheel_gyro AOD 0.05 |
| `\slamSandWheelGyroCleanAteHi` | `0.028` | `results/v09/slam_runs.csv` | 95% CI high ATE (m) for sand wheel_gyro AOD 0.05 |
| `\slamAgriFastlioCleanAteMed` | `0.042` | `results/v09/slam_runs.csv` | Median ATE (m) for agri fast_lio2 AOD 0.05 |
| `\slamAgriFastlioCleanAteLo` | `0.041` | `results/v09/slam_runs.csv` | 95% CI low ATE (m) for agri fast_lio2 AOD 0.05 |
| `\slamAgriFastlioCleanAteHi` | `0.043` | `results/v09/slam_runs.csv` | 95% CI high ATE (m) for agri fast_lio2 AOD 0.05 |
| `\slamAgriFastlioModDustAteMed` | `0.043` | `results/v09/slam_runs.csv` | Median ATE (m) for agri fast_lio2 AOD 0.45 |
| `\slamAgriFastlioModDustAteLo` | `0.042` | `results/v09/slam_runs.csv` | 95% CI low ATE (m) for agri fast_lio2 AOD 0.45 |
| `\slamAgriFastlioModDustAteHi` | `0.044` | `results/v09/slam_runs.csv` | 95% CI high ATE (m) for agri fast_lio2 AOD 0.45 |
| `\slamAgriFastlioHighDustAteMed` | `0.041` | `results/v09/slam_runs.csv` | Median ATE (m) for agri fast_lio2 AOD 1.00 |
| `\slamAgriFastlioHighDustAteLo` | `0.039` | `results/v09/slam_runs.csv` | 95% CI low ATE (m) for agri fast_lio2 AOD 1.00 |
| `\slamAgriFastlioHighDustAteHi` | `0.044` | `results/v09/slam_runs.csv` | 95% CI high ATE (m) for agri fast_lio2 AOD 1.00 |
| `\slamAgriKissicpCleanAteMed` | `0.342` | `results/v09/slam_runs.csv` | Median ATE (m) for agri kiss_icp AOD 0.05 |
| `\slamAgriKissicpCleanAteLo` | `0.291` | `results/v09/slam_runs.csv` | 95% CI low ATE (m) for agri kiss_icp AOD 0.05 |
| `\slamAgriKissicpCleanAteHi` | `0.365` | `results/v09/slam_runs.csv` | 95% CI high ATE (m) for agri kiss_icp AOD 0.05 |
| `\slamAgriKissicpModDustAteMed` | `0.234` | `results/v09/slam_runs.csv` | Median ATE (m) for agri kiss_icp AOD 0.45 |
| `\slamAgriKissicpModDustAteLo` | `0.224` | `results/v09/slam_runs.csv` | 95% CI low ATE (m) for agri kiss_icp AOD 0.45 |
| `\slamAgriKissicpModDustAteHi` | `0.261` | `results/v09/slam_runs.csv` | 95% CI high ATE (m) for agri kiss_icp AOD 0.45 |
| `\slamAgriKissicpHighDustAteMed` | `0.186` | `results/v09/slam_runs.csv` | Median ATE (m) for agri kiss_icp AOD 1.00 |
| `\slamAgriKissicpHighDustAteLo` | `0.167` | `results/v09/slam_runs.csv` | 95% CI low ATE (m) for agri kiss_icp AOD 1.00 |
| `\slamAgriKissicpHighDustAteHi` | `0.187` | `results/v09/slam_runs.csv` | 95% CI high ATE (m) for agri kiss_icp AOD 1.00 |
| `\slamAgriOrbRgbdCleanAteMed` | `17.559` | `results/v09/slam_runs.csv` | Median ATE (m) for agri orb_rgbd AOD 0.05 |
| `\slamAgriOrbRgbdCleanAteLo` | `14.440` | `results/v09/slam_runs.csv` | 95% CI low ATE (m) for agri orb_rgbd AOD 0.05 |
| `\slamAgriOrbRgbdCleanAteHi` | `18.632` | `results/v09/slam_runs.csv` | 95% CI high ATE (m) for agri orb_rgbd AOD 0.05 |
| `\slamAgriOrbRgbdHighDustAteMed` | `16.214` | `results/v09/slam_runs.csv` | Median ATE (m) for agri orb_rgbd AOD 1.00 |
| `\slamAgriOrbRgbdHighDustAteLo` | `12.137` | `results/v09/slam_runs.csv` | 95% CI low ATE (m) for agri orb_rgbd AOD 1.00 |
| `\slamAgriOrbRgbdHighDustAteHi` | `19.260` | `results/v09/slam_runs.csv` | 95% CI high ATE (m) for agri orb_rgbd AOD 1.00 |
| `\slamAgriOrbMonoCleanAteMed` | `17.435` | `results/v09/slam_runs.csv` | Median ATE (m) for agri orb_mono AOD 0.05 |
| `\slamAgriOrbMonoCleanAteLo` | `17.046` | `results/v09/slam_runs.csv` | 95% CI low ATE (m) for agri orb_mono AOD 0.05 |
| `\slamAgriOrbMonoCleanAteHi` | `17.864` | `results/v09/slam_runs.csv` | 95% CI high ATE (m) for agri orb_mono AOD 0.05 |
| `\slamAgriOrbMonoHighDustAteMed` | `18.257` | `results/v09/slam_runs.csv` | Median ATE (m) for agri orb_mono AOD 1.00 |
| `\slamAgriOrbMonoHighDustAteLo` | `17.263` | `results/v09/slam_runs.csv` | 95% CI low ATE (m) for agri orb_mono AOD 1.00 |
| `\slamAgriOrbMonoHighDustAteHi` | `18.515` | `results/v09/slam_runs.csv` | 95% CI high ATE (m) for agri orb_mono AOD 1.00 |
| `\slamAgriWheelGyroCleanAteMed` | `0.029` | `results/v09/slam_runs.csv` | Median ATE (m) for agri wheel_gyro AOD 0.05 |
| `\slamAgriWheelGyroCleanAteLo` | `0.027` | `results/v09/slam_runs.csv` | 95% CI low ATE (m) for agri wheel_gyro AOD 0.05 |
| `\slamAgriWheelGyroCleanAteHi` | `0.030` | `results/v09/slam_runs.csv` | 95% CI high ATE (m) for agri wheel_gyro AOD 0.05 |
| `\vprEuropePThreeNetVLADWrr` | `29.8` | `results/v09/vpr_runs.csv` | Protocol 3 WRR (%) for NetVLAD on europe |
| `\vprEuropePThreeNetVLADROne` | `63.8` | `results/v09/vpr_runs.csv` | Protocol 3 Recall@1 (%) for NetVLAD on europe |
| `\vprEuropePThreeMixVPRWrr` | `21.4` | `results/v09/vpr_runs.csv` | Protocol 3 WRR (%) for MixVPR on europe |
| `\vprEuropePThreeMixVPRROne` | `70.2` | `results/v09/vpr_runs.csv` | Protocol 3 Recall@1 (%) for MixVPR on europe |
| `\vprEuropePThreeBoQWrr` | `18.0` | `results/v09/vpr_runs.csv` | Protocol 3 WRR (%) for BoQ on europe |
| `\vprEuropePThreeBoQROne` | `75.6` | `results/v09/vpr_runs.csv` | Protocol 3 Recall@1 (%) for BoQ on europe |
| `\vprEuropePThreeThumbnailWrr` | `35.1` | `results/v09/vpr_runs.csv` | Protocol 3 WRR (%) for Thumbnail on europe |
| `\vprEuropePThreeThumbnailROne` | `18.4` | `results/v09/vpr_runs.csv` | Protocol 3 Recall@1 (%) for Thumbnail on europe |
| `\vprSandPThreeNetVLADWrr` | `96.8` | `results/v09/vpr_runs.csv` | Protocol 3 WRR (%) for NetVLAD on sand |
| `\vprSandPThreeNetVLADROne` | `0.8` | `results/v09/vpr_runs.csv` | Protocol 3 Recall@1 (%) for NetVLAD on sand |
| `\vprSandPThreeMixVPRWrr` | `97.5` | `results/v09/vpr_runs.csv` | Protocol 3 WRR (%) for MixVPR on sand |
| `\vprSandPThreeMixVPRROne` | `0.6` | `results/v09/vpr_runs.csv` | Protocol 3 Recall@1 (%) for MixVPR on sand |
| `\vprSandPThreeBoQWrr` | `98.0` | `results/v09/vpr_runs.csv` | Protocol 3 WRR (%) for BoQ on sand |
| `\vprSandPThreeBoQROne` | `3.1` | `results/v09/vpr_runs.csv` | Protocol 3 Recall@1 (%) for BoQ on sand |
| `\vprSandPThreeThumbnailWrr` | `49.0` | `results/v09/vpr_runs.csv` | Protocol 3 WRR (%) for Thumbnail on sand |
| `\vprSandPThreeThumbnailROne` | `1.0` | `results/v09/vpr_runs.csv` | Protocol 3 Recall@1 (%) for Thumbnail on sand |
| `\vprAgriPThreeNetVLADWrr` | `93.9` | `results/v09/vpr_runs.csv` | Protocol 3 WRR (%) for NetVLAD on agri |
| `\vprAgriPThreeNetVLADROne` | `0.3` | `results/v09/vpr_runs.csv` | Protocol 3 Recall@1 (%) for NetVLAD on agri |
| `\vprAgriPThreeMixVPRWrr` | `98.1` | `results/v09/vpr_runs.csv` | Protocol 3 WRR (%) for MixVPR on agri |
| `\vprAgriPThreeMixVPRROne` | `0.0` | `results/v09/vpr_runs.csv` | Protocol 3 Recall@1 (%) for MixVPR on agri |
| `\vprAgriPThreeBoQWrr` | `91.7` | `results/v09/vpr_runs.csv` | Protocol 3 WRR (%) for BoQ on agri |
| `\vprAgriPThreeBoQROne` | `0.0` | `results/v09/vpr_runs.csv` | Protocol 3 Recall@1 (%) for BoQ on agri |
| `\vprAgriPThreeThumbnailWrr` | `85.1` | `results/v09/vpr_runs.csv` | Protocol 3 WRR (%) for Thumbnail on agri |
| `\vprAgriPThreeThumbnailROne` | `2.2` | `results/v09/vpr_runs.csv` | Protocol 3 Recall@1 (%) for Thumbnail on agri |
| `\bypassEuropeFullUnifSrNinetyLossPct` | `10.2` | `results/v09/energy/electrical_bypass_study.json` | SR 0.90 noon DC loss (%) for europe full72 uniform_dust |
| `\paybackEuropeFullUnifSrNinetyMin` | `16.4` | `results/v09/energy/electrical_bypass_study.json` | Generated sun-minute payback at SR 0.90 for europe full72 uniform_dust |
| `\bypassEuropeFullEdgeSrNinetyLossPct` | `54.1` | `results/v09/energy/electrical_bypass_study.json` | SR 0.90 noon DC loss (%) for europe full72 edge_deposit |
| `\paybackEuropeFullEdgeSrNinetyMin` | `3.1` | `results/v09/energy/electrical_bypass_study.json` | Generated sun-minute payback at SR 0.90 for europe full72 edge_deposit |
| `\bypassEuropeHalfUnifSrNinetyLossPct` | `10.2` | `results/v09/energy/electrical_bypass_study.json` | SR 0.90 noon DC loss (%) for europe half144 uniform_dust |
| `\paybackEuropeHalfUnifSrNinetyMin` | `16.4` | `results/v09/energy/electrical_bypass_study.json` | Generated sun-minute payback at SR 0.90 for europe half144 uniform_dust |
| `\bypassEuropeHalfEdgeSrNinetyLossPct` | `28.7` | `results/v09/energy/electrical_bypass_study.json` | SR 0.90 noon DC loss (%) for europe half144 edge_deposit |
| `\paybackEuropeHalfEdgeSrNinetyMin` | `5.9` | `results/v09/energy/electrical_bypass_study.json` | Generated sun-minute payback at SR 0.90 for europe half144 edge_deposit |
| `\bypassSandFullUnifSrNinetyLossPct` | `10.2` | `results/v09/energy/electrical_bypass_study.json` | SR 0.90 noon DC loss (%) for sand full72 uniform_dust |
| `\paybackSandFullUnifSrNinetyMin` | `15.7` | `results/v09/energy/electrical_bypass_study.json` | Generated sun-minute payback at SR 0.90 for sand full72 uniform_dust |
| `\bypassSandFullEdgeSrNinetyLossPct` | `53.5` | `results/v09/energy/electrical_bypass_study.json` | SR 0.90 noon DC loss (%) for sand full72 edge_deposit |
| `\paybackSandFullEdgeSrNinetyMin` | `3.0` | `results/v09/energy/electrical_bypass_study.json` | Generated sun-minute payback at SR 0.90 for sand full72 edge_deposit |
| `\bypassSandHalfUnifSrNinetyLossPct` | `10.2` | `results/v09/energy/electrical_bypass_study.json` | SR 0.90 noon DC loss (%) for sand half144 uniform_dust |
| `\paybackSandHalfUnifSrNinetyMin` | `15.7` | `results/v09/energy/electrical_bypass_study.json` | Generated sun-minute payback at SR 0.90 for sand half144 uniform_dust |
| `\bypassSandHalfEdgeSrNinetyLossPct` | `28.5` | `results/v09/energy/electrical_bypass_study.json` | SR 0.90 noon DC loss (%) for sand half144 edge_deposit |
| `\paybackSandHalfEdgeSrNinetyMin` | `5.6` | `results/v09/energy/electrical_bypass_study.json` | Generated sun-minute payback at SR 0.90 for sand half144 edge_deposit |
| `\bypassAgriFullUnifSrNinetyLossPct` | `10.2` | `results/v09/energy/electrical_bypass_study.json` | SR 0.90 noon DC loss (%) for agri full72 uniform_dust |
| `\paybackAgriFullUnifSrNinetyMin` | `17.1` | `results/v09/energy/electrical_bypass_study.json` | Generated sun-minute payback at SR 0.90 for agri full72 uniform_dust |
| `\bypassAgriFullEdgeSrNinetyLossPct` | `54.2` | `results/v09/energy/electrical_bypass_study.json` | SR 0.90 noon DC loss (%) for agri full72 edge_deposit |
| `\paybackAgriFullEdgeSrNinetyMin` | `3.2` | `results/v09/energy/electrical_bypass_study.json` | Generated sun-minute payback at SR 0.90 for agri full72 edge_deposit |
| `\bypassAgriHalfUnifSrNinetyLossPct` | `10.2` | `results/v09/energy/electrical_bypass_study.json` | SR 0.90 noon DC loss (%) for agri half144 uniform_dust |
| `\paybackAgriHalfUnifSrNinetyMin` | `17.1` | `results/v09/energy/electrical_bypass_study.json` | Generated sun-minute payback at SR 0.90 for agri half144 uniform_dust |
| `\bypassAgriHalfEdgeSrNinetyLossPct` | `28.7` | `results/v09/energy/electrical_bypass_study.json` | SR 0.90 noon DC loss (%) for agri half144 edge_deposit |
| `\paybackAgriHalfEdgeSrNinetyMin` | `6.1` | `results/v09/energy/electrical_bypass_study.json` | Generated sun-minute payback at SR 0.90 for agri half144 edge_deposit |
| `\annualSandFullUnifRecKwh` | `632.4` | `results/v09/energy_annual.csv` | Annual TMY recovered AC (kWh, energy-only bound) for sand full72 uniform_dust |
| `\annualSandFullEdgeRecKwh` | `3833.7` | `results/v09/energy_annual.csv` | Annual TMY recovered AC (kWh, energy-only bound) for sand full72 edge_deposit |
| `\annualSandHalfUnifRecKwh` | `632.2` | `results/v09/energy_annual.csv` | Annual TMY recovered AC (kWh, energy-only bound) for sand half144 uniform_dust |
| `\annualSandHalfEdgeRecKwh` | `2361.4` | `results/v09/energy_annual.csv` | Annual TMY recovered AC (kWh, energy-only bound) for sand half144 edge_deposit |
| `\annualEuropeFullUnifRecKwh` | `144.5` | `results/v09/energy_annual.csv` | Annual TMY recovered AC (kWh, energy-only bound) for europe full72 uniform_dust |
| `\annualEuropeFullEdgeRecKwh` | `1287.6` | `results/v09/energy_annual.csv` | Annual TMY recovered AC (kWh, energy-only bound) for europe full72 edge_deposit |
| `\annualEuropeHalfUnifRecKwh` | `144.3` | `results/v09/energy_annual.csv` | Annual TMY recovered AC (kWh, energy-only bound) for europe half144 uniform_dust |
| `\annualEuropeHalfEdgeRecKwh` | `1113.2` | `results/v09/energy_annual.csv` | Annual TMY recovered AC (kWh, energy-only bound) for europe half144 edge_deposit |
| `\annualAgriFullUnifRecKwh` | `186.3` | `results/v09/energy_annual.csv` | Annual TMY recovered AC (kWh, energy-only bound) for agri full72 uniform_dust |
| `\annualAgriFullEdgeRecKwh` | `1668.9` | `results/v09/energy_annual.csv` | Annual TMY recovered AC (kWh, energy-only bound) for agri full72 edge_deposit |
| `\annualAgriHalfUnifRecKwh` | `186.3` | `results/v09/energy_annual.csv` | Annual TMY recovered AC (kWh, energy-only bound) for agri half144 uniform_dust |
| `\annualAgriHalfEdgeRecKwh` | `1250.5` | `results/v09/energy_annual.csv` | Annual TMY recovered AC (kWh, energy-only bound) for agri half144 edge_deposit |
| `\verdictH1` | `PARTIAL` | `results/analysis/v09_verdicts.json` | Pre-registered verdict for H1 |
| `\verdictH2` | `NOT SUPPORTED` | `results/analysis/v09_verdicts.json` | Pre-registered verdict for H2 |
| `\verdictH3` | `NOT SUPPORTED` | `results/analysis/v09_verdicts.json` | Pre-registered verdict for H3 |
| `\verdictH4` | `NOT SUPPORTED` | `results/analysis/v09_verdicts.json` | Pre-registered verdict for H4 |
| `\verdictH5` | `SUPPORTED` | `results/analysis/v09_verdicts.json` | Pre-registered verdict for H5 |
