# Development evidence • 14 December 2026, Dubai

Private synthetic pilots only. No field accuracy or release claim. Only two perception seeds, 100 and 101. MAIN would have only five clusters. No MAIN run, pre-registration or test layout access. Different conditions and noise repeats of a farm are dependent. The results below diagnose software behavior. Do not cite them as confirmatory research findings.

|Work order|Before|Change and evidence|Disposition|
|---|---|---|---|
|0|Energy research project|README and architecture position the generator and controlled protocol following MarsLab|Documented|
|1|Studio 9c750b7|Clean offline build, interactive Chromium QA and browser export match CLI, 9 tests passed, 4,392 panel records, 3.096734 kWh AC. runs/v3/v5-gate.log|Pass|
|2|Corrected Dubai generators already present|Regenerated both modes from recorded RTX frames and rebuilt the same-pose comparison, compared SHA-256 and exercised playback, 232 images in each. runs/v5/dubai|Pass|
|3|Browser clock|New streamed plant, events, logged weather, calibration input, crash recovery, localhost live monitor. runs/v5/live.log and runs/v3/v5-recovery.log|Pass for synthetic asset|
|4|CSV ZIP and earlier raw camera datasets|Humble MCAP, offline data, joins, manifests. runs/v3/v5-full-audit.log|Pass on day and week|
|5|Task-specific models|New isolated live and offline plugin, TorchScript, ONNX and fault probes. runs/v3/v5-plugin.log and v5-weights.log|CPU pass. CUDA adapters untested|
|6|No unified benchmark runner|Four dev commands, results.json, numbers.tex, hashes and TUM. runs/v3/v5-aggregate.log|Pilot pass, research methods incomplete|
|6b|ROS installation and prior export|New typed streams, sim clock, robot description, launch tests, TF, lifecycle, pause/reset, Nav2, EKF, diagnostics, RViz config. runs/v3/v5-liveqa.log, v5-lifecycle.log, v5-nav3.log, v5-ekf2.log|Live and replay pass. RViz graphical inspection pending|
|7|v0.2 predictions|Paired layout analysis from data/v3/grid.parquet. runs/v5/paired.json|Inconclusive fusion benefit|
|8–10|Local releases|Local-only profiles, locks, evidence and researcher instructions. Existing archives preserved|Private development package|

## Twin

|Sequence|Period|Frames / messages|Completed chunks|Logical bytes recorded|Peak parent / child KiB|Output|
|---|---|---|---|---|---|---|
|data/v5/day|10 s|8,641 / 164,179|73|1,044,309,985|183,244 / 174,544 resumed|206.535 kWh AC|
|data/v5/week|300 s|2,017 / 38,323|17|242,494,435|180,220 / 201,092|856.402 kWh AC|

The day includes eight interventions, a 32.857 kW peak and 473.322 Wh remaining after one route. First segment stopped at sunset when an integer zero reached a ROS float field. Corrected conversion, checked the night fixture and resumed from frame 2160. Initial attempt about 37.5 s and remaining 6,481 frames 108.118 s at effective 599.34×. Week took 50.516 s at 11,972.5×. Period controls output and is independent of the integrator maximum 1 s step. The accelerated development runs use 600× and 12,000× pacing to limit wall time. Fractional 7.2 s probe used 60×. Byte counts are the application totals before final summary files, excluding filesystem block overhead.

Live and replay each delivered 19 typed topics at 5 Hz simulated, 19 timestamps, 12 TF edges and 19 predictions in launch_testing. All 361 decoded messages matched. A separate SIGKILL fixture with weather changes matched 703 messages after resuming at a different speed. An injected hard crash and a timeout failed five model calls each while all five frames per run were retained. A valid ratio model produced five predictions and 0.229 pp MAE in the short fixture. CPU TorchScript and ONNX scalar image-mean probes each returned nine predictions without failures. They test packaging only.

## Dubai corrections

See runs/v5/dubai/before-after.csv and decisions.md for all 20 rows, same-day reference math and clamping. Summed meter-gap AC kWh for inspected rows changed from 3.420777 to 3.331543 on 15 Feb none, 2.101233 to 2.006566 on 15 Feb night, 0.869675 to 0.852176 on 16 Feb night and 0 to 0.217469 on 2 March after the common wash. Meter noise can produce a gap even at SR 1. The source already had date-specific clean references. The control check confirmed 5,798.628 W on 2 March. Only row 0 was clamped. Night gains 5.972651505 and 4.507243545 kWh were unchanged from exact values. The external HTML is 93,130 bytes plus 8,397,313 bytes of images. Embedded HTML is 11,289,047 bytes. comparison.png, dusty.png and clean.png sit beside SolarLab.html. The lab sliders in this recorded replay are separate from Studio's evolving plant simulation.

## Controlled pilot results

