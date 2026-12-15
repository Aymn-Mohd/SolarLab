# SolarLab 0.8.7-dev • local optimization record

Baseline 409699d, Dubai time 14–15 December 2026, aymnmohd-zbox. These are engineering comparisons against older outputs. Do not pool scientific results. Timings are elapsed seconds on a shared workstation, single samples unless indicated. Other CPU work ran concurrently. Times exclude input file reads for per-frame sensor comparisons. Logs under runs/v3 use the prefix v87-.

|Item|Local commits|Before → after (s)|Gate and evidence|
|---|---|---|---|
|A7 rolling height cache|a15327f|2.5147 → 0.00488|PASS exact float32 grid and 240 saved observations, s0/s1|
|A8 camera culling, thermal selection, shared sun|e0afb35 ce4725a|6.020 → 4.920|PASS 240 frames, s1/s3. Exported values only. Full thermal remains the API default.|
|A9 vector IMU and scan constants|188e2dc rejection|14.206 → aborted|REVERTED at 10.86 s on rolling 100, l0/l1. No candidate speedup claimed. The ZBOX retains data/v87/rejected-A9.patch.|
|A10 spinning lidar culling|faa120a|2.813 → 1.902|PASS 300 scans, l0/l2, exact ROS equality with scalar IMU|
|A12 thermal paired and local|5516410|6.748 → 1.219|PASS 2,400 identical box lists, ir2 interleaves old and new. Standalone paired 1.785 → 1.151, ir0/ir1.|
|A15 dust settling and paint|c98db25 1a0002c|0.319 → 0.250 and 1.274 → 0.931|PASS 1,947 ticks, 120 texture hashes, checkpoint, movie, summary and events, d2. First test invoked the old tests.json writer. cmp against releases/v0.8-dust-dev/tests.json proved identical contents. Subsequent tests use private working directories.|
|A20 Studio sampled export and clouds|2d36c9c 1bd14c2|1.233 → 1.022|PASS two 24 h ZIPs incl CSV byte comparison, js2. 18 Studio tests.|

Cross-check cross1 covers seeds 100 and 101 on flat and rolling ground. Across those four conditions the 480 saved sets of sensor arrays and 25,204 ROS messages agree exactly. Each condition uses a newly compiled shared library in runs/v87. Reproduce with bash v3/launch v87-cross-UNIQUE bash v87/recheck.sh on the ZBOX with the hold guard clear. The thermal and JS comparison harnesses also use a read-only baseline tree in data/v87/baseline extracted from commit 409699d.

## Storage inventory

On 15 December, du -sh reported v1 73G, v7 55G, v3 17G, v6 14G, v5 9.8G, v85 4.1G, v8 1.1G, v8dust 557M, v86 1.9G. These are directory sizes, not safe-to-delete estimates. Review dual loose/MCAP exports, turn mask arrays and repeated texture PNGs for future formats. No cleanup or in-place conversions.

## Additional interface checks

The full API retained every thermal channel, RGB, depth, mask, label, scan and point array on 480 poses across seeds 100 and 101. The interleaved read times were 13.181 s before and 9.518 s after, excluding setup. See runs/v3/v87-full.log. Both seeds also produced byte-identical serialized dust states after changes to wind, cloud, solar elevation, optical depth, partial wash and full wash. Mutating a returned cloud field did not change its cached source. See runs/v3/v87-state.log.

## Phase B • 15 December, ZBOX

|Item|Commit|Before → after|Evidence|
|---|---|---|---|
|B1 bounds|73fb093|Invalid grid read → 30 sanitizer cases pass|v87-b1-before/after|
|B2 scatter|087b5d8|444 objects including 15 fence hits → 429, zero hits|v87-b2-before/after, 22 farm tests|
|B3 cache temperature|309c1d2|0.000038144 V order effect → 0|v87-b3-after, 22 tests and 6 PySAM cases, worst 0.024538%|
|B4 large farms|1528123|Edge extrapolation → evaluated heights including y=590 m|v87-b4 and v87-b4-regression, 480 arrays sets and 25,204 ROS messages unchanged|
|B5 GPU contention|3b116d5|Stub CSV → exit 75 without CSV|bash v87/lock_test.sh|
|B6 capacity|e10b5f9|Constant 480 → config fallback 480, 375 and 620 tested|v87/battery_test.py and v87-b6, 120 ROS frames|
|B7 singleton MPPT|see git log|March half144 local previously aborted → completed|v87-b7 and v87/singleton.py|

