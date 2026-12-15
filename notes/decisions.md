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

## 2026-12-14 Dubai • v0.6 development
Preserve Opt1 and its archives. Only synthetic dev 100–109, pilots 100/101. No MAIN. Local 4070 only, 4 GiB 3050 is a design budget only. Keep Classic for E1b because the recorded scan generator and timing use Classic ray sensors. Fortress would change sampling and invalidate a paired diagnosis. No migration without a new versioned control. Keep the existing plant law for legacy comparability, test pvlib separately. Keep flat terrain as the reference. Optional metric terrain and coupled glass/weather are separate interventions. Check sensor frames, mounting, contact, source tags, travel costs, paired images and energy before claiming readiness.

### 2026-12-14 Dubai • development acceptance
* E1a uses all 480 original trials, one process per repeat, 20 ms matching, 0.90 minimum tracked fraction. No valid reference survived, so no relative ATE. Keep historical flow as baseline only. The nominal 180° label overstates alignment. Use actual azimuth and closest specular angle on visible glass, separately for each pose. Retain 270° as the specified reference. Native 20 Hz straight-line follow-up is a diagnostic, not a replacement. The compact edge-of-farm 20 Hz follow-up failed to initialize. Upstream ORB needs C++14 for Pangolin, and g2o needs the same language standard to avoid an allocator crash in HyperGraph::clear. We did not change the estimator.
* E1b Classic 100-018 has 40 unique instantaneous scans in lidar FLU metres, 0.625 s apart. No firing times exist, so deskew is disabled. Ground is 46.33% of returns. With a 0.1 m radius, 92.71% of all returns match at zero displacement and only 62.36% with the correct 0.25 m translation. With the support band alone the corresponding shares are 0% and 95.60%. Repeated horizontal surfaces create a false stationary solution. A 0.1/0.4 m voxel, 2.5–15 m range or 0.01 m motion threshold alone all give under 0.012 m forward. Keep 0.2 m voxel and 35 m maximum and select −0.55 < local z < −0.14 m before registration. Same geometry, same scans, no reference poses used for estimation. Original reported 0.0102 m was endpoint x, accumulated path 0.138 m. Filtered endpoint 9.751 m with −0.632 m vertical drift, path 9.788 m. Reject dev relative metrics if reference tracking is under 90% or path ratio outside 0.5–1.5. This is a sanity guard, not MAIN preregistration. Do not generalize this level-site height filter to uneven terrain.
* FAST-LIO2 uses a separate analytic spinning sensor, flat 6 m pitch, 0.65 m lidar, 0.20 m IMU, 0.45 m extrinsic, 12 rings, 20 Hz with true per-column seconds and 200 Hz IMU. Match 9.75 m travel but use a startup pause and acceleration ramps. No lidar-only comparisons against an invalid reference. Use the native ROS 2 implementation with the Livox message definitions only, system pcl_conversions and tf2_ros, no driver install.
* E2 uses upstream pretrained image descriptors and shared exact top-1 cosine retrieval, identical forward poses with +0.25 m north query offset, 5 pitches × 2 cabinet states × 2 seeds. Only the thumbnail baseline uses squared pixel distance. The five corridors are balanced. VPR weights are kept private and excluded from distribution. No attribution of learned performance to analytic colour proxies.
* E3 uses thermal-only panel segmentation against the border temperature, eroded interiors, median of an paired normal-state frame from the same setting as calibration, connected area ≥3 pixels and provisional ΔT >1 K. At least 100 interior pixels, max under 150°C and POA ≥600 W/m² are synthetic engineering gates. Keep 400 W/m² trials separately flagged. Negative controls double as normal calibration, which favours low false alarm rates. Kripa review is pending. No compliance inference.
* The reference script calls pvlib.soiling.kimber directly. The legacy interactive law uses calendar-day >6 mm resets and 14 days of grace plus seeded row multipliers, wind, surface availability and moisture. pvlib uses a rolling 24 h sum. The opt-in surface extension uses progressive rain wash and persistent residue instead of a hard reset. SR is a dimensionless soiling ratio following IEC 61724-1 terminology. Wet film affects the paired clean and dirty references equally. Atmospheric attenuation is separate. Do not infer deposited mass from colour or SR.
* Terrain is a height field, not a dynamics solver. Gravity work uses 35 kg and 70% uphill efficiency, zero regeneration. Keep the legacy flat 85 W driving total. Export sample geometry separately. No external data uploads, no sealed seeds, no MAIN decision. Old v1 renderer freeze predates d0a4a84. Keep that commit's exact tools/render.py untouched and run v6/render.py for new USD geometry.
* One-hour high-rate timing exposed ±128 ns of period error from floating-point epoch multiplication despite zero lost ticks. Retain that original capture for cost evidence. New high-rate runs convert integer milliseconds before multiplication. v6/ticks.sh verifies exact intervals at 10, 20, 50 and 100 Hz and fractional end times. A partial final GNSS/electrical interval has no synthetic closing observation. Package camera-ms after repeating the camera audit and live/offline equivalence.
* Native 20 Hz diagnostic from x=8 to x=12 follows the first straight portion of the original reference. The rate, distance and absence of turns change together. No causal rate claim. ORB dense and sparse results remain separate. Three timing pairs alternate v0.5 unoptimized 0787487 and Opt1 d0a4a84 order, under concurrent research workloads. Only report consistent directions for twin and ratio inference.

