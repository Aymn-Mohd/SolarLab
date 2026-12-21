# Post-cleaning camera observations and net energy

21 December 2026 · SolarLab thesis integration · Validation only

## Findings

Under persistent +2% meter gain, three spread-out patrols recovered 99.00 kWh more than power-only cleaning over 120 days. After averaging ten model initializations within each layout, the improvement ranged from 86.38 to 111.33 kWh across four layouts. Eight patrols recovered 96.90 kWh more, with layout gains of 87.80 to 106.74 kWh. The small difference between the schedules does not establish a universal winner.

Mean net electricity recovered relative to no discretionary cleaning, in kWh after cleaning, travel and charging losses:

| Meter condition | Fixed interval | Power GRU | Three clustered | Three spread | Eight |
|---|---:|---:|---:|---:|---:|
| Healthy |600.71|1065.48|1062.92|1062.47|1063.16|
| +2% from day 0 |600.71|885.07|919.18|984.07|981.97|
| +2% from day 26 |600.71|919.25|953.83|969.45|972.27|
| 30% missing |600.71|1055.09|1053.30|1054.01|1056.13|

Both spread and eight-patrol schedules improved all four layouts under late drift and reduced recovery on all four under healthy meters. With missing readings the sign varied across layouts. When a positive gain obscured soiling, the camera helped the controller identify rows that warranted cleaning. With healthy meters, extra interventions and changed scheduling could reduce net yield. These results support testing whether inspection can be triggered by independent evidence of meter problems. They do not validate such a trigger.

## RQ2 experiment

The six-row dry fixture uses one reference row and five scored rows. SolarLab v1.0.0 provides weather, seeded dust, hourly PVWatts export and the constrained service budget. Each policy starts with the same history and receives its own post-action row power. The controller runs after a seven-day window is available. It applies the frozen 1% loss threshold to estimated SR and charges service to the decision night. Cleaning changes the following day's state. The fixed comparator staggers rows on a 30-day cycle. All policies share a day-45 dust event on rows 1, 2 and 4 and a day-60 reset.

The training initializations are 498–507. Layouts 300–303 are the four independent validation units. The SolarFusion-MM v3 weights and calibration are frozen. At each patrol, the simulator generates a seeded glass texture for each row from its current state. Isaac Sim 5.1 renders noon RGB, metric depth and instance masks. The camera samples one central pose per corridor at x = 7 m. Two usable panel crops per frame feed the frozen YOLO camera branch. The gain tracker and fusion then update the estimate used by the scheduler. No archived predictions or error proxies supply the camera updates. Rendering is shared only for the same layout, date and six SR values rounded to 12 decimals. Shared scenes omit policy-specific meter readings. The links table joins each observation to its own policy ledger.

**Sampling change.** This is a new noon-only experiment. The earlier study pooled three complete traversals per inspection date and excluded changed rows or used an error proxy. The present study charges one full traversal and samples five poses. The difference between the two studies cannot be attributed solely to fresh imagery. The original uncertainty bands were not recalibrated for sparse views. This energy study does not resolve the separate RQ1 coverage miss.

## RQ3 sensitivity

Clustered patrols used days 44, 45 and 60. Spread patrols used 10, 52 and 85. Eight visits used 10, 25, 44, 45, 52, 60, 85 and 110. Under persistent drift, spreading the same three visits increased mean net energy by 64.89 kWh relative to clustering them. Three spread visits averaged 107.05 row washes and eight visits averaged 86.33. Labor, water and wear were not priced.

One 113.14 m patrol consumes 6.678 Wh before charging losses at 85 W and 0.4 m/s. Meter-side seasonal inspection charges are 0.0223 and 0.0594 kWh for three and eight patrols at 90% efficiency. Doubling inspection cost leaves gains of 98.97 and 96.84 kWh under persistent drift. The [summary](fresh-results/summary.csv) also reports half-cost sensitivity. These are fixed-decision cost sensitivities with assumed hardware loads. The study does not establish field performance, full-park scalability or the value of vision on unobserved weather regimes.

## Example from the simulator

Layout 300, model 498, persistent gain, eight patrols, first corridor. Row 1 was washed on nights 47 and 48. Its true SR rose from 91.27% on day 45 to 99.27% on day 52. The second consecutive action illustrates a limitation of the trailing estimator after an intervention. The images are original Isaac frames at the same pose on different dates.

| Day 45 after deposition | Day 52 after cleaning |
|---|---|
| ![Day 45](fresh-results/examples/day-45.png) | ![Day 52](fresh-results/examples/day-52.png) |

## Verification and reproduction

The ZBOX produced 1,266 unique scenes, 6,330 frames and 12,660 usable crops. All 11,200 row updates were supplied, including 8,609 following discretionary cleaning since the latest shared reset. The ledger audit covered 960 arm-seasons and 115,200 daily records. All ten ledger files and three aggregate CSVs were byte-identical on replay from saved observations. Rendering itself was not repeated. The 21 simulator, scheduling and RQ3 regression tests passed. Test layouts 0–4 remain sealed.

[Paired seasons](fresh-results/paired.csv) · [Layout contrasts](fresh-results/layouts.csv) · [Scene links](fresh-results/links.csv) · [Scene inventory](fresh-results/scenes.csv) · [Audit](fresh-results/audit.json) · [Input hashes](fresh-results/inputs.json)

On the original ZBOX, raw evidence occupies about 18 GiB under data/fresh. The logs, camera predictions and daily Parquet ledgers are under runs/fresh. Use the existing SolarLab CPU and Isaac environments, solarlab-thesis data and solarfusion-mm training environment. The commands below replay the frozen observations, then independently check the ledger.

```bash
cd ~/Desktop/SolarLab-72h/SolarLab-integration
bash thesis/run.sh thesis/finish.py
bash thesis/run.sh thesis/check.py runs/fresh/ledgers --fresh
```

For a fresh run use a new checkout alongside the original with empty data/fresh and runs/fresh. Run bash thesis/start.sh once. It launches the resumable postwash tmux job with the shared GPU lock. Restart only with unchanged inputs. For a different experiment use a separate checkout. No GitHub push is required.
