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
