# Does camera-assisted cleaning recover more electricity?

**Update:** [Fresh Isaac post-cleaning study](FRESH.md) includes all scheduled camera updates under a new noon-only protocol. The original restricted comparison follows.

## Validation findings · 21 December 2026

For a persistent +2% meter gain, three spread-out inspection days increased mean net recovery by 91.32 kWh over power-only control. All four layouts improved, with gains of 73.56 to 127.27 kWh after averaging the ten training initializations within each layout. The controller washed an average of 109 rows over the season versus 28.25 for power alone. A positively biased meter can hide dirt from the 1% threshold. An early camera observation can correct that bias before most cleaning decisions.

With healthy meters there was no consistent advantage. Eight patrol days reduced net recovery on all four layouts. Increasing inspection frequency alone is therefore difficult to justify under these assumptions. The ordering also depends on when drift begins. For late drift, eight visits beat three on average but neither improved every layout.

Mean incremental AC export less meter-side cleaning and patrol costs, in kWh relative to no discretionary cleaning over 120 days:

| Meter condition | Fixed interval | Power GRU | Three clustered | Three spread | Eight |
|---|---:|---:|---:|---:|---:|
| Healthy |600.71|1065.48|1054.84|1065.41|1056.68|
| +2% throughout |600.71|885.07|885.01|976.39|947.63|
| +2% from day 26 |600.71|919.25|919.18|922.25|927.15|
| 30% missing |600.71|1055.09|1053.12|1055.07|1053.77|

## Design

SolarLab v1.0.0 at 2ba84d0 supplies the scheduler and six-row dry-season data. SolarFusion-MM adf8ebe supplies inference with frozen YOLO runs 498–507 from a589a7f. The four validation layouts 300–303 are the independent units. Results are exploratory and simulated. They do not establish performance on larger parks, other weather, sealed tests or hardware.

The first six days initialize trailing windows. On each subsequent day each policy observes its own noisy row/reference ratio and weather. The trained GRU, calibrated gain tracker and precision fusion run before the night decision. A paired missingness mask is shared across policies and initializations. The threshold comes from the frozen v3 tuning file. The v3 budget includes travel, dwell, reserve and charging. Fixed cleaning uses a staggered 30-day rotation starting on day 25 to avoid starving distant rows. No final-night work is credited. Each action resets loss before the next day's deposition. The v1 dry fixture has zero wash residual, a day-45 deposition event and a shared day-60 wash. Export is recomputed hourly using PVWatts.

The primary arms use stored, pooled YOLO camera predictions only while the row matches the recorded trajectory. After discretionary cleaning, that row receives no archived camera update until the shared wash. This rule uses the action history. The tracker continues predicting between observations. No new post-clean images were rendered. Consequently this measures a controller with restricted camera availability. Under persistent gain, only 6.1 of 15 scheduled row observations were usable on average for three spread visits, and 11.9 of 40 for eight. Inspection costs apply even when an observation is excluded.

## Sensitivity and limits

Three clustered days are 44, 45 and 60. Three spread days are 10, 52 and 85. Eight days are 10, 25, 44, 45, 52, 60, 85 and 110. Each inspection day includes three traversals at 09, 12 and 15 h. Each costs 6.6784 battery Wh at the assumed 85 W. At 90% charging efficiency, three and eight days draw 0.0668 and 0.1781 kWh respectively. Cleaning uses a separate 50 Wh per row plus travel. All loads are assumed. Doubling patrol costs leaves the persistent-gain advantage at 91.26 and 62.38 kWh respectively.

The secondary proxy arms apply the archived camera error to the new simulated SR when a matched frame is unavailable. This assumes error transfers across dust levels. Under persistent gain the corresponding advantages are 92.75 and 84.04 kWh. These are sensitivity results only. They cannot replace synchronized post-wash rendering. A final study should rerender changed row states and freeze the test protocol before opening any holdout.

## Reproduction on the ZBOX

From the integration clone, use the existing sibling SolarLab CPU environment, solarlab-thesis data and home-directory solarfusion-mm environment. No network or GPU is needed.

```bash
cd ~/Desktop/SolarLab-72h/SolarLab-integration
bash thesis/run.sh thesis/experiment.py runs/thesis-v1
bash thesis/run.sh thesis/check.py runs/thesis-v1
```

The first command resumes completed model shards and checks input hashes. Use a fresh output directory to rerun from scratch. The second validates and regenerates the CSVs. The two fresh runs matched byte-for-byte across all ten Parquet shards. Checks cover 172,800 arm-days, nightly action timing, meter bills, no-action identity, archived power prediction parity on model 498, and camera eligibility. The simulator and scheduling regression subset passed 21 tests. Seeds 0–4 remained sealed.

[Summary](results/summary.csv) · [Layout means](results/layouts.csv) · [Paired seasons](results/paired.csv) · [Input hashes](results/inputs.json)