## 2026-12-14 Dubai • v0.7-dev diagnosis before capture
Baseline 232b296. Verified v0.6 checksums. Seed 100 reference RGB-D repeat 0 enters tracking on frame 0, loses local map by frame 4, resets, and has multiple no-pose spans around the headland. Mono never initialises on compact. Independent OpenCV ORB probes at FAST 7 found 723 compact keypoints at start, 384 at the east turn (frame 19), 714 after return (39). Native gave 1000, 960 and 1000. Far/sky fraction rose from 58% to 71%, with no >250 grayscale clipping at those samples. Feature count alone does not explain the loss. Repeated cells, 0.5 m jumps at 1.25 s, loss of glass overlap and headland views are candidate causes. The 20 Hz straight diagnostic and failed western start confound route and rate. Preserve these failures. Change only spacing, starting point and protocol lighting in the first dense trials. Use 2° maximum mirror-ray separation on visible front glass for alignment. No visible glass or an unreachable elevation is not aligned. A visible highlight must be independently measured. Keep dev 100–109, local only, no MAIN or licence choice.

2026-12-14 • Before dense highlight scoring, require ≥16 visible front-glass pixels within 2° of reflection, plus ≥16 pixels at 4–8° in the same frame. Test whether core minus annulus grayscale intensity exceeds the identical off-control pixel contrast by ≥10/255. This exploratory image test is separate from the geometry test. Record pair contrasts for every eligible pose, with no exposure changes. No glare claim solely from azimuth.

2026-12-14 • New Studio and twin runs default to the pvlib 0.16.1 Kimber rolling 24 h rule (>6 mm, 14 d grace, loss capped at 0.30). SR follows IEC 61724-1. Retain seeded row multipliers, soil, wind and moisture as explicit rate assumptions. Reference row stays clean. A dust pulse during Kimber grace clears on next advance. Named legacy reproduces calendar-day v0.6, including old Studio experiments and clock resumes. A freshly supplied unversioned twin config uses Kimber unless legacy is specified. Coupled surface mode takes precedence, kept separate. Parity, 600 s, 48 h and 20 d comparisons under data/v7/kimber.
Keep Gazebo Classic for old runs. Matched 10 Hz analytic firing times with 200 Hz IMU in E1b because Classic captures lacked per-return timing. No new Gazebo data claimed. Keep posts band as a level-site sensitivity. E3 uses independent noise and thermal offsets per scene, leave-one-out neighboring module medians, +1 K and ≥3 connected pixels pending Kripa review. Fixed RViz 28315–34715 cK (10–74 °C).
E1a queue holds a single lock across serial Kit processes to avoid a helper inheriting it between runs. Each sequence is shared by ten trials. An early replay in data/v7/replay retained old nominal duration and projected Wh in two metadata fields. Preserve that interrupted output separately. Corrected data/v7/route uses 275.25 s and 6.499 Wh (85 W), exact step timestamps. Native and compact are separate. 20 fps YAML, 1000 features and FAST 20/7. Dev sensitivity only on failing seed-100 references, 1600 and 12/5.

2026-12-14 15:41 • A compact seed-100 35° off frame at index 4383 matched its predecessor exactly. Capture stopped before commit. On restart verify against the last saved image, reacquire at the same pose up to three times with four subframes and stop if still identical. Preserve the original log and all completed samples.

2026-12-14 16:20 Dubai • Ayman lifted the pause with no timed stop. Resume v0.7 on ZBOX from 15 dense sequences plus 3664 frames, 100 base trials and two sensitivity scores, both audited replays. Preserve working windowed URDF changes in studio/isaac-gui.sh and v7/gui.py. Complete 48 sequences, 480 base outcomes including failures, report, regression, package and verify private Mac handoff before starting v0.8. Negative science is reportable. No MAIN, only dev 100–109, local compute and serial GPU. After that gate announce handoff and read /Users/aymnmohd/Downloads/SolarLab-v0.8-plan/{SolarLab-v0.8-build.md,SolarLab-MarsLab-review.md,PV-integration.md,Isaac-GUI/README.md}. Astra leads camera/GT, physics, Isaac, integration and release. Then delegate bounded CPU terrain, assets and tile cache to claudeAgent claude-opus-5-5. PV stays switchable, lifecycle optional. Preserve separate versions.

2026-12-14 16:33 • Before worker launch, retry, phase change or delegation check runs/usage-hold/PAUSED. If present or Astra usage is exhausted, stop SolarLab work, preserve checkpoints and require explicit resume. No fallback or automatic resumption. Later delegates must obey the same hold. Quota monitoring is independent on the Mac.

2026-12-14 16:33 • Mac /Users/aymnmohd/.t3/projects/solarlab/.usage-hold/TRIGGERED also stops all work. Claude must check both markers before edits and between steps. Disarm the existing watcher with .usage-hold/DISARM only after both releases are fully delivered.
2026-12-14 17:17 • Superseding order. v0.7 campaign deferred at runs/v7/DEFERRED.txt, frozen 223850d. Start v0.8 immediately, with no dense rendering or SLAM until software and other checks complete. Then short pilots before full workloads, distinct profile roots and metrics. Preserve both usage stop markers.

