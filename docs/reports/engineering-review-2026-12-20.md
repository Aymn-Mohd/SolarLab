# SolarLab and SolarFusion-MM engineering review

20 December 2026 · Simulation-only scope · Starting revisions SolarLab `49d5ee4` and SolarFusion-MM `951b0fc`

**Readiness estimate** — SolarLab 90%, SolarFusion-MM 75%, combined simulation study about 80%. These are engineering judgments about readiness for a defensible simulation result. They exclude field calibration and thesis writing. The platform has repeatable power and scheduling experiments. The model needs stronger evidence across layouts and inspection schedules. A closed-loop comparison and a frozen final evaluation are still missing.

## Immediate fixes in this review

| Finding and evidence | Change and verification |
|---|---|
| Fusion calibration used seed 202, included in power training. Historical validation used separate seeds. | SolarFusion-MM `solarfusion/data.py` excludes 202 from power fitting and checks split roles across both branches. It verifies parent IDs, row-day uniqueness, layout and SR alignment. The original validation tables remain historical. |
| Overlapping windows independently dropped the same physical observation. | Draw one mask per scenario, parent, row and calendar day. Test all six shared positions. Report matched-date metrics in addition to all available observations. |
| Unchecked seed strings in the model and an assertion in `tools/power.py` could bypass the holdout guard. | Explicit input rejection before data access, including under optimized Python. The legacy simulator remains an independent baseline. Test layouts 0–4 were never generated, evaluated or inspected. |
| The original GPU wrapper forced 580.178 libraries onto the current 580.196.07 driver. NVML exited 18. | `private.sh` applies the workaround only to the original kernel/library pair. Native GPU, CUDA, NVML and GLX checks passed with the old cache present. No system changes. The legacy mismatch path was not exercised on this host. |
| A missing checksum entry or a charge shifted to another night could escape the replay checks. | `solar/io.py` verifies the inventory, sensor keys, daily gross against no cleaning, action charges and daily net. A regression shifts a charge and recomputes the checksum. |
| RQ3 injected estimator error into the diagnostic oracle. | `v3/rq3.py` now leaves it untouched. The oracle is excluded from rankings. The exact benchmark does not use estimates. The full sensitivity sweep was not rerun. |
| The model CLI defaulted to six epochs while the paper used eight. The paper generator could accept missing training seeds. | Default to eight, require validation seeds 498–507 per camera and verify arm and epoch settings. All 1,652 archived LaTeX macros reproduced. Only the generator commit comment differed in the isolated copy. |

## Urgent before final evaluation

1. **Test sparse inspections explicitly.** On dev layout 100 the first usable patrol was February 14, followed by February 15 and March 2. The revised GRU with the archived YOLO camera flagged four of five rows under +2% gain. Coverage was 0% before the first patrol and 36.8% from then on. Two of five rows flagged with 30% missing data and no gain. Compare three versus eight patrols on the same dev layouts, include late onset, and report time without a current camera estimate. Layout and cadence both differ from validation, so this run cannot isolate the cause.
2. **Rebuild the uncertainty evidence.** Generate independent calibration crops for 216–219 and evaluate layout-level variation. Report empirical coverage and width by patrol age. Row-days from one layout are dependent. Ten initializations do not provide ten independent parks. Preserve the 90% criterion. Freeze protocol, weights, preprocessing, schedule and hashes before the next scored comparison. Keep the sealed test closed.
3. **Measure whether fusion actually pays.** `solar/control.py` uses the Kalman filter, the v3 ensemble or simulated inspection noise. RQ3 perturbs estimates using error magnitudes. Neither runs the SolarFusion-MM tracker on each policy's evolving soiling state. Compare identical weather and budgets with actual causal estimates, model each arm's post-wash observations, and subtract inspection and charging costs. Replaying no-clean images after a wash would invalidate the comparison.
4. **Reconcile deployment copies.** The ZBOX working trees have uncommitted work and different Git histories. Test a clean snapshot before promotion. Do not overwrite either tree. Bundle the weather cache, reference layout, weight provenance and run configuration with the private reproduction kit.

