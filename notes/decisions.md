# Dubai viewer decisions · 2026-12-13 Asia/Dubai

This log compares the shipped releases/full/replay.html with releases/dubai/SolarLab.html. The root SolarLab.html bundled with the project is a different simulator. It is preserved. No changes to sim.py, seed 100 energy records, observations or evaluation splits.

## Same-day reference and loss

The released file already uses date-specific references. Recalculate each with pvlib PVWatts DC from the row’s same-day noon POA and cell temperature and require agreement within 1e-9 W. Original lost is modelled soiling loss, retained as model_lost. For the requested measured gap, lost now equals max(0, AC(clean) − AC(meter)) × 1 h / 1000. The same 6840 W PVWatts inverter and nominal 0.96 efficiency apply. A meter gap can be nonzero at full SR. No change to true energy or policy outcomes.

Retain est_raw from the original eligible measurements, report signed raw error and cap only the display at 100%. March now names the common wash. Rows 1–5 are the inspection targets, row 0 is excluded from these sums. Values below show before → after wherever changed. The CSV retains full precision.

### none · 2027-02-15 noon

|Row|SR %|Raw % = old display|New %|Error pp|Meter W|Clean W old → new|AC kWh old → new|
|---:|---:|---:|---:|---:|---:|---:|---:|
|1|84.06|84.27|84.27|+0.21|4738.17|5678.15 → 5678.15|0.86626 → 0.89998|
|2|83.96|84.32|84.32|+0.37|4760.46|5678.15 → 5678.15|0.87215 → 0.87859|
|3|87.77|87.74|87.74|-0.04|5023.75|5678.15 → 5678.15|0.66424 → 0.62611|
|4|87.97|87.44|87.44|-0.52|5023.12|5678.15 → 5678.15|0.65366 → 0.62671|
|5|93.29|93.80|93.80|+0.51|5364.18|5678.15 → 5678.15|0.36447 → 0.30015|

Sum 3.420777 → 3.331543 kWh AC.

### night · 2027-02-15 noon

|Row|SR %|Raw % = old display|New %|Error pp|Meter W|Clean W old → new|AC kWh old → new|
|---:|---:|---:|---:|---:|---:|---:|---:|
|1|88.47|88.69|88.69|+0.22|4986.66|5678.15 → 5678.15|0.62622 → 0.66166|
|2|88.96|89.35|89.35|+0.39|5044.24|5678.15 → 5678.15|0.59965 → 0.60648|
|3|97.55|97.51|97.51|-0.04|5583.53|5678.15 → 5678.15|0.13267 → 0.09041|
|4|87.97|87.44|87.44|-0.52|5023.12|5678.15 → 5678.15|0.65366 → 0.62671|
|5|98.36|98.90|98.90|+0.54|5655.85|5678.15 → 5678.15|0.08903 → 0.02131|

Sum 2.101233 → 2.006566 kWh AC.

### night · 2027-02-16 noon

|Row|SR %|Raw % = old display|New %|Error pp|Meter W|Clean W old → new|AC kWh old → new|
|---:|---:|---:|---:|---:|---:|---:|---:|
|1|99.82|100.21|100.00|+0.38|5669.05|5687.13 → 5687.13|0.00958 → 0.01727|
|2|88.78|88.80|88.80|+0.02|5062.80|5687.13 → 5687.13|0.61032 → 0.59726|
|3|97.28|98.20|98.20|+0.91|5600.91|5687.13 → 5687.13|0.14764 → 0.08238|
|4|99.91|100.50|100.00|+0.59|5683.50|5687.13 → 5687.13|0.00487 → 0.00347|
|5|98.21|98.49|98.49|+0.28|5528.28|5687.13 → 5687.13|0.09727 → 0.15179|

Sum 0.869675 → 0.852176 kWh AC.

### none (after common wash) · 2027-03-02 noon