2026-12-14 18:12 Dubai • Explicit resume after usage reset, archived prior hold markers and rearmed existing watcher. v0.7 stays deferred. v0.8 compares full vs tiled short-range observations, preserves continuous north inspection, separates nav, side and thermal frames. Independent Opus farm controls are integrated via cache.objects after synchronous update. Preserve failures in runs/v3/v8-contact1.log (triangle material warnings) and contact2 (unstable oversized boxes including a downhill fall). Use contact3 local tangent patches and retain separate replay and physics labels. The measured contact profile is wider than the visual URDF. No new windowed launch. Keep optional PV model out of baseline. All dev data stays local.
2026-12-14 18:17 • v0.8-dev private handoff passed on both machines. Eight v8 turn pilot failures retained. No full v8 sweep. Frozen v7 code verified unchanged against 223850d. Short compact 101-09 smoke passed, resume grid5/slam5/spec5 separately. Usage gate remains armed.
2026-12-14 18:58 Dubai • Resumed after user lifted usage hold. Independent v0.8 dust extension, single weighted trajectory engine at 30 Hz shared by browser and Isaac exporter. Added Earth-relative beam attenuation only, no Kimber or Mars layers on top. Optional Golombek area bins with no wheel contact. See v8/dust/README.md and data/v8dust/{checks,tests}.json. Corrected Kit texture persistence on wash via clean rebind and discarded cut. Corrected Studio fast-forward energy overshoot at last particle from tick 1955 to 1947. Offline QA, headless UI and isolated installation passed. Local release v0.8-dust-dev copied and SHA256 verified on Mac. Frozen v7 resumes from 27/48, 270/480 after this handoff under unchanged 223850d code. No v8 scale-up or shared metrics.
2026-12-14 19:05 Dubai • Explicit new stop is 0.8.5. Plan files /Users/aymnmohd/Downloads/SolarLab-v0.8-plan/{SolarLab-v0.8-build.md,PV-integration.md}. 0.8.1 = verified d52b1fb and separate v0.8-dust-dev archive. 0.8.2 fixed turn controls. 0.8.3 RTX residency with rover contact. 0.8.4 Claude Opus 5.5 assigned CPU adapters under v8/energy only. 0.8.5 Astra integration, E1–E3 checks, paired performance, QA and private releases. GPU held by v7-grid6, with v7-slam6 and v7-spec6, use runs/v7/frozen-release.sh after completion. Quota guards stay on until both handoffs. No hardware or v0.9.
2026-12-14 19:14 Dubai • Resume ledger v85/STATUS.md. Both original turn pilots had zero median entry keypoints on forward view. Controlled pilot only. USD loaded 25/201/501 tiles by site and verified membership across 46 samples. First CPU issue fixed by casting GetLoadSet to set. E1b four fresh analytic runs, E3 exact boxes retained. E3 early slower optimization retained as data/v85/ir/attempt1.json. Ground truth excluded from ORB observation directory. Dynamic traces and RTX comparisons wait for frozen v7 GPU release.
2026-12-14 19:38 Dubai • Opus delivered v0.8.4 in 96cb2e2. Kept weather cache private. Extracted a strict observation-only policy function. Tests reject truth fields, and the paired-day cases and decisions exactly reproduce seeds 100–101. 22 tests passed. SolarLab projected the seed-100 settled map onto 72-cell CEC modules as an optional different component profile. With shared full catalogue shadow rays the probe had 360 shaded cells at 7 degrees and none at noon. Max uniform module power deviation vs isolated NREL PySAM 8.0.0 across six conditions was 0.02454%. No partial-shade validation implied. Results in data/v85/energy.json, review-{100,101}.json. No raw weather redistribution.
2026-12-14 20:55 Dubai • Frozen 223850d profile passed integrity and private v0.7-dev handoff, 480 baseline records with 9 total timeouts. Separate v0.8.5-dev source f5daf3e. Completed 32 ORB turn trials, four lidar cases, 16 retrieval arms and thermal controls. Six matched RTX comparisons passed, including flat restart. Dynamic ROS and clean extraction passed. See v85/REPORT.md and releases/v0.8.5-dev. No automatic follow-on work.
2026-12-14 23:55 Dubai • 0.8.6 independent textured ground. v86/test3/side-effects in data retains the importer test. Isaac appended definitions to the end of the old flat stage. Restored its original byte prefix exactly after confirming it matched a freshly baked site.usda. Explicit URDF dest_path with /solarlab and private copies used thereafter. Both headless GUI checks passed, unresolved empty sensor visual warnings expected. Textured nav RGB-D 85.80% / 85.49% versus plain 41.19% / 41.81%, no strict passes. Unchanged colliders and dev seeds only. Next ordered scope 0.8.7 A and B, 0.8.8 four mandatory presets, then 0.8.7 C/D subject to gates. Review /Users/aymnmohd/Downloads/SolarLab-v0.8.5-optimisation-review.md. Keep quota guards through all jobs.

2026-12-15 00:02 Dubai • v0.8.7 A follows the verified v0.8.6 handoff. Cross-check v87-cross1 passed both seeds and terrains. A9 IMU vectorization rejected at t=10.86 s and reverted. v87/CHANGES.md records evidence. A energy and farm are separate CPU work. Finish A before B, then four complete v0.8.8 presets (Dubai, tracker, European rolling 2P, elevated crops) before C and gated D. Preserve earlier profiles and both quota guards.
2026-12-15 00:22 Dubai • Phase A accepted exact items and reverted failures. B1–B7 passed. Begin v0.8.8 four required profiles in separate outputs, defer C/D. See v87/CHANGES.md and v87/energyfarm/CHANGES.md.