## Verified results

- Across the selected SolarLab suites, 155 passed with one missing reference fixture. That test passed separately after restoring the original fixture. All 18 v3 freeze hashes matched. The dev loop passed 77 engineering checks and six of seven research checks. Original brightness monotonicity failed as expected for light dust. Contrast and coverage passed. Visual checks read archived evidence.
- The independent v1 audit covered 3,006,720 hourly policy-row records. Every usable crop joined to one electrical row-day within 1e-9 SR. Training had 14,544 crops, calibration 7,248, validation 14,568 and development 915. These correspond to 80, 40, 80 and 15 row-days respectively.
- The stored RQ2 table contains 3,300 results across 50 seeds, six cells and 11 policies. Maximum absolute error in gross minus meter minus net was 3.64e-12 kWh. No policy exceeded its applicable bound by 1e-9 kWh. Only the small cell uses an exact optimum.
- All 15 SolarFusion-MM tests passed. The revised development smoke fit 17,100 power row-days, reused the seed-498 eight-epoch YOLO development camera, recalibrated, and scored 570 dry row-days. MAE was 0.209 pp nominal and 1.416 pp with +2% gain. Coverage was 95.4% and 24.6%. This is one development run, not a replacement validation result.
- Archived YOLO validation across ten initializations had 0.395 pp MAE and 89.92% coverage under +2% gain on 1,140 row-days. Restricting all five methods to the same 1,100 dates with a previous camera reading gives ratio 1.903, power 1.898, camera 1.680, naive fusion 1.800 and tracked fusion 0.363 pp. Retain all-day reporting because the matched subset excludes the cold start.
- No new Isaac, ROS, ORB-SLAM3, FAST-LIO2 or VPR benchmark was run. Preserve the corrected 12.5 m FAST-LIO2 result for the 576-module Sand map. The old 0.063 m figure belongs to a different layout. Report the forward-direction cost of two-way VPR alongside reverse recall. Treat the edge-band multiplier as profile-dependent.

## Can wait

A stronger temporal camera baseline, camera cache invalidation by content hash, automated README tables, separate training and inference timing, and additional maps can follow the core evaluation. Before submission check the outstanding bibliography and make the abstract distinguish simulation evidence from field performance.

## Reproduction notes

The isolated review directory on the ZBOX is `~/review-solarlab-EtpMIe`. It contains the code copies, logs, the camera reuse script and development outputs. The original checkouts and data were preserved. Run from that directory with the existing environments.

```bash
L=$HOME/Desktop/SolarLab-72h/SolarLab/.cpu/bin/python
M=$HOME/solarfusion-mm/.venv/bin/python
cd ~/review-solarlab-EtpMIe/solarlab
sha256sum -c v3/freeze.sha256
"$L" -m pytest -q -rs test_sim.py tests v3/test_*.py tools/test_power.py tools/test_regression.py v8/energy/tests v8/farm/tests v88/test_layout.py
"$L" tools/eval_loop.py --stage dev
"$L" -m tools.audit
cd ../solarfusion-mm
"$M" -m pytest -q
flock -n "$HOME/Desktop/SolarLab-72h/SolarLab/.local/gpu.lock" "$M" review_yolo.py --eval dev --out "runs/recheck-$(date +%s)"
```

The Dubai TMY fixture at `data/v8energy/cache/pvgis/dubai_tmy_2005-2023_h1.json` has SHA-256 `bf26ed8e5c0a675e0bc7cd96e1bb559897430e1f4747d6978388d6b47eda60ad`. Prefer the saved file to a fresh weather download. The clean snapshot also needs `data/v8/reference/layout.json`, the archived v1 inputs and the two ignored v3 artifacts in the freeze manifest.