|Row|SR %|Raw % = old display|New %|Error pp|Meter W|Clean W old → new|AC kWh old → new|
|---:|---:|---:|---:|---:|---:|---:|---:|
|1|100.00|99.03|99.03|-0.97|5743.00|5798.63 → 5798.63|0.00000 → 0.05311|
|2|100.00|100.27|100.00|+0.27|5731.23|5798.63 → 5798.63|0.00000 → 0.06436|
|3|100.00|98.97|98.97|-1.03|5785.63|5798.63 → 5798.63|0.00000 → 0.01240|
|4|100.00|100.18|100.00|+0.18|5759.34|5798.63 → 5798.63|0.00000 → 0.03751|
|5|100.00|99.32|99.32|-0.68|5746.17|5798.63 → 5798.63|0.00000 → 0.05008|

Sum 0.000000 → 0.217469 kWh AC.

## Clamp log

All negative meter gaps occur on the reference row. There are no clamps in the five inspected rows.

- 2027-02-15T12:00:00+04:00 none row 0, meter 5721.723652 W above clean 5678.154220 W, -0.041613997 → 0 kWh.
- 2027-02-15T12:00:00+04:00 night row 0, meter 5721.723652 W above clean 5678.154220 W, -0.041613997 → 0 kWh.
- 2027-03-02T12:00:00+04:00 none row 0, meter 5874.354798 W above clean 5798.627724 W, -0.072279581 → 0 kWh.

## Next-day policy comparison

Reintegrate all 24 paired hours on 16 February using unnoised model DC through the original inverter. Meter noise does not enter the policy benefit. Costs stay at 50 Wh / 0.90 = 55.556 Wh per row.

- Row 1, SR 0.884731 → 0.998237, AC 5.972651505 → 5.972651505 kWh. Difference from rounded 5.97 is +0.002651505 kWh.
- Row 4, SR 0.879687 → 0.999104, AC 4.507243545 → 4.507243545 kWh. Difference from rounded 4.51 is -0.002756455 kWh.

## Visual changes

Original row-shared opaque dust over 2.5 × loss area overstated dust. For each stable panel ID and fixed texture seed 399780844 use coverage 1.6 × (1 − SR) and opacity 0.345 + 0.5 × (1 − SR) on the covered area. The synthetic mask combines 45% grain, 32% coarse noise and 23% finer variation with a −0.28 × normalized height⁷ bias toward the bottom of the texture. These are display parameters only. SR follows the original Kimber-based accumulation and IEC 61724-1 soiling convention. At row 1 on 15 Feb the mask covers 25.497% at 42.468% opacity. No inversion from texture to SR.

Ground changes from a plain cube to sand with diffuse RGB (0.46, 0.32, 0.18), roughness 0.94 and specular RGB 0.006. A Poly Haven CC0 clear-sky dome replaces grey ambient illumination. An initial 90° X rotation misplaced the sky. The final 180° Z orientation places the suppressed solar hotspot away from the north-facing camera. See assets/README.md. Noon sun at 25.2 N, 55.3 E follows the existing per-date pvlib ephemeris. Same camera and frame 8 in all controls.

- none · 2027-02-15 noon, POA 902.4918 W/m², elevation 51.25775°, azimuth 167.11373°.
- night · 2027-02-15 noon, POA 902.4918 W/m², elevation 51.25775°, azimuth 167.11373°.
- night · 2027-02-16 noon, POA 904.0549 W/m², elevation 51.59753°, azimuth 167.01917°.
- none (after common wash) · 2027-03-02 noon, POA 923.5150 W/m², elevation 56.69636°, azimuth 165.91128°.

## Lab only

Illustrative sensitivity controls leave recorded values unchanged. Hour 0–23 selects the date’s stored clear-sky POA. Sun multiplier 0–1.2 and cloud fraction 0–1 reduce light by 70–90% at full cover from west to east. Temperature 5–55 °C and wind 0–16 m/s feed SAPM open-rack glass/glass (a −3.47, b −0.0594, ΔT 3 °C) and PVWatts DC (570 W per panel, −0.0029/°C). Additive 12-module power assumes no electrical mismatch. No panel meters are simulated.