2026-12-15 00:34 Dubai • 0.8.7-AB local Mac copy verified, 5 SHA entries. 0.8.8-dev-preview copied to Mac, 7 entries verified. These are interim artifacts. Retain data/v88/preflight and pipeline1 (original Dubai smoke only, 201/201 tracked, 7/9 BoQ, 160 video frames, peak 2566 MiB). No pooling with new parks. Web3 offline QA used a live 570 W dust proxy. Headless GUI check logged STAGE_READY. No visible window requested. Use approved four-site layouts from Opus after completion. For each fresh layout directory, prepare via bash v3/launch UNIQUE bash v88/prepare.sh data/v88/layout/KEY data/v88/parks/KEY then run v88/run.sh TAG data/v88/parks/KEY data/v88/rtx/KEY --pilot 201 plus --video for seed 100. One GPU process, check both holds before each launch. Inspect actual layout schema before launch. Web via v88/web.sh then v88/release.py. No optional parks until all four pass. Phase C and gated D remain pending.

2026-12-15 00:37 Dubai • Four mature seed 100 layouts passed Studio QA v88-four. Tracker100 ORB 201/201 and BoQ 9/9. Canonical paths are data/v88/verified/{preset}-100-mature symlinks to parks and parks2 (agrisolar required 4254 ticks). v88-more creates seed 101 parks and extra growth layouts under data/v88/integration/more. Verify logs and sha match final Opus source before continuing. GPU names v88-tracker100, v88-agri100, v88-du100, v88-eu100 use data/v88/rtx/KEY. Check exit files before retry. Preserve any incomplete directories. No automatic retries. Next link seed101 ready parks under verified, build all growth Studio, verify captures then v88/release.py. C/D pending.
00:41 Dubai • Opus completed ede2e2e. Tracker100 only integration discrepancy (fence margin changed by 0.2m). Do not mix tracker100 preliminary. v88-tfix builds authoritative data/v88/parks2/tracker-100-mature. Need new verified2 symlink collection with that fix, new tracker100 capture, new web bundle. Check v88-growth, v88-layout-final and v88-{agri,du,tracker,eu}101 logs. Preserve all previous data.

2026-12-15 04:51 Dubai • Standing instruction from Ayman supersedes manual-only resume. Stop on usage limit and resume automatically when the monitor verifies reset and clears the holds. No v0.9 work. Corrected B reports in 656c7cb. v0.8.8-dev handoff verified on Mac, 138 hashes, final tracker margin rerun in rtx2, all four desktop paths passed headless readiness. Proceed with opt-in Phase C isolated work. Defer D until its checks pass.

2026-12-15 Dubai • Standing instruction after usage reset is automatic continuation once both usage markers clear. An explicit user stop takes precedence. Preserve previous releases. 0.8.6 and four required 0.8.8 parks delivered separately. Corrected historical documentation and E2 tables in 656c7cb. No MAIN or 0.9 work.
2026-12-15 Dubai • 0.8.7 C and D acceptance recorded in v87/CHANGES.md. Exclude changed batch-32 retrieval and lower-contrast atlas from matched comparisons. Prefer reused batch four and fast PNG. Thick planar boxes passed contact checks after thin boxes failed. Guarded refactors verified on image, ROS, energy, geometry, motion and thermal fixtures. First fresh install exposed the missing local weather fixture. clean2 passed on 239fda0 with 64 Python and 18 Node tests. Keep raw weather and weights local.

### 2026-12-15 · Private Maps RC1

Ayman requested the three-map shipping candidate and individual electrical records for every European row and module. This supersedes the previous read-only audit. Other experiments and auto-resume remain paused. Preserved prior source in runs/maps/rc/before.tgz and kept v6, earlier archives and releases/maps-dev intact. Use data/maps/rc1, maps/README.md and releases/SolarLab-Maps-RC1. Only seed 100, no preregistration.

Use frame-derived module poses, 20 mm gaps, stable IDs, per-module shading and power with row sums. UI row numbers are one-based and data IDs zero-based. The previous table proxy is excluded. A 24-hour export freezes deposits and weather. Studio, sensor and native state share the calculator. Launcher motion is prescribed, contact tests separate. Full European patrol 4460.9/4461.7 m within the 1 m stop rule, 0/39962 samples outside padded clearance, previous 79/41360. A longitudinal under-table probe passed under the structure. Five obstructed approaches stopped. Sand and agri each tested one lane and fence. The three-map RTX smoke verified 18 paired RGB-D frames. Three recordings passed 1188 CDR comparisons.

A repeated-beam point matcher drifted, strict rejection suppressed every update. Retained regularized local point-to-plane ICP for visualization with its negative comparison against assisted odometry. The agrisolar 6 m range truncated the high canopy, so the analytic cameras there use 12 m and a 55 degree inspection tilt. Three thermal false regions on 324 negatives. No field claims or redistribution decision. See runs/maps/rc, runs/v3/maps-*.log and release evidence. Historical failures are kept.

---

## v0.9 Phase A: bug hunt (dev seed 100) (2026-12-15)
Status: EXPLORATORY (dev seed 100 only; sealed test seeds 0 to 4 untouched)

All nine items (B1 to B9) from the v0.9 specification were investigated on dev seed 100 before freezing any pipeline parameters or touching sealed seeds.