Annual AC changes in Wh from temperature rounding, seed 100 Dubai 2023, are +0.083 legacy, +0.108 uniform, −0.049 edge, +0.091 shadow and −0.362 shadow_uniform. See data/v87/b/energy.4Yc1bz/annual.json against data/v87/energyfarm/final-energy. The previous site-101 manifest under data/v8/farm is preserved. Regeneration changes 650 objects to 648 and digest dc350e48 to 4c7d2929. The sensor baselines do not enable this scatter. No old outputs converted.
B7 8271376

## Review corrections and acceptance · 15 December 2026

B8 (656c7cb, report and report_test) corrects the v0.8.5 tables and documentation. The 100-row measurement is 2,062 MiB full and 2,066 MiB streamed. Keep v0.8.5 drive flat/rolling 0.0196/0.0195 Wh/m separate from the v0.8 flat/up/down lanes 0.0262/0.0323/0.0235 Wh/m. The DC ratio describes a reference hour, not the energy ratio for the day. Plain forward mono tracked 0% and 39.6% on seeds 100 and 101. The results viewer has eight checked tabs. BoQ Recall@1 plain/service was 47.32%/94.20%, wrong-row rate 52.68%/5.80%, with a 75% uniform wrong-row baseline. The lidar scene includes landmarks and omits roll. Only the v0.7 35° case had verified glare alignment. See REPORT.md, tables.json, PROVENANCE.json, licences.md, architecture.md and data_schema.md for scope. The 0.8.4 energy component keeps its own provenance. Archived reports are untouched.

## Phase C · opt-in formats and rendering

Timings are single measurements unless indicated. Fresh outputs use data/v87/c or distinct data/v8dust and data/v8 paths. Job suffixes below identify runs/v3/v87-*.log and .exit. Alternative timings include system load, GPU warmup and scheduling differences. Defaults remain compatible with the previous profiles.

| Item | Commit | Before → after | Check and decision |
|---|---|---|---|
| C1 masks | 3b48a85 | 197.00 → 1.45 MB, writes 0.094 → 0.397 s | mask. All 641 exact. Optional lossless PNG, with uint32 NPY fallback above 65535. Slower writes. |
| C2 NPZ | 9572e97 | 0.626 → 0.250 s, 7.75 → 8.38 MB | npz. All arrays in 120 archives identical. |
| C3 twin | 33a8223 | 4.64 → 2.85 MB, 1.61 → 1.57 s | ros2. 37 frames, 3 chunks. 851 decoded messages and timestamps matched after suppressing redundant static transforms. Re-enabling loose export took 1.60 s and 4.55 MB. |
| C3 offline | 9c27492, 40a0791 | 12.58 → 6.99 MB, 3.41 → 3.33 s | export2. 120 frames, 2,520 → 2,401 messages. Each replay matched its recorded digest. Decoded parity across modes. First compact export omitted manifest flags, which broke audit. Fixed and retested in a fresh tree. |
| C4 Isaac dust | 79af60d, cd00074 | 53.66 → 39.61 s PNG or 43.49 s atlas | c4-stock, c4-png, atlas2, replay2. All decoded 361 frames. Peak board use 2314/2310/2309 MiB. See contrast note. |
| C5 streaming | caacad4 | median full 183.11 → 94.25 ms, streamed 181.84 → 95.50 ms | tile1. Seed 100 flat 5-row 46 views, full vs stream RGB MAE 0.707, maximum frame MAE 1.342 below 2.292 repeat limit. Depth and mapped masks exact. 1938 MiB full and 1942 MiB streamed. |
| C6 VPR | 92390e4 | sum of 12 score times 37.41 → 23.73 s at batch 4 | vpr2. All 1,344 query indices, input hashes, Recall@1 and wrong-row rates identical. Peak allocated 888 MiB. Batch 32 failed exact retrieval, see below. |
| C7 ORB | 42081d6 | 5.30 → 2.74 s, repeated 4.79 → 2.16 s | orb-test2 and d-orb. 201/201 frames tracked per arm with one map, zero resets. Paired ATE 16.62 → 25.51 mm then 20.94 → 23.86 mm. Inactivity watchdog returned 124 on a deliberately stalled child. Loop closing remains on. |
| C8 PhysX | 73faa6a | 1,925 → 1 box per planar lane. New six-lane Kit wall 20.88 s | phys1 and lane2. Thin 0.1 m boxes failed five lanes. 1 m thick boxes with matching top planes passed all six, including unchanged ruts. No matched original wall time. |
| C9 WebGL | f60300a | Studio draw calls 2304 → 174, replay 982 → 17, dust 760 → 211 | web2, web-draw. Six animation callbacks after resize in offline SwiftShader. 18 tests, export with 4,392 panel records, 120-frame playback and dust checkpoint, wash, night and RTX checks passed. |