The lab adds 0–25 pp of dust and 0–60 dry days at the seeded row rate × soil availability (sand 1, silt 1.6, gravel 0.35) × (0.5 + wind/4) × (1 − moisture fraction). A final 0–30 mm rain input above 6 mm resets SR with the baseline 14-day grace rule described for subsequent days. The single snapshot does not advance through future grace days. Maximum loss 30%. These parameters vary one factor for learning, not field calibration. Presets use 7 dry days with silt, 7 m/s wind and a 4 pp pulse, 10 mm wash, or 70% cloud.

## Delivery

Optimized JPEG quality 90 and new renders change embedded HTML from 21524843 to 11289047 bytes. External HTML is 93130 bytes with 8397313 bytes of images. Both use the same 232 JPEGs and comparison PNG.

## 2026-12-13 Dubai · v0.5 work order

Studio gate 9c750b7 passed before v0.5 development. Keep the energy layer. Position the generator and controlled-variation protocol as the contribution. Seeds 100–109 only for development. No MAIN runs or preregistration commit during dev. ROS Humble dependencies were extracted locally to avoid system changes. The first interface build rejected a localhost-only email. Corrected its package metadata and rebuilt.

Ayman superseded the cloud requirement. All compute stays local, including E1a. Target 4 GiB as a conservative RTX 3050 laptop assumption, measure separately on the actual RTX 4070, serialize GPU work and never infer 3050 validation. Use a separate native profile. Preserve full settings within comparisons. No dataset upload or publishing.

After baseline measurements, request exactly one optimization pass with Antigravity Gemini 4 Neon (antigravity / gemini-4-neon) across the simulator, ROS, rendering, export, AI, benchmarks, Studio, tests and maintainability. Inspect orchestrator capabilities first, supply no datasets or secrets, avoid concurrent edits, review and repeat fixed dev measurements. No model substitution if unavailable.

2026-12-13 · Fixed diagnostic status to a single byte as Humble requires. The 7.2-second 1 Hz fixture completed after resuming. The 24 h monitoring profile uses synchronized 10-second snapshots, with Studio integration every second, compressed MCAP and immutable 120-frame chunks. The requested 60× rate is exercised in the pilot. Use 600× for the full day to exercise sustained throughput and 300-second reporting for 168 h. The analytic RGB, lidar and prescribed thermal proxies test the pipeline independently of native RTX. Day and week trials do not establish SLAM sensor rates.

2026-12-13 · At sunset the integer zero emitted by JSON broke Humble's float32 array setter. Cast every numerical channel explicitly. Reproduced with a midnight run, verified raw equivalence, resume from frame 2160 without overwriting earlier chunks. Preserve the interrupted chunk outside the active sequence.

2026-12-14 · All 703 decoded fields/messages and timestamps matched in the recovery comparison. Uninitialised CDR alignment bytes can vary. Keep raw hashes per artifact and separately test semantic equality. Long compressed recordings (day/week) passed readback. Live Studio reached frame 4120 and advanced. ROS model predictors get an explicit sensor allowlist. Isolate failures in a child process, not a security boundary. The 12 E1a dev cells are two intersecting one-factor sweeps. Use 40 poses per cell and 320×240 and 640×480 separately. No threshold was confirmed. Initial E3 smoke detector compared the panel to ground and falsely fired on the negative. Use a central module patch as thermal background, log false positives, retain failed fixture. Both the 1 K detection rule and 10 cm spot are illustrative until standards review.

## 2026-12-14 • ROS capture and inference gates

Only dev farms 100 and 101 for perception, 102 for weather recovery. MAIN remains sealed. The first Gazebo clock check reused queued scans (3–4 unique out of 40). Exclude data/v5/gazebo. In gazebo-sync clear the queue on each successful pose service, take at least three subsequent nonempty scans and require 40 different clouds per traversal. Empty first clouds in isolated worlds require waiting for a populated scan. Use independent localhost CPU Gazebo domains for geometry shards. Range noise is applied after capture. Keep KISS-ICP deskew off for instantaneous rays. The navigation fixture first omitted tilt, then received empty costmaps. Supply 25 degrees and explicitly admit obstacle returns to 2 m, publish full maps. Check occupancy in addition to goal completion. Negative controls exposed background contrast in IR. Compare with panel centre and retain a provisional 1 K threshold pending Kripa. The twin and E2 images are analytic proxies. Only E1a here uses RTX. Do not pool profile results.