Bootstrap by farm, 2,000 draws, NumPy default_rng(0), percentile 95% bounds. With two dev clusters the endpoints largely repeat the two individual values. MAIN would have only five clusters. No bootstrap over individual frames.

* E1a recorded 12 conditions per seed and 40 poses per condition. Local RTX RGB-D flow compact mean ATE 1.279 m, relative 0.802 [0.771, 0.832], RPE 1.218 m/m. Native ATE 1.104 m, relative 0.861 [0.833, 0.889], RPE 1.250 m/m. Reference is SR 1 at 55° off axis. The 180°/270° azimuth controls are nominal aligned/off directions, not measured reflection alignment at each pose. Large motion errors preclude dust robustness claims. This is flow, not an ORB-SLAM3 run.
* E1b used 30 distinct 40-pose Gazebo Classic traversals, four radial noise levels and three noise repetitions. 360 sequences and 14,400 frames. KISS-ICP mean relative ATE for repeats 0, 1, 2 was 0.999814, 0.999816, 0.999952. Repeat 0 interval [0.999796, 0.999833]. Absolute ATE 2.884 m, along 2.884 m and across 0.000895 m. RPE 1.000 m/m. The reference tracker barely moved, estimating 0.0102 m over 9.75 m on 100-018. Near-unity relative ATE is a tracking failure shared by the reference. Wheel and EKF ATE on that bag were 0.00746 m (40 matches) and 0.03011 m (39). The near-perfect simulated wheel observations make this a favorable odometry fixture. No FAST-LIO2 or high-frequency inertial result.
* E2 used 2,800 gallery observations and 2,800 queries. Thumbnail nearest-neighbour WRR 41.18% [41.00, 41.36], chance 80%, Recall@1 within 2 m 55.46%. Pure rows gave 230 correct, 80 right row but wrong place and 1,090 wrong row. Analytic landmark proxies gave 1,323, 14 and 63. These are simple colored projected cues. They do not establish learned retrieval performance or generalization.
* E3 used 40 settings, each with a negative control and five positive contrasts. There were 184/200 positive detections (92% [92, 92]) and 0/40 false alarms. 2 K gave 24/40, all larger contrasts 40/40. A prescribed 10 cm spot, 640×512 grid, 61° diagonal field, 0.05 K noise and a blurred plane approximate the camera. The detector compares the hottest pixel to the centre patch. Four UAV altitudes and a separate 0.6 m UGV view. Kripa must review the provisional 1 K threshold and protocol against IEC TS 62446-3. No compliance claim.

Nav2 FollowPath drove three legs including a headland turn in 37.05 simulated seconds, 175 commands, 91 costmaps with up to 825 occupied cells, zero goal failures, recoveries or wrong-corridor entries and 0.821 Wh assumed. Closed-loop kinematics, no drivetrain dynamics. See runs/v5/nav3/nav.json and corresponding trajectories.

|RTX 4070 Laptop profile|Frames|Wall s / FPS including startup|GPU peak MiB|Process peak KiB|Frame directory bytes|Encodable depth on panel masks|
|---|---|---|---|---|---|---|
|320×240 compact|960|149.34 / 6.43|2,196|4,884,048|655,566,026|98.94%|
|640×480 native|960|209.77 / 4.58|2,229|4,867,292|2,566,523,539|98.91%|

GPU memory is whole-device use sampled at 250 ms, so short peaks may be missed. Folder bytes exclude shared material textures. PSNR 33.844 dB between compact and area-downsampled native images. Near/far invalid depth encoded as zero. Neither measurement validates a 4 GiB 3050. No cloud workloads.

## Earlier synthetic-only validation

240 paired row-hours across layouts 300 and 301. Training, calibration and validation observations were not pooled. MAE and 95% layout-bootstrap bounds in percentage points.

|Predictor|MAE|Bounds|
|---|---:|---|
|Constant|4.254|4.128–4.380|
|Electrical|0.733|0.714–0.751|
|CNN|0.198|0.195–0.202|
|Fusion|0.195|0.194–0.196|

Paired fusion minus CNN was −0.003395 pp, bootstrap [−0.006183, −0.000608]. The only two layout effects were −0.000608 and −0.006183 pp. Exact two-sided sign randomization p=0.5. Resampling two favorable clusters cannot demonstrate a reliable improvement. More independent held-out farms and measured hardware data are required.

## Plant sanity checks

The day log contains 8,641 consecutive ten-second stamps, nondecreasing energy and battery conservation on every sample. AC dropped from 14.729 kW to 12.367 kW between the two samples bracketing 85% cover, then rose from 21.854 to 29.630 kW at the 15% intervention. These adjacent timestamps also include field motion. The two-hour dust intervention reduced row 1 SR from 0.90561 to 0.85561. The night wash restored it from 0.85527 to 1.0. A 20 mm/h half-hour rain episode also reached the reset criterion. Mission consumption was 6.6784 Wh. This checks direction and units on synthetic data, not physical calibration.
