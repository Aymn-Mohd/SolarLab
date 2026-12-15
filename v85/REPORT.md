# SolarLab 0.8.5-dev • 14 December 2026
Private local research build. No MAIN, field validation, physical RTX 3050 test or public release. Synthetic dev observations only. Local machine RTX 4070 Laptop, Ubuntu 22.04, Isaac Sim 5.1, ROS 2 Humble. Read tables.json for all numerical comparisons, including negative results.

## Open on Mac
Open SolarLab-Results.html offline. Move the turn slider or select another seed and condition. The two actual Isaac cameras share the same time. The infrared page shows negative and positive controls. For free orbit, weather controls, particle motion and wash use SolarLab-Dust-Studio.html. The regular SolarLab-Studio.html remains a separate live reference. SolarLab-Isaac-Dust.mp4 is recorded RTX. Archived v0.8-dev and v0.7-dev remain separate.

## Evidence by milestone
* **0.8.1** The preserved dust-demo.tar.gz and Dust-Guide.md contain the actual particle model, measured comparisons, local Isaac command and optics. Do not apply the Kimber loss again. Rocks test visual placement only.
* **0.8.2** 8 compact paired runs of 641 timestamps, 10,256 RGB observations, matching depth and masks, 32 ORB-SLAM3 trials, 15 strict passes. Same path at 20 Hz. Plain forward mono tracked 0% on seed 100 and 39.6% on seed 101. Forward RGB-D tracked 41.5/41.8% on the original plain scenes, 100/100% with service fixtures, 80.7/80.7% after quantizing yaw and 100/100% with the shorter exposure and continuous heading. Continuous service-case ATE 0.136/0.117 m. Service cabinets, vents, fence and gravel varied as a group. The two trials per condition are insufficient for general claims. See STATUS.md for pose and exposure controls. Repetitive appearance and ORB process variability remain problems.
* **0.8.3** Six comparisons with full, repeated-full and payload-streamed stages, including 4 m clipping on both arms. All passed remapped masks and depth, plus RGB mean differences within worst repeat + 1 level. Flat checkpoint after 11 views passed on restart. 100 rows went from 501 to 20 peak active tiles and median 198.9 to 192.6 ms, excluding compression. Sampled device memory was 2,062 MiB full and 2,066 MiB streamed. No measured VRAM saving. This is discrete offline replay with a continuous local ground apron. It does not establish real-time or long-range fidelity. Physics retains colliders. Full vs streamed analytic sensors, battery, PV, pose, checkpoint and two Humble audits passed. Flat/rolling 120 Hz PhysX each ran 32 s. The measured pose drives subsequent sensor replay. Wheel force was zero on 373/522 of 1280 samples respectively, despite zero clearance violations over 1 cm. Contact forces and motor Wh need calibration. The route turn is kinematic. The dynamic demonstration covers a straight lane.
* **0.8.4** Weather and PV guide in Energy-Guide.md. The PV table is the optional CEC component study with stand-in layout. Equal 90% optical transmission gave approximately 90% uniform, 76% substring and 47% edge string power relative to clean. Policies receive normalized noisy synthetic cues, not real image predictions. Rejected truth keys and exactly reproduced both policy outputs. A separate coupling run in energy.json projects the exact settled particle field onto the 12 actual farm modules in row 1, preserving area. It uses the alternate LG400 electrical topology on the reference footprint. At 7° elevation 360 cells were shadowed and at 51.24° none. Full-catalogue shade and power stayed unchanged across unloading. The SAM comparison checks six uniform module cases only, within 0.025% maximum. Independent validation of partial shade, bypass, soiling calibration and hardware remains open.
* **0.8.5** Fresh FAST-LIO2 passed on four local spinning-lidar sequences (0.018–0.023 m aligned ATE). Raw KISS-ICP failed path length in all four. The height gate passed path checks but reached 1.41 m ATE on seed 100 rolling. No relative error claim when the reference fails. E2 uses 896 RTX frames, 448 queries per method across two layouts with and without added service equipment. Mean Recall@1 was 37.7% thumbnail, 43.5% NetVLAD, 69.0% MixVPR and 70.8% BoQ. E3 ran 2400 synthetic mosaics on seeds 100–109. Integer order statistics reproduced every original detection box. Alternating paired order reduced total time from 3.09 to 2.15 seconds, after a slower discarded implementation. The additional contrast gate removed 132/750 high-variance false alarms but lost 32/150 previously counted 2 K hits. Provisional pending review. No safety or IEC compliance inference.

## Installation and reruns
For a ZBOX desktop with the GPU free use the following from the installed checkout.

    cd ~/Desktop/SolarLab-72h/SolarLab
    bash studio/isaac-dust.sh --rocks