### B1: Agrisolar sun geometry
- Verdict: PIPELINE BUG.
- Evidence: In `data/maps/rc2/inputs.json`, Sand (Dubai, 25.20 N, 55.30 E, Asia/Dubai) used `2027-03-20` (noon elevation 63.81 deg) and Europe (Freiburg, 47.99 N, 7.84 E, Europe/Berlin) used `2027-03-20` (noon elevation 41.24 deg), whereas Agrisolar (47.85 N, 9.18 E, Europe/Berlin) used `2027-06-21` (summer solstice, noon elevation 60.32 deg, max 65.09 deg), artificially inflating daily DC to 776.2 kWh and specific yield to 7.06 kWh/kWp.
- Fix: Added `maps/equinox_sky.py` computing unified pvlib Ineichen clear-sky tables for one shared date (`2027-03-20`) and true site coordinates (Dubai 25.20 N 55.27 E, Freiburg 47.99 N 7.84 E, Lake Constance 47.60 N 9.40 E). Updated `maps/paper_energy_weather.mjs`, `maps/agri_v2.py`, `v88/configs/agrisolar.json`, and `maps/paper_energy_electrical.py`. Recomputed Lake Constance noon elevation is 41.82 deg, daily DC is 535.70 kWh, and specific yield is 4.87 kWh/kWp (consistent with Freiburg 5.01 kWh/kWp). Commit: `af83c78`.

### B2: Seasonal ROI monotonicity
- Verdict: PIPELINE BUG (plus documented REAL EFFECT of fixed-interval saturation).
- Evidence: Two separate causes were found. First, in v0.8.5 (`9d6425e`), `edge_from_soiling` redistributed dust across an extra cell row when `n = ceil(s * r / 0.6)` stepped from 1 to 2, causing DC power to jump upward as soiling increased (PIPELINE BUG). Second, even after replacing `edge_from_soiling` with `edge_from_soiling_monotone` (`tau_min = 0.40`), comparing fixed 15-day biweekly washing against 30-day washing measures a second difference on a saturating curve (bottom cell row saturates at optical loss 0.05 on `full72` and 0.025 on `half144`), so high-soiling Sand (0.45 %/day) already saturated during the 15-day interval and showed smaller incremental 15d vs 30d gain than Europe (0.18 %/day).
- Fix: Replaced 4-day solstice/equinox quadrature in `maps/paper_energy_electrical.py` with direct hour-by-hour cell-resolved I-V solves across all 8,760 PVGIS TMY hours on a daily SR grid of step 0.005 (finer than 0.01), computing annual recoverable AC energy (clean minus 30-day uncleaned accumulation cycle). Verified strict monotonicity with unit tests in `tests/test_v09_energy.py` (`full72` edge_deposit: Europe 1,287.6 < Agrisolar 1,668.9 < Sand 3,833.7 kWh; `half144` edge_deposit: Europe 1,113.2 < Agrisolar 1,250.5 < Sand 2,361.4 kWh). Commit: `1007520`.

### B3: Agrisolar daily DC mismatch between map run and crop-stage run
- Verdict: PIPELINE BUG.
- Evidence: `maps/paper_energy_weather.mjs` computed map daily DC via `day(l, mDay)` in `maps/model.mjs` (776.2 kWh in RC2; 349.3 kWh in v0.8.5), while the crop-stage loop read precomputed Python PVWatts `l.meta.daily_dc_kwh` (817.2 kWh in RC2; 371.6 kWh in v0.8.5).
- Fix: Extracted a single `computeDailyEnergy` code path in `maps/paper_energy_weather.mjs` used by both loops and added a hard assertion `rel_diff < 1e-6` (`b3_rel_diff = 0.0`) plus a unit test in `tests/test_v09_energy.py`. Commit: `af83c78`.

### B4: FAST-LIO2 processed scans vs reported 100 % tracked
- Verdict: PIPELINE BUG.
- Evidence: `maps/paper_tables.py` hardcoded `tracked_pct = 100.0%` for FAST-LIO2 and did not report `processed_pct`. Forensic inspection of `clouds.bin` vs `done.json` and `.local/v6/fast/src/laserMapping.cpp` showed two issues: (1) `done.json` logged total simulation steps (`2048 / 3787 / 4717`) rather than non-empty published scans (`1961 / 3671 / 4537`), because 3.2 to 4.4 % of Isaac Sim RTX ticks returned 0 points within the 8-tick poll; FAST-LIO2 actually processed 99.80 to 99.91 % of published scans (skipping only 3 to 4 initial IMU-init warmup scans); (2) `fastlio_mapping` subscribes with `SensorDataQoS` (depth 5) and `/imu/data` (depth 10), risking drops under unpaced 20-message IMU bursts.
- Fix: Paced IMU publishing (5-sample sub-batches) and added synchronized pose-advance wait in `maps/live_slam.py` and `maps/replay_fastlio.py` (verified 1957/1961 = 99.80 % processed, 0.0638 m ATE on Sand). Separated `processed_pct` and `tracked_pct` as distinct columns in `maps/paper_eval_slam.py` and `results/v09/slam_runs.csv`. Commit: `f2ddcaa`.

### B5: Europe corridor count inconsistency
- Verdict: PIPELINE BUG.
- Evidence: `maps/paper_tables.py` hardcoded "3-corridor loop + southern gate return" while the scene table reported 4 corridors. `maps/routes.py` defines 4 traversed corridors on Europe (`corridor_ids = [0, 1, 2, 3]`, lengths 3.8, 54.1, 54.7, 54.7 m: 1 short southern gate lane + 3 panel corridors; empirical chance WRR = 68.11 %).
- Fix: Added canonical `Route.corridor_summary()` in `maps/routes.py` as the single source of truth for corridor counts and empirical chance WRR across all tables, figures, and summaries. Commit: `fa02bca`.

