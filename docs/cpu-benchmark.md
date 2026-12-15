# SolarLab CPU benchmark and early development notes

These archived instructions describe prepared development environments. For a fresh checkout, follow the [project quick start](../README.md#run-a-cpu-simulation).

SolarLab targets an open seeded farm generator and controlled-variation perception benchmark following the MarsLab pattern (2609.34702 and survey 2609.34743). AgriGen (2609.25725) is related work. The contribution is the protocol and generator. E1a tests visual SLAM under surface dust and glare, E1b lidar SLAM in repetitive rows, E2 wrong-row retrieval and E3 thermal hotspot detection. The energy and soiling layer supports inspection and cleaning use cases. Private local development, release licence pending. See [architecture](architecture.md) and [schema](data_schema.md).

## Preserved ECTE498 CPU MVP

Open SolarLab.html for a replay. Select a preset, click a row and scrub the date. The map and chart show the uncleaned reference scenario. Cards show totals over the whole horizon. For new runs launch the Python app from this folder on Ubuntu or macOS with Python 3.12.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

Open http://127.0.0.1:8765 if the browser stays closed. Use Configure run, change inputs and run the checks. JSON export includes config, daily arrays, row choices and cumulative net recovery. Custom Parquet and layout files go to data/custom/SEED and replace the preceding custom run there. Save each experiment separately if needed. Stop with Ctrl+C.

## Reproduce

Run bash check.sh in the activated environment for tests, energy checks, independent process replay, training calibration, validation, scale checks and HTML rebuild. A failed test or gate exits nonzero. Inspect results/checks.json and the previous entries in results/history.jsonl. The history records the engine hash. Reopen the replay after rebuilding. The suite regenerates benchmark files. Keep configs/farm.yaml unchanged for comparison. Run a copy for a custom batch.

```bash
cp configs/farm.yaml custom.yaml
python sim.py --config custom.yaml --seed 101 --out data/my-study
```

The CLI defaults to a ±1 pp exploratory band. Use the app and evaluate.py for the training-calibrated benchmark. The CLI accepts arbitrary seed integers, so reserve 0–4 until protocol freeze. Test seeds were unused. Data included for 29 seeds, each with 17,280 hourly rows and 720 daily rows. SHA-256 checks cover the 58 Parquet files. The 40 and 100 row cases and extra dust case are in results/cases.json, separate from the 29 default runs.

## Reading the evidence

- Dubai starting 1 Jan 2027, 120 synthetic days. pvlib Ineichen clear sky, constant 25 °C and 2 m/s, seeded rain, daily Kimber, SAPM cell temperature and PVWatts. Rates and events require calibration. Uniform strings share irradiance. Jitter affects layout only. No shading, clouds, curtailment, faults, sensor drift or spatial temperature gradient. No NASA file ingestion.
- Reference row 0 is kept clean and excluded from error metrics. Each eligible hour at or above 600 W/m² contributes a measured DC ratio to the day's mean. Missing days remain blank. Samples are row-days, which share weather and reference noise. Pooled training absolute residuals set the central band at the 95th empirical percentile. The thresholds are MAE ≤2 percentage points and empirical coverage ≥90%. No independence or guaranteed out-of-distribution coverage is assumed.
- The dust check adds 8 pp to rows 1, 2 and 4 on day index 45 until reset. This is a mild stress test for a same-day power ratio. It does not establish generalization to real dust. The complete thesis still needs the Kalman and learned estimators, an independent mismatch model, field calibration, a planner, fixed and price-aware comparators and paired inference.
- The night policy ranks observed losses, cleans up to two qualifying rows and applies a perfect reset the next morning. It reuses the same multiplicative meter noise across scenarios. Natural resets clear accumulated differences. Energy is incremental AC export versus no discretionary cleaning less cleaning charge at the meter. The constantly clean reference is common to both scenarios. The inspection route is optional and excluded from this power-only policy. Cleaning power, efficiency and capacity are assumptions. No optimality claim.
- Each park uses one rectangular module type, one orientation and uniform south-facing rows. Limits are 250,000 modules and 150,000 row-days per run. A single row gives only a reference, no route or scored samples. Layout arrays are east, north, up in metres, yaw and tilt in degrees. IDs and event days start at zero. Use quoted ISO dates for manual washes.
- The inspection model accepts a rectangular robot envelope, speed, constant loads and battery. Route waypoints are east/north metres on corridor centres with 2 m overrun. Fit is a preliminary width and length screen. No turning radius, traction, docking, acceleration or collision simulation. Panel size affects geometry, rated watts control output. Real robot loads and rig data are pending.
- No Isaac or GPU runtime here. No rendered images, image estimator, GPU timing, freeze, queue or remote push. The dashboard is a schematic. See README.md for the remote implementation plan and references/ for the thesis and two papers.

## Private 0.6 development build

Start with [the local guide](v06.md) for the recorded results, uneven terrain, coupled weather, independent sensor clock and local dev benchmarks. Legacy controls remain available. Read [the schema](data_schema.md) before using asynchronous recordings.