C4 settled glass contrast against clean in mean absolute 8-bit channel levels was 30.28 stock, 30.63 fast PNG and 15.69 atlas. Washed values were 1.52, 1.37 and 0.95. The packed atlas meets the visibility check but alters the image. Use fast PNG for closer visual agreement. Avoid pooling images across these modes. The initial atlas upload needed a byte-list conversion.

C6 batch 32 took 25.73 s and 3059 MiB allocated. Three of 1,344 nearest neighbours changed, affecting Recall@1 on MixVPR 100 plain and NetVLAD 101 service. BoQ 100 plain changed a match without changing the aggregate. Retain batch four with model reuse for comparisons. Torch allocation is different from nvidia-smi total usage. ORB binary results are pilot timings, not a full rerun or proof of better poses. Native timings are from the RTX 4070 Laptop ZBOX. No physical RTX 3050 validation.

C8 original → thick-box Wh/m in flat, uphill, downhill, cross, ruts and wet order were 0.026150 → 0.025824, 0.032340 → 0.032849, 0.023497 → 0.023408, 0.026007 → 0.026104, 0.027412 → 0.027329, 0.023907 → 0.023896. Cropped flat and rolling drives returned 0.019646 and 0.019514 Wh/m, with exact stream/full ledgers and 320 poses per drive. No stalls or >10 mm dips or lifts. PhysX emitted material lookup warnings and some instantaneous contact forces were zero. These are synthetic motion checks.

## Phase D · shared implementations

| Item | Commit | Old vs shared | Evidence |
|---|---|---|---|
| Ray intervals | 1ce3102 | 480 saved sensor sets exact | d-ray, 64 farm, energy and preset checks passed |
| Thermal | 476b954 | 3 × 2,400 result lists, summary files and selected PNGs byte-identical | d-ir, v7 5.87 s, v8 5.87 s, v85 7.33 s |
| Isaac builder | 2184fc0 | Removed source execution from both v7 entry points | d-stage1, URDF bounds and four compact frames. Depth and masks exact, RGB MAE 0.56–1.06 |
| Sensor run | f8deff9 | 120 analytic, 150 contact, 320 rolling drive | d-sensor, all three history checksums, frame counts and Wh exact |
| KISS | 7288dd0 | Saved path lengths, validity and coverage preserved on two 300-scan fixtures | d-kiss. Raw collapse remains a failure. FAST-LIO2 inputs were replayed |
| ORB | f09e437 | Forward RGB-D pilot tracking retained | d-orb. Shared v8/v85 scoring, v7 trial protocol separate |
| Turns | 4e2fba8 | Two fresh repeats per profile, four timestamps each, two views per timestamp | d-turn1/2. Mapped prim paths and depth exact against archives. Renderer numeric IDs vary, never compare them directly |

Refactoring is a correctness change. No speedup is attributed to moving code. v6 methods with distinct experimental protocols remain separate. Rejected candidates are excluded from accepted comparisons. No legacy dataset was converted. No MAIN, test seed or v0.9 work.