### B6: Hand-written payback text ("< 15 minutes")
- Verdict: PIPELINE BUG.
- Evidence: `docs/paper/SOLARLAB_BENCHMARK_REPORT.md` contained hand-written prose "< 15 minutes of sun".
- Fix: Generated `payback_sun_minutes` directly from daily AC gain and equinox daylight hours in `maps/paper_energy_electrical.py`, verified by unit test in `tests/test_v09_energy.py`, and emitted via `numbers.tex` macros only. Commit: `1007520`.

### B7: KISS-ICP high drift (4.9 to 17.9 %)
- Verdict: REAL EFFECT (partially amplified by PIPELINE BUG in stride=5 subsampling).
- Evidence: Dev-seed sweep on `runs/paper_v085/slam/{sand,agri,europe}_clean/clouds.bin`:
  - Old (`stride=5` 2 Hz, `voxel_size=0.8`, `min_motion_th=0.05`): Sand 4.939 m (4.87 %), Agri 1.013 m (0.54 %), Europe 42.095 m (17.92 %).
  - `stride=1` (10 Hz), `voxel_size=1.0`, default adaptive threshold: Sand 9.480 m (9.35 %), Agri 1.019 m (0.54 %), Europe 25.079 m (10.68 %).
  - `stride=1` (10 Hz), `voxel_size=0.5`, default adaptive threshold: Sand 4.267 m (4.21 %), Agri 1.064 m (0.56 %), Europe 22.531 m (9.59 %).
- Fix: Selected best dev-seed config (`stride=1` 10 Hz, `voxel_size=0.5`, default adaptive threshold) and replaced `np.linspace` timestamps with exact reconstructed scan timestamps (`reconstruct_scan_steps`). Even at 10 Hz `voxel_size=0.5`, pure LiDAR-only KISS-ICP still drifts 4.21 % on Sand and 9.59 % on Europe due to geometric corridor degeneracy without IMU fusion (REAL EFFECT). Will freeze this config in `configs/v09_frozen.yaml`.

### B8: ORB-SLAM3 RGB-D 6.7 to 21.3 m ATE at 95 to 100 % tracked
- Verdict: REAL EFFECT (perceptual aliasing false loop closures) plus PIPELINE BUG (`uint16` depth overflow above 13.107 m).
- Evidence: Checked `DepthMapFactor = 5000`, intrinsics (`fx=fy=384, cx=319.5, cy=239.5`), TUM timestamps, and camera optical frame (`cam_usd @ flip`) against the FAST-LIO2 LiDAR map across 12 rendered overlays (`results/v09/overlays/b8_depth_lidar_12_overlays.png`): GT-pose depth back-projection aligns to 0.157 m (Sand, 97.1 % < 0.25 m), 0.117 m (Agri, 90.2 % < 0.25 m), and 0.088 m (Europe, 98.3 % < 0.25 m). Over the first 100 frames (~5 m straight corridor), ORB-SLAM3 RGB-D achieves 0.005 to 0.007 m SE(3) ATE (scale 0.998 to 1.003). Full-route ATE spikes to 6.7 to 21.3 m because DBoW2 triggers false loop closures across repetitive solar corridors (`*Loop detected` in `tracker.log` producing 12.2 m jump = 2x row pitch on Sand and 39.9 m jump on Agri) and creates 7 disconnected Atlas maps on Europe. Separately, `maps/live_slam.py` line 580 cast `5000.0 * dep` with `dep < 25.0` directly to `uint16`, wrapping pixels in `[13.107, 25.0) m` modulo 65536 (0.19 to 0.70 % of pixels in `(0, 0.5 m)`).
- Fix: Capped valid depth to `< 13.0 m` with `np.clip(..., 0, 65535)` in `maps/live_slam.py` (`f2ddcaa`). Kept full-trajectory SE(3) scoring honest so false loop closures and Atlas fragmentation remain reflected in ATE.

### B9: Wheel+gyro odometry 7.8 % drift on Europe
- Verdict: PIPELINE BUG.
- Evidence: In v0.8.5 (`9d6425e`), `maps/live_slam.py` integrated only a single gyro sample per 0.1 s step (`gyr * 0.1 s` at `k=19`), producing 18.3705 m (7.822 %) ATE on Europe's sloped turns (Sand 0.1172 m / 0.116 %, Agri 0.3018 m / 0.160 %). Testing 200 Hz integration on Europe: body-z-only flat 2D = 0.1107 m (0.047 %), gravity-aligned yaw 2D = 0.1281 m (0.055 %), full 3D SO(3) 200 Hz = 0.0596 m (0.025 %). Note: kinematic replay uses zero-mean white noise without wheel slip or gyro bias, so this idealized odometry baseline is lower-bound and must be interpreted with that caveat.
- Fix: Retained 200 Hz full 3D SO(3) integration in `maps/live_slam.py` and `maps/replay_fastlio.py`, reporting both old buggy 10 Hz (7.82 %) and fixed 200 Hz (0.025 %) in `DEV_DIFF.md`.

### Calibration check (Section 5.4)
- Status: CALIBRATION BLOCKED: no real data (`data/real/` absent). Built and unit-tested `maps/calibrate_real.py` on synthetic fixtures (recovering known rover energy and PV rig band-height parameters within 5 %); logged in `notes/calibration.md` (`0a9a36e`). Placeholder wash cost 60.28 Wh/wash remains active and explicitly labelled uncalibrated.