Window controls tested headless. No new visible launch. For a clean CPU replay extract source.tar.gz and sample.tar.gz together in a new folder. Use Ubuntu Python 3.10 with NumPy, SciPy and OpenCV, uv, Node 24, and the separate pvlib 0.16.1 Python 3.12 environment for weather. Use v08.md for ROS and dependencies. The verified local installation script v85/install.sh uses the existing ZBOX offline dependency caches and a new extraction directory.

    export PYTHONPATH=$PWD OPENBLAS_NUM_THREADS=1
    bash v8/setup.sh
    npm --prefix studio ci --offline
    bash v8/run.sh demo --stream --out data/v8/fresh
    cmp data/v8/{fresh,stream-100-5-flat}/history.json
    .local/v8/bin/python -m v85.tiles data/v8/stream-100-5-flat
    python3 -m v85.contact_check

For benchmark reruns use a fresh output tree with the existing local simulator and method installations listed in external.sha256. See STATUS.md. Examples below are independent commands. Change the session name after any interrupted attempt. Check the hold markers first. Never start two GPU processes. Isaac output directories must be fresh except for stream.py, which resumes from atomic frame records. Delete nothing. Renderer-generated snapshots are not predictor inputs.

    bash v3/launch v85-newturn bash v85/gpu.sh newturn v85/turn.py 100 service
    bash v3/launch v85-newscore bash v85/score.sh data/v85/turn-100-service
    bash v3/launch v85-newtile bash v85/gpu.sh newtile v85/stream.py stream-100-5-flat stream
    bash v3/launch v85-newdrive bash v85/gpu.sh newdrive v85/drive.py rolling
    bash v3/launch v85-newgallery bash v85/gpu.sh newgallery v85/gallery.py 100
    bash v3/launch v85-lio-new bash v85/lidar.sh
    bash v3/launch v85-ir-new python3 v85/thermal.py

Run all four turn conditions (plain, service, abrupt, dim) for 100 and 101 before python3 -m v85.turn_check. Both galleries precede bash v85/retrieve.sh. Both drive profiles precede bash v85/dynamic.sh. Tile comparison requires full, repeat and stream before python3 v85/compare.py data/v85/tiles/stream-100-5-flat. For policy tests see v85/check_energy.sh and install NREL-PySAM==8.0.0 in a separate .local/sam85 environment. Raw weather stays on ZBOX under data/v8energy. Credit European Commission JRC PVGIS 5.3, EUMETSAT CM SAF SARAH3, ERA5 and NASA POWER PRECTOTCORR. See Energy-Guide.md and provenance for terms. No redistribution of external weights or raw weather. Full data stays under data/v85. Archive samples contain derived data and synthetic images. Do not pool v7 and v8 profiles.


## Measurement notes added in v0.8.7

The 32 s v0.8.5 drive measured 0.01964 Wh/m on flat and 0.01952 Wh/m on rolling terrain. The earlier v0.8 15 s lanes measured 0.0262, 0.0323 and 0.0235 Wh/m on flat, uphill and downhill runs respectively. Keep these protocols separate.

In the PV table, the reference-hour DC ratio compares instantaneous dirty DC with simultaneous clean DC. It differs from daily integrated energy. For structural shadow and passing cloud the hourly ratios were 0.9713 and 0.4092, while the day-energy ratios were 0.947 and 0.835. The energy component remains version 0.8.4-dev within the v0.8.5-dev package.

Only the v0.7 35° candidate verified optical alignment. Of 22,024 poses, 14,629 fell within 2° and 1,375 showed visible glare. The 15°, 55° and 75° candidates had no aligned poses. The turn trials do not establish cross-elevation glare robustness. The v0.8.5 spinning lidar saw markers, combiner boxes and inverters. Its pitch model omitted body roll.

### E2 scene splits

Each scene includes two dev layouts. Wrong-row rate (WRR) counts wrong corridor matches. Uniform row choice among four corridors gives 0.75 WRR. Correct corridor and place retrieval within 2 m are different criteria.

|Scene|Method|Queries|Recall@1|WRR|Random WRR|
|---|---|---:|---:|---:|---:|
|plain|boq|224|47.32%|52.68%|75%|
|service|boq|224|94.20%|5.80%|75%|
|plain|mix|224|50.45%|49.55%|75%|
|service|mix|224|87.50%|11.61%|75%|
|plain|netvlad|224|31.25%|66.52%|75%|
|service|netvlad|224|55.80%|40.62%|75%|
|plain|thumb|224|28.57%|67.86%|75%|
|service|thumb|224|46.88%|51.34%|75%|
