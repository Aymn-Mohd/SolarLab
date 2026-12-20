# RQ3 stand-in: sensitivity of the RQ2 scheduling conclusions to uncalibrated assumptions

> **Status: every number here is simulated and uncalibrated.** This is a post-freeze, descriptive study. No rig or rover measurements exist yet. It stands in for RQ3 (`README.md`): it does not replace any assumption with a measurement. It asks how much the frozen RQ2 conclusions depend on each assumption, and therefore which assumptions most need measuring on real hardware.

Code: [`v3/rq3.py`](../../v3/rq3.py) (plan in its docstring), test: [`v3/test_rq3.py`](../../v3/test_rq3.py). Tables and figures: [`docs/reports/rq3/`](rq3/).

```bash
PYTHONPATH=. python3 -m v3.rq3 run      # OAT, 7,950 cells, ~2 min on 10 CPU workers
PYTHONPATH=. python3 -m v3.rq3 lhs      # joint Latin hypercube, 400 points, ~15 s
PYTHONPATH=. python3 -m v3.rq3 report   # CSVs, figures, headline.json
PYTHONPATH=. python3 -m pytest -q v3/test_rq3.py
```

## 1. Design

| Item | Choice |
|---|---|
| Cells | Exactly `solar.study.cell`: **small**: 4 rows, 7 dry days, accelerated dust (0.9 %/day plus a 10 pp event), one wash per night, with the exhaustive `exact()` clairvoyant optimum. **default**: 40 rows, 120 days, event scenario. |
| Seeds | The frozen RQ2 scheduling histories 5000–5049. They are paired across all policies and all levels, and `v3/sensitivity.py` already reuses them post-freeze. Test seeds 0–4 were never used (`World` also rejects seeds below 5). |
| Threshold | Frozen `v3/tuning.json` = 0.01, chosen on dev seeds 1510–1514. It was **not retuned** on any swept result. |
| Frozen code | `solar/control.py` and `solar/study.py` are unchanged; their `v3/freeze.sha256` hashes still match. A factor is applied by patching `solar.study.World` (a config change after the cell's own variant settings) and `solar.control.plan` (estimator error) inside the study process only. The test checks that both are restored. |
| Estimator error | Added to the soiling estimate the scheduler sees, with shared draws per seed and day. The original sweep also perturbed the unranked oracle diagnostic. Future sweeps leave it unchanged. This correction leaves the ranked comparisons and exact optimum unchanged. The levels come from SolarFusion-MM validation MAE: **0.19 pp** (fused, nominal), **0.40 pp** (fused, +2 % gain), **1.9 pp** (power-only, +2 % gain). Zero-mean noise uses Gaussian sd = MAE·√(π/2), i.e. 0.24, 0.50 and 2.38 pp. Bias uses ±0.4 and ±1.9 pp; + means the estimate is too clean, the direction of a +2 % meter gain. `exact()` is clairvoyant and ignores this error. |
| Metrics | Net kWh = incremental exported AC minus charger meter energy, against no cleaning (the RQ2 objective). Small cell: regret and capture against `exact()`. "Best" means the best of the 10 non-oracle policies (the oracle is diagnostic only). The verdicts on the four frozen primary contrasts (GRU, planner, risk, weekly vs threshold) use the protocol's paired seed bootstrap (10,000 resamples, PCG64 4982026, 95 % interval sign). |
| OAT | Each factor is moved alone from the cell nominal (table in §3). Mean and min–max over 50 seeds. |
| Joint pass | 400-point Latin hypercube on the 40-row cell over all 17 ranges, uniform except dust rate (log-uniform 0.25–4×). One seed per point, cycling through 5000–5049. Standardised rank-regression coefficients (SRRC). |

## 2. Nominal (frozen settings, mean [min–max] over 50 seeds, simulated)

| policy | 40 rows net kWh | 4-row net kWh | 4-row capture of `exact()` |
|---|---|---|---|
| threshold | **5,446** [698–12,368] | 18.33 [14.86–24.45] | 0.981 |
| targeted | 5,446 | 18.32 | 0.981 |
| random | 5,445 | 18.33 | 0.981 |
| risk | 5,443 | 17.99 | 0.962 |
| weekly | 5,443 | 18.33 | 0.981 |
| price | 5,439 | **18.38** | 0.984 |
| planner | 5,340 | 18.27 | 0.978 |
| gru | 5,313 | 17.15 | 0.917 |
| fixed | 1,525 | −0.40 | −0.024 |
| oracle (diagnostic) | 5,448 | 18.59 | 0.994 |
| `exact()` optimum | – | 18.70 [15.02–25.64] | 1 |

At nominal, threshold has the highest mean on 40 rows, but only by 0.19 kWh over targeted. Threshold, targeted, random, weekly, risk and price all lie within 8 kWh (0.15 %) of each other. On the 4-row benchmark, price leads by 0.05 kWh. The robust nominal RQ2 conclusions are the bootstrap verdicts. On 40 rows: threshold is better than GRU (−134 kWh) and than planner (−106 kWh); risk and weekly are inconclusive against it.

## 3. Factors, ranges and OAT results

The 40-row column is the threshold net kWh mean at each level, in the order listed. The 4-row column is threshold capture of `exact()` at each level. Values in brackets are the nominal.

| factor | levels swept (nominal) | source of range | 40-row threshold net kWh | 4-row capture |
|---|---|---|---|---|
| dust_rate (× cell nominal) | 0.03, 0.06, 0.125, 0.25, 0.5, 0.75, 1.5, 2, 3, 4 (1 = 0.15 %/day; 0.9 %/day small) | dry-climate soiling literature spans roughly 0.05–0.6 %/day; low tail extended for break-even | 829 / 894 / 1,150 / 1,747 / 2,984 / 4,225 / 7,634 / 9,273 / 10,863 / 10,909 | 1.000 / 0.998 / 0.991 / 0.980 / 0.982 / 0.982 / 0.980 / 0.983 / 0.987 / 0.985 |
| event_loss | 0, 0.04, 0.14, 0.2 (0.08) | 0.14 = frozen dust stress case | 4,621 / 5,019 / 6,050 / 6,533 | 0.962 / 0.969 / 0.985 / 0.988 |
| residual (post-wash loss) | 0, 0.01, 0.02, 0.035, 0.05 (0.005) | 0.035 = frozen residual variant | 5,828 / 5,085 / 4,430 / 3,593 / 2,899 | 0.964 / 0.992 / 0.987 / 0.973 / 0.941 |
| clean_wh (Wh per wash) | 0, 25, 40, **60.28**, 75, 90, 100, 105–250 (50) | 60.28 = benchmark report; 90 = frozen tight variant | 7,260 / 6,552 / 5,627 / 5,445 / 4,373 / 2,623 / 862 / **0 from 105 Wh** | ≈0.98 up to 100 Wh; no wash possible from 105 Wh |
| clean_s (s per wash) | 120, 420, 600, 900 (240) | 420 = frozen tight variant | 5,446 / 5,446 / 5,374 / 3,883 | 0.981 at all levels |
| speed (m/s) | 0.2, 0.3, 0.6, 0.8 (0.4) | 0.3 = frozen tight variant | 3,882 / 5,374 / 5,447 / 5,447 | 0.981 |
| battery_wh | 240, 360, 720, 960 (480) | 240 = frozen tight variant | 5,446 at every level | 0.981 |
| reserve | 0, 0.2, 0.3, 0.5 (0.1) | design choice | 5,446 at every level | 0.981 |
| charger_w | 90, 120, 360, 720 (180) | depot charger power | 500 / 3,883 / 6,696 / 7,040 | 0.980 / 0.981 / 0.981 / 0.981 |
| charge_eta | 0.75, 0.8, 0.95 (0.9) | battery/meter round trip | 5,445 / 5,446 / 5,447 | 0.981 |
| night_s (service window) | 1800, 3600, 5400 (2700) | 1800 = frozen tight variant | 2,627 / 6,244 / 6,959 | 0.981 |
| export_fraction | 0.7, 0.8, 1.0 (0.93) | export cap / DC rating | 4,996 / 5,446 / 5,446 | 0.980 / 0.981 / 0.981 |
| inverter_ratio | 0.8, 1.0, 1.1 (0.92) | stand-in for CEC/inverter parameters | 5,413 / 5,455 / 5,464 | 0.981 |
| cloud_sigma | 0.05, 0.3, 0.6 (0.18) | ≈0 is the clear-sky representative day; 0.6 = frozen dim case | 5,855 / 5,059 / 4,249 | 0.980 / 0.972 / 0.926 |
| rain_days (/yr) | 0, 3, 12, 24, 48 (6) | Dubai is roughly 5–10 washing events per year | 11,655 / 7,726 / 2,819 / 812 / 170 | n/a (benchmark is defined on dry days) |
| est_sd | 0.24, 0.50, 2.38 pp (0) | SolarFusion-MM MAE 0.19 / 0.40 / 1.9 pp | 5,438 / 5,411 / 5,293 | 0.984 / 0.976 / 0.940 |
| est_bias | −1.9, −0.4, +0.4, +1.9 pp (0) | SolarFusion-MM 0.40 / 1.9 pp | 5,432 / 5,436 / 5,443 / 5,395 | 0.971 / 0.983 / 0.968 / **0.886** |

Not swept: radiometric appearance and haze β. They affect the camera and SLAM benchmarks, not this power-based scheduler. Module power rating (`pdc0`) scales every row's energy linearly and is not swept separately.

## 4. Tornado

![Tornado](rq3/tornado.png)

The two panels answer different questions ([`tornado.csv`](rq3/tornado.csv)):

- **(a) Magnitude** (how many kWh a wash recovers). The largest swings come from **rain frequency** (11,484 kWh swing) and **dust rate** (10,080). Both are site and environment properties. Next come the **service-time chain**: **wash energy** (7,260), **charger power** (6,540) and **night window** (4,333). These matter only because they set how many washes fit in a night. Recharging is counted inside the night ("conservative no intra-night battery reuse"): one 50 Wh wash needs 1,170–1,470 s of recharge at 180 W, plus 104–674 s of travel and 240 s of washing. So **at most one wash fits in the nominal 2,700 s night**, and the frozen `max_rows=4` never binds. **Battery capacity and reserve have exactly zero effect**: under this rule the night window always binds before the battery does.
- **(b) Decision quality** (threshold regret to the `exact()` optimum, 4-row). The largest effects come from **estimator bias** (+1.71 kWh, capture 0.981 → 0.886 at +1.9 pp) and **estimator noise** (+0.76 kWh, capture 0.940 at 2.38 pp sd). Next are dust rate, residual and cloud variability, each 0.56–0.63 kWh. The decrease for clean_wh is trivial: regret reaches 0 when no wash is feasible.

## 5. Is the RQ2 winner robust?

Full per-level verdicts are in [`oat_summary.csv`](rq3/oat_summary.csv).

**Under OAT, magnitudes move a lot but the RQ2 ordering mostly holds.**

- **GRU vs threshold:** threshold is better at every feasible OAT level in both cells. The GRU verdict changes only when no wash fits at all, where both policies net 0. **Robust.** In the joint pass GRU beats threshold in only 5 % of the active samples.
- **Planner vs threshold:** nominal 40-row verdict is threshold better (−106 kWh). **It flips to planner better** whenever the service-time budget changes:
  - night window 1,800 / 3,600 / 5,400 s: +4 / +13 / +31 kWh
  - charger 720 W: +27
  - clean_s 900 s: +11
  - clean_wh 0 or 90 Wh: +29 / +4

  Planner ranks washes by benefit per second, so it gains whenever night time is the binding resource in a different way from nominal. On the 4-row benchmark, planner also becomes better under residual 0 / 3.5 / 5 %, dust 0.25–0.75×, +1.9 pp bias, and a 90 W charger. All of these gaps are 0.4 kWh or less. **This RQ2 conclusion is fragile to rover and depot timing.**
- **Risk vs threshold:** nominal is inconclusive (−3.4 kWh). It becomes **risk better** under:
  - residual ≥ 1 %: +4 to +25 kWh
  - estimator noise sd 0.5 pp: +25
  - bias −0.4 pp: +8
  - dust 0.03× and 3×

  At most other levels it becomes threshold better.
- **Weekly vs threshold:** nominal is inconclusive. It becomes threshold better under every tighter timing setting, because inspections use night time. It never becomes weekly better.
- **Overall winner by mean:** on 40 rows, threshold stops being the winner at 40 of 73 feasible OAT levels. Its gap to the per-seed best stays small: median 0.15 %, worst 37.7 kWh (1.3 %) at residual 0.05. Threshold falls below third place at 9 levels: residual 0.035 and 0.05, estimator sd 0.24 and 0.5 pp, dust 0.03×, 3× and 4×, event 0, and cloud 0.3. On the 4-row benchmark, the mean winner is usually price, by 0.05–0.6 kWh.

**In the joint pass (Latin hypercube) the threshold winner is NOT robust.** 99 of the 400 points allow no wash (clean_wh above the cliff). Of the 301 active points:

| | share of active points |
|---|---|
| threshold is the best policy | 14 / 301 (5 %) |
| price / planner / risk beat threshold | 80 % / 68 % / 77 % |
| threshold net < 0 (cleaning loses energy) | 116 / 301 (39 %) |
| every cleaning policy loses to no cleaning | 79 / 301 |

The cause is **wash residual**. With residual below 1 %, threshold is best in 21 % of points and its median gap to the best is 7.6 kWh. With residual of 2 % or more, it is best in **none** of the points and the median gap is 150–220 kWh. Two features of the model combine here:

1. The residual is modelled as an absolute post-wash loss (`loss[washed]=residual`), so washing a row that is cleaner than the residual makes it dirtier.
2. The frozen threshold rule compares estimated loss to 1 % and does not subtract the residual or the wash cost. Price and planner do both.

So when the residual is above the 1 % threshold, threshold washes rows it cannot improve. SRRC agrees: residual is the strongest driver of planner − threshold (+0.43) and second for regret (+0.34). Clean_wh is first for regret (−0.39), and rain is the strongest driver of threshold net (−0.41). R² is 0.16–0.51 because the response has cliffs and is not linear in ranks ([`lhs_srrc.csv`](rq3/lhs_srrc.csv)). Treat this box as a **stress envelope**, not a probability-weighted forecast: it places, for example, rain at 0–48 per year and residual at 0–5 % with uniform weight.

## 6. Break-even: where cleaning stops paying

![Break-even 1](rq3/breakeven_wash.png)

- **Wash energy: a feasibility cliff, not an energy break-even.** With a 2,700 s night, a 180 W charger and 240 s per wash, a wash stops fitting the night above **64.4 Wh** for the farthest of 40 rows and above **103.6 Wh** for the nearest. Net falls from 5,445 kWh at 60.28 Wh to 862 kWh at 100 Wh, and is **0 for every policy from 105 Wh** in both cells. The benchmark-report value of 60.28 Wh sits **4 Wh below** the point where the farthest rows drop out. The energy-only break-even is far beyond the cliff: the mean recovered energy per threshold wash corresponds to about **46.9 kWh** of rover energy. In this model, the energy cost of washing never ends its benefit; running out of night time does.
- Other edges:
  - charger 90 W: net falls 91 %, to 500 kWh
  - speed 0.2 m/s: −29 %
  - clean_s 900 s: −29 %
  - night window 1,800 s: −52 %

![Break-even 2](rq3/breakeven_loss.png)

- **Soiling loss at which one wash pays back its meter energy** (analytic, using the 40-row nominal model: clean row ≈ 33.5 kWh/day, residual 0.5 pp, mean drive energy). At 50 Wh it is **0.70 %** for payback within 1 day, **0.53 %** within 7 days and **0.51 %** within 30 days. Up to the cliff it stays below **0.9 %**. The break-even is dominated by the residual. The frozen 1 % threshold sits above all of these values, so at nominal it is slightly conservative. Once the residual exceeds 1 %, the threshold is below break-even (§5).

## 7. What to measure first on the rig and rover

Ranked by how much each assumption changes the RQ2 decision (ranking, regret to `exact()`, feasibility), not by kWh magnitude alone:

1. **Per-wash service time budget: wash energy (Wh), wash duration (s) and depot charger power/efficiency, including the real charge curve.** Together these set washes per night, which drives a 7,260 kWh swing (wash energy) and the cliff at 64–104 Wh. The 60.28 Wh estimate sits 4 Wh from the cliff, and planner vs threshold flips whenever this budget moves. `solar/hardware.py` already imports `clean_wh`, `clean_s`, speed, drive/idle power and `eta` from rig CSVs. The real charger curve (constant-current/constant-voltage taper) is **not modelled**; the model assumes constant power. Also fix the actual night service window: it is an operating choice, but its effect is just as large.
2. **Wash residual, and its functional form.** Is it an absolute floor, as modelled, or a fraction of the pre-wash dust? Residual ≥ 1 % flips risk vs threshold, drops 4-row capture to 0.94 at 5 %, and drives the joint-pass collapse of threshold. Measure the before/after soiling ratio per wash with the Isc reference pair (`isc_ref_a`, `isc_dirty_a` already in the ingest schema).
3. **Soiling-estimate bias from meter gain drift.** This is the largest decision-quality effect: capture falls from 0.981 to 0.886 at +1.9 pp, which is the power-only error level under +2 % gain. Fused-level error (0.4 pp) costs only about 0.01–0.02 capture. Measure drift of the row meters against the reference cell over weeks; SolarFusion-MM's drift flag needs the camera.
4. **Site dust rate, storm deposits and rain frequency.** These dominate the size of the benefit (10,000–11,500 kWh swings) but move the ranking only at the extremes. They are environmental: measure them with the reference/dirty cell pair over a season, not on the rover.
5. **Rover speed** (it matters only below about 0.3 m/s) and **cloud variability** (the clear-sky representative-day assumption overstates gains by about 7 % at cloud sigma 0.05 versus nominal).

**Low priority:** battery capacity and reserve have zero effect while recharge is inside the night window. Charge efficiency is worth ≤ 1.6 kWh, inverter ratio ≤ 51 kWh, and the export cap matters only below 0.8.

## 8. Limits and what was not checked

- Everything is simulated: synthetic weather, a synthetic dust process and synthetic hardware parameters. No value has been calibrated against the rig or rover.
- Seeds 5000–5049 are the frozen RQ2 scoring seeds reused post-freeze; this is descriptive, not a new confirmatory test. Test seeds 0–4 were never touched. The threshold was not retuned.
- The estimator error is injected as independent Gaussian noise or a constant bias on the scheduler's input. Real SolarFusion-MM errors are correlated in time and across rows, and arrive together with the error the in-simulation filter already makes.
- The joint pass uses one seed per point and wide uniform ranges, so it shows where conclusions break, not how likely that is.
- Battery degradation, CC/CV charge taper, intra-night battery reuse, water use, wash damage and monetary tariffs are not modelled. The kWh objective counts charger energy at the same value as export. The synthetic price affects only the price policy.
- Radiometric appearance, haze β and the CEC module parameters feed the camera, SLAM and string-level benchmarks, not this scheduler, so they were not swept. Bypass-diode mismatch from the benchmark report (lower-edge banding up to about 5× electrical loss) is outside this row-level energy model and could raise the value of washing substantially.
- The "best policy" regret uses the per-seed best of 10 policies, which slightly favours "best".