### LiDAR dust extinction coefficient k_l (Section 5.3)
- Value: `k_l = 0.042` (`beta_l = k_l * max(0, AOD - 0.05)`), labelled ASSUMED (matched to camera Beer-Lambert extinction `beta = 0.042 * max(0, AOD - 0.05)` in `maps/live_slam.py`; for coarse mineral dust particles much larger than both 550 nm visible and 865 nm near-IR wavelengths, Angstrom exponent is near zero). Backscatter false-return probability `0.50 * beta_l`, uniform in `[0.5, r_hit]`. Unit-tested in `tests/test_lidar_dust.py` (`22fc12b`).

---

## v0.9 Phase B: sealed test (seeds 0 to 4) (2026-12-15)
Status: PRE-REGISTERED (this commit precedes the queue file move and any sealed-seed 0 to 4 evaluation; frozen config commit `4888ef2`)

- Primary vs secondary scenes (fixed now): primary = Europe (Freiburg); secondary = Sand (Dubai) and Agrisolar (Lake Constance).
- Sealed test seeds: seeds 0, 1, 2, 3, and 4 (5 independent sealed runs per SLAM condition; 5 sealed seeds for VPR with deterministic 2.0 DN camera readout noise on queries).
- Bootstrap: B = 2000, `numpy.random.default_rng(0)`, percentile 95 % CI. Cluster bootstrap over 10 m trajectory segments for VPR.
- SLAM effect rule (Section 5.2): a method or dust difference counts only if the two repeat ranges do not overlap AND the percentile 95 % bootstrap CI of the median difference excludes 0.
- Label policy: MAIN for H1 to H5, POST HOC for any unplanned check, DESCRIPTIVE for n under 40 or 3-way rank comparisons, EXPLORATORY for dev seed 100.

### H1: FAST-LIO2 accuracy vs KISS-ICP, ORB-SLAM3 RGB-D, and wheel+gyro
- Question: Does tightly-coupled FAST-LIO2 achieve lower median Umeyama SE(3) ATE than KISS-ICP, ORB-SLAM3 RGB-D, and 200 Hz wheel+gyro odometry at clean AOD 0.05 across all three scenes?
- Runs: `fast_lio2`, `kiss_icp` (frozen stride 1, voxel 0.5, default adaptive threshold), `orb_rgbd`, and `wheel_gyro` (200 Hz SO(3)) across seeds 0 to 4 (n = 5 runs per condition) at AOD 0.05 on Europe, Sand, and Agrisolar.
- Primary metric: Umeyama SE(3) ATE RMSE in metres over tracked poses.
- Hypothesis H1: FAST-LIO2 median ATE is lower than KISS-ICP, ORB-SLAM3 RGB-D, and wheel+gyro on each scene by Rule 5.2.
- Decision rule: SUPPORTED if Rule 5.2 holds (disjoint ranges and 95 % CI of median difference < 0) for FAST-LIO2 vs every comparator on all 3 scenes; NOT SUPPORTED if FAST-LIO2 beats no comparator on primary scene Europe; PARTIAL otherwise.
- Effect threshold: repeat ranges disjoint AND bootstrap 95 % CI of median difference excludes 0.
- Primary vs secondary subsets: primary = Europe; secondary = Sand and Agrisolar.
- Caveats known in advance: `wheel_gyro` is an idealized kinematic replay with zero-mean white noise, zero wheel slip, and zero gyro bias, which may achieve lower synthetic ATE than LiDAR-inertial SLAM and yield PARTIAL rather than SUPPORTED; we report the pre-registered rule verbatim without altering the baseline.
- Not tested here: real-world wheel slip on loose sand or wet grass; loop-closure-enabled LiDAR SLAM.

### H2: Heavy dust degradation of ORB-SLAM3 RGB-D
- Question: Does heavy dust haze (AOD 1.00) increase ORB-SLAM3 RGB-D median SE(3) ATE relative to clean conditions (AOD 0.05)?
- Runs: `orb_rgbd` across sealed seeds 0 to 4 (n = 5 runs per condition) at AOD 0.05 vs AOD 1.00 on Europe, Sand, and Agrisolar.
- Primary metric: Umeyama SE(3) ATE RMSE in metres over tracked poses.
- Hypothesis H2: Dust AOD 1.00 raises ORB-SLAM3 RGB-D median ATE vs AOD 0.05 on at least 2 of 3 scenes by Rule 5.2.
- Decision rule: SUPPORTED if Rule 5.2 holds (disjoint ranges with min(AOD 1.00) > max(AOD 0.05) and 95 % CI of median difference > 0) on at least 2 of 3 scenes; PARTIAL if 1 of 3 scenes; NOT SUPPORTED if 0 of 3 scenes.
- Effect threshold: repeat ranges disjoint AND bootstrap 95 % CI of median difference > 0.
- Primary vs secondary subsets: primary = Europe; secondary = Sand and Agrisolar.
- Caveats known in advance: ORB-SLAM3 RGB-D already exhibits large multi-corridor false loop closures at AOD 0.05, which creates wide repeat variance and may cause AOD 0.05 and AOD 1.00 ranges to overlap.
- Not tested here: ORB-SLAM3 with loop closure disabled; learned visual odometry.