Resumed weather run and uninterrupted control agree field-for-field and in simulation time over 703 messages. Different CDR padding between processes makes a byte comparison across regenerated runs inappropriate. Require exact saved CDR hashes within each capture and decoded equivalence between captures. Wait for replay exit before teardown. Independent subscribers check 19 topics, clock, approximate RGB/depth/instance sync, robot description and model predictions. Use a sorted timestamp search to keep TUM association memory linear.

2026-12-14 • Live and replay ROS launch passed, as did explicit pause, resume and checkpointed reset. Preserve the prior run and create a sibling for reset. Record source timestamp gaps separately from incomplete model joins. KISS-ICP on raw sparse 0.25 m steps estimates almost no motion on reference 100-018. Keep the failure and compare separate wheel and EKF odometry. Compact RTX quality and resource results are development measurements on the 4070 only. Fixed CPU twin, offline ratio, flow and Studio export timings are in runs/v3/v5-perf.log. Functional baseline now recorded for the requested optimization pass.

2026-12-14 • Release checklist. Include only seed-100 pilot samples, E1a input poses for dev 100/101 and the derived CC0 sky. Exclude third-party runtimes and trained weights. Preserve SHA-256 lists, independent installation evidence, decoded equivalence and paired timing. Adjacent snapshots verify direction of cloud, fault and dust effects. Recheck outside Git discovery because the initial clean installation ran under the project directory. The separate requested Gemini 4 Neon pass was initiated after the four benchmark commands and performance baseline. The fixed RTX control uses the same compact 40 frames from seed 100.

2026-12-14 • Release packaging regression. The first clean environment inherited Git metadata from the parent checkout. A rerun with GIT_CEILING_DIRECTORIES set failed on git rev-parse. The packager now embeds SOURCE_COMMIT and reads it for archive provenance. The isolated archive test passed, including 380 messages on dev 105, raw exports, replay and all four sample scores matching the frozen originals exactly aside from timing. The monitor was stopped after verification so port 8765 can be used by the next researcher.

2026-12-14 • Reviewed Antigravity Gemini 4 Neon efficiency changes against 0787487. The requested model was gemini-4-neon. The provider reported gemini-4-neon-high. Preserve the existing RTX renderer and engineering tolerances. The proposed row-array CSV implementation regressed 144,800-record export RSS twice, reaching 368,684 and 364,188 KiB. Encode at 65,536 characters per block, releasing intermediate strings. The resulting ZIP is identical, with 173,304 KiB peak versus 230,344 KiB for baseline. Use one writer path for buffered and direct logging and explicit resource cleanup on benchmark errors. Read SOURCE_COMMIT directly for private archives. Re-score both profiles and every dev noise repeat, check prediction values and non-timing metrics, and keep prior frozen releases unchanged.

2026-12-14 • Accepted 73f1ba5 after three alternating paired comparisons. Median twin wall time 6.33 to 5.67 s and ratio evaluation 0.91 to 0.74 s. Studio CLI 0.09 s in both, with a small RSS increase at default size. All 22,160 original predictions and 468 non-timing sequence results matched. Identical resolved masks and TUM depth, mean absolute RGB difference 1.048 and maximum 99 across 40 repeated RTX frames. No renderer change or speedup claim. Freeze hashes and earlier package verified. Optimized package and evidence are in releases/v0.5-dev-opt1. Deployment, browser controls, ROS integration and recovery passed. No automatic restart.

2026-12-14 • Added a standalone six-view recorded results page with timestamp and hash checks. Use measured IR contrast and frame-level predictions without inferred localization. Keep the lidar tracking failure and the separate Nav2 control trial distinct. Verified offline interactions at 1210 and 390 px. Raw data, study definitions and prior releases are unchanged.