### H3: Smaller dust ATE increase for FAST-LIO2 than ORB-SLAM3 RGB-D
- Question: Does heavy dust (AOD 1.00 vs AOD 0.05) raise FAST-LIO2 median ATE by less than it raises ORB-SLAM3 RGB-D median ATE, per scene?
- Runs: `fast_lio2` (with frozen LiDAR dust model `k_l = 0.042` ASSUMED, `backscatter_rate = 0.05` ASSUMED) and `orb_rgbd` at AOD 0.05 and AOD 1.00 across sealed seeds 0 to 4 on Europe, Sand, and Agrisolar.
- Primary metric: difference of dust ATE deltas, `(med(FAST-LIO2, 1.00) - med(FAST-LIO2, 0.05)) - (med(ORB-RGBD, 1.00) - med(ORB-RGBD, 0.05))` in metres.
- Hypothesis H3: Dust AOD 1.00 raises FAST-LIO2 median ATE vs AOD 0.05 by less than the ORB-SLAM3 RGB-D increase, per scene.
- Decision rule: SUPPORTED if `delta_fastlio < delta_rgbd` and percentile 95 % bootstrap CI of `delta_fastlio - delta_rgbd` is strictly below 0 on all 3 scenes; PARTIAL if 1 or 2 scenes; NOT SUPPORTED if 0 scenes.
- Effect threshold: bootstrap 95 % CI of `delta_fastlio - delta_rgbd` < 0.
- Primary vs secondary subsets: primary = Europe; secondary = Sand and Agrisolar.
- Caveats known in advance: LiDAR dust `k_l = 0.042` and `backscatter_rate = 0.05` are ASSUMED (not field-calibrated); if ORB-SLAM3 RGB-D shows near-zero or negative delta due to baseline loop-closure noise, H3 can fail even when FAST-LIO2 stays accurate.
- Not tested here: multi-return LiDAR hardware filtering; physical dust-chamber calibration.

### H4: MixVPR vs NetVLAD Wrong-Row Rate on Protocol 3
- Question: Does MixVPR achieve a lower corridor Wrong-Row Rate (WRR %) than NetVLAD on Protocol 3 (reverse traversal with 0.5 m lateral offset queries vs forward clean database)?
- Runs: `mixvpr` and `netvlad` (alongside `boq` and `thumb`) on Protocol 3 (`rev_lat05`, plus P1 and P2) across sealed seeds 0 to 4 on Europe, Sand, and Agrisolar.
- Primary metric: corridor Wrong-Row Rate (WRR %) vs empirical corridor chance WRR, with paired 10 m trajectory segment cluster bootstrap (B = 2000, `default_rng(0)`).
- Hypothesis H4: MixVPR WRR is lower than NetVLAD WRR on Protocol 3 on each scene (10 m segment-bootstrap 95 % CI of `WRR(MixVPR) - WRR(NetVLAD)` excludes 0 and is < 0).
- Decision rule: SUPPORTED if the 10 m segment-bootstrap 95 % CI of `WRR(MixVPR) - WRR(NetVLAD)` is strictly below 0 on all 3 scenes; PARTIAL if 1 or 2 scenes (report primary Europe separately); NOT SUPPORTED if 0 scenes.
- Effect threshold: 10 m segment cluster bootstrap 95 % CI excludes 0.
- Primary vs secondary subsets: primary = Europe; secondary = Sand and Agrisolar.
- Caveats known in advance: On symmetric serpentine scenes (Sand and Agrisolar), 180-degree reversal flips panel-side vs backsheet-side geometry, which may push all forward-trained global descriptors above empirical chance WRR; primary Europe has asymmetric loop landmarks.
- Not tested here: panoramic or 360-degree cameras; geometric re-ranking.

### H5: Lower-edge dust bypass mismatch and half-cut mitigation at SR 0.90
- Question: At matched 90 % area-mean optical transmission (SR 0.90), does lower-edge dust cause more than 2x the DC power loss of uniform dust on `full72` strings, and does `half144` reduce the edge loss by at least 30 % relative?
- Runs: Cell-resolved CEC single-diode + bypass-diode solve (`LG400N2T-A5`, 12 modules/string) on Europe, Sand, and Agrisolar at equinox date `2027-03-20` noon for `full72` and `half144` under uniform and lower-edge deposits at SR 0.90 (plus PVGIS TMY annual bound).
- Primary metric: noon DC power loss (%) at SR 0.90; ratio `loss(full72, edge) / loss(full72, uniform)`; relative reduction `(loss(full72, edge) - loss(half144, edge)) / loss(full72, edge)`.
- Hypothesis H5: At SR 0.90, `full72` edge-deposit DC loss is > 2x uniform DC loss, and `half144` reduces edge loss by >= 30 % relative on all three sites. If real PV rig data exists in `data/real/pv_rig/`, the same direction holds on the rig.
- Decision rule: SUPPORTED if both inequalities hold on all 3 sites (with PV rig check reported as DONE or CALIBRATION BLOCKED: no real data); NOT SUPPORTED otherwise.
- Effect threshold: ratio > 2.0 and relative reduction >= 30.0 %.
- Primary vs secondary subsets: primary = Europe; secondary = Sand and Agrisolar.
- Caveats known in advance: `data/real/pv_rig/` is absent (`CALIBRATION BLOCKED: no real data`), so H5 is verified on the synthetic CEC cell-resolved model only; real-world confirmation remains blocked on physical rig measurements.
- Not tested here: hot-spot thermal runaway; inverter multi-peak global MPPT failure modes.
