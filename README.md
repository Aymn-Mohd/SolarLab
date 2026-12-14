<img src="assets/icon.svg" width="64" height="64" alt="">

# SolarLab — v0.8.5-dev report

**SolarLab is a reproducible, configurable solar-farm simulator and controlled-variation benchmark for ground-robot perception, navigation and inspection.**
You can change one factor at a time (dust, sun, weather, row layout, terrain or sensor noise) and replay the same ground-truth trajectory. You then measure how localisation, place recognition, thermal inspection and energy yield respond.

> **Status (14 December 2026):** private local research build. All results below are **synthetic development observations** on dev seeds 100–109. There has been no field validation, no physical-hardware calibration and no public release.
> Stack: Ubuntu 22.04 · NVIDIA Isaac Sim 5.1 · ROS 2 Humble · RTX 4070 Laptop (ZBOX).

![SolarLab Studio](docs/img/screenshot-studio.jpg)

---

## 1. Main research question

> **How do environmental conditions, farm layout and sensor limitations affect a robot's ability to track its position, recognise the correct panel row and detect thermal hotspots in a solar farm?**

| | Supporting question |
|---|---|
| **RQ1 — Localisation** | How does SLAM performance degrade under soiling, glare, row geometry and sensor noise? |
| **RQ2 — Place recognition** | How does repetitive solar-farm geometry cause wrong-row recognition? |
| **RQ3 — Thermal inspection** | Under which environmental and viewing conditions does hotspot detection become unreliable? |

Energy-aware cleaning (whether inspection and planned cleaning recover enough energy to justify their cost) is one **application** built on the platform.

---

## 2. What SolarLab can do

| Area | Capability |
|---|---|
| **Farm generation** | Procedural, seeded PV farms (rows, tables, pitch, tilt, service cabinets, fences, gravel) from one `layout.json` |
| **Terrain** | Flat and rolling procedural terrain, Golombek–Huertas rock fields, USD tile payload streaming |
| **Rendering** | Isaac Sim RTX: RGB, depth, instance and semantic masks, thermal, with time-aligned dual cameras (forward navigation and inspection) |
| **Rover** | 120 Hz PhysX wheel contact on flat and rolling ground, terrain-dependent traction energy, battery ledger |
| **Dust and weather** | Representative-particle dust (gravity, drag, wind, deposition, washing), Earth-adapted Beer–Lambert aerosol attenuation, clouds, rain, Kimber soiling |
| **PV electrical** | pvlib + CEC single-diode string model with bypass diodes, partial shade, non-uniform soiling, PVGIS-SARAH3 and NASA POWER weather |
| **Benchmarks** | ORB-SLAM3 (mono and RGB-D), FAST-LIO2, KISS-ICP, NetVLAD / MixVPR / BoQ place recognition, thermal hotspot detection |
| **ROS 2** | Humble bridge, MCAP recording and replay with semantic-equality checks |
| **Interactive tools** | SolarLab Studio (live 3D farm, weather, soiling, mission), Dust Studio (particles and washing), Results viewer |
| **Reproducibility** | Seeded scenes, provenance manifests, SHA-256 checksums, checkpoint and resume, usage-hold guards |

### Screenshots

| Dust Studio — live particles and wash | Results viewer — local trials |
|---|---|
| ![Dust Studio](docs/img/screenshot-dust-studio.jpg) | ![Results viewer](docs/img/release-preview.jpg) |

---

## 3. Isaac Sim RTX dust sequence (v0.8.1)

The same particle field drives what the camera sees, what settles on the glass and how much power the farm produces.

| 1 · Clean | 2 · Airborne | 3 · Moving |
|---|---|---|
| ![](docs/img/isaac-dust-clean.jpg) | ![](docs/img/isaac-dust-airborne.jpg) | ![](docs/img/isaac-dust-moving.jpg) |
| **4 · Settled** | **5 · Deposited** | **6 · Washed** |
| ![](docs/img/isaac-dust-settled.jpg) | ![](docs/img/isaac-dust-deposited.jpg) | ![](docs/img/isaac-dust-washed.jpg) |

| Golombek rock field (125 stones, 7.98 % cover, k = 0.13) | Sand ground control |
|---|---|
| ![](docs/img/isaac-dust-rocks.jpg) | ![](docs/img/isaac-dust-sand.jpg) |

### Sensors and inspection

| Dual cameras, seed 100 (forward vs inspection) | Rover RGB, rolling terrain | Thermal hotspot control (0 vs 10) |
|---|---|---|
| ![](docs/img/paired-cameras-100.jpg) | ![](docs/img/sensor-rgb.jpg) | ![](docs/img/ir-view-0.jpg) ![](docs/img/ir-view-10.jpg) |

---

## 4. Milestones

| Version | Deliverable | Status |
|---|---|---|
| v0.7 | 48 dense RTX sequences (264,288 frames at 20 Hz) and 480 ORB-SLAM3 trials | ✅ Complete |
| v0.8 | Camera calibration, dual cameras, procedural terrain, wheel contact | ✅ Complete |
| v0.8.1 | Dust particles, rocks, aerosol attenuation, Isaac visualisation | ✅ Complete |
| v0.8.2 | Camera pose and SLAM diagnostics, service-fixture landmarks | ✅ Complete |
| v0.8.3 | RTX tile streaming, 120 Hz rover dynamics | ✅ Complete |
| v0.8.4 | PVGIS weather, CEC electrical model, NREL SAM comparison | ✅ Complete |
| v0.8.5 | Lidar, place-recognition and thermal benchmarks, packaging | ✅ Complete |

---

## 5. Results

### 5.1 Visual SLAM (RQ1)

| Experiment | Result |
|---|---|
| v0.7 dense campaign, 480 ORB-SLAM3 trials | 14/480 (2.9 %) reached ≥ 90 % tracking; **0** also kept a single map without resets |
| v0.8.2 forward RGB-D, plain scene | 41.5 % / 41.8 % tracked (seeds 100 / 101) |
| + service fixtures (cabinets, vents, fence, gravel) | **100 % / 100 %** tracked |
| + quantised yaw | 80.7 % / 80.7 % |
| + shorter exposure, continuous heading | 100 % / 100 %, ATE 0.136 / 0.117 m |
| Strict full-route gate (32 short trials) | **15 / 32 passed** |

These are short turns (641 timestamps, 32 s, 12.8 m), one run per seed. Plain forward monocular tracked 0 % on seed 100 but 39.6 % on seed 101. No v0.8.2 condition varied soiling, sun elevation or glare.

**Finding:** plain, repetitive PV rows give ORB features almost nothing to track. Adding realistic site infrastructure changed tracking from about 42 % to 100 %. Two trials per condition are not enough for general claims, and the fixtures were varied together as one group.

### 5.2 Lidar odometry

| Method | Result (4 sequences: 2 seeds × flat / rolling) |
|---|---|
| FAST-LIO2 | ✅ All passed, aligned ATE **0.018–0.023 m** |
| KISS-ICP (raw points) | ❌ Failed path-length check on all 4 |
| KISS-ICP (height gate) | Passed path checks but reached 1.41 m ATE on seed 100 rolling |

### 5.3 Place recognition (RQ2)

896 RTX frames, 448 queries per method, two layouts with and without service equipment.

| Method | Mean Recall@1 | Mean wrong-row rate (chance 75 %) |
|---|---:|---:|
| Thumbnail baseline | 37.7 % | 59.6 % |
| NetVLAD | 43.5 % | 53.6 % |
| MixVPR | 69.0 % | 30.6 % |
| **BoQ** | **70.8 %** | **29.2 %** |

The means pool two very different layouts. On plain rows BoQ reaches only 47.3 % Recall@1, with a 52.7 % wrong-row rate, barely better than the 75 % chance level. With service equipment it reaches 94.2 % (5.8 % wrong-row rate). Row aliasing on bare PV rows is the core problem SolarLab exists to measure.

### 5.4 Thermal inspection (RQ3)

2,400 synthetic mosaics on seeds 100–109. The paired detector reproduced every original detection box and cut runtime from 3.09 s to 2.15 s. An exploratory contrast gate removed 132/750 high-variance false alarms but lost 32/150 previously counted 2 K hits. These results are provisional. No safety or IEC compliance is implied.

### 5.5 Dust, soiling and energy

Same **optical** loss (90 % area-mean transmission), very different **electrical** loss:

| Dust pattern | String output vs clean | 7-day wash recovery |
|---|---:|---:|
| Uniform dust | 89.8 % | 15.3 kWh |
| One-substring patch | 75.9 % | 37.3 kWh |
| Lower-edge deposit | **46.7 %** | **87.4 kWh** |
| Structural shadow (cabinet + pole) | 94.7 % | — |
| Passing cloud (synthetic) | 83.5 % | — |

- Electrical model agrees with NREL PySAM within **0.025 %** across six uniform module cases (22/22 tests passed).
- Real Dubai weather: PVGIS-SARAH3 2022/2023 and a TMY, 8,760 h each, about 2,340 kWh/m² plane-of-array.

**Finding:** where dust sits matters as much as how much there is. A cleaning rule based only on average soiling can underestimate the benefit of a wash by up to about 6×.

### 5.6 Rover and streaming

| Test | Result |
|---|---|
| Traction energy | v0.8.5 32 s runs: flat 0.0196 · rolling 0.0195 Wh/m (earlier v0.8 15 s lanes: flat 0.0262 · uphill 0.0323 · downhill 0.0235 Wh/m; not directly comparable) |
| RTX streaming vs full scene | 6 / 6 comparisons passed (masks, depth, RGB within repeat noise) |
| Active tiles (100 rows) | 501 → 20 peak active tiles; median frame 198.9 → 192.6 ms |
| VRAM | Full scene 2,062 MiB vs streamed 2,066 MiB; **no measured saving** |
| Wheel contact | Zero force on 373 and 522 of 1,280 samples. Contact forces and motor Wh still need calibration |

---

## 6. Comparison with MarsLab and AgriGen

| | **SolarLab** (this work) | **MarsLab** (DGIST) | **AgriGen** (Georgia Tech-CNRS IRL2958) |
|---|---|---|---|
| Domain | Solar PV farms (Earth) | Mars planetary rovers | Agriculture: row crops, orchards, vineyards |
| Reference | Private dev build, v0.8.5 | arXiv 2609.34702, snapshot `a406ca2` | arXiv 2609.25725, ICRA 2026 Agri-Robotics workshop |
| Engine | Isaac Sim 5.1 + browser Studio | Isaac Sim 5.x | Isaac Sim (version not stated) |
| ROS 2 | Humble | Jazzy | Yes (distribution not stated) |
| Code availability | Private (licence decisions pending) | Public repo, no project-wide licence found | Code, data and docs marked "Coming Soon" when checked |
| Scene generation | Seeded procedural PV farms, terrain, rocks | Prebuilt USDZ scenes, generator v2 not released | Procedural Perlin terrain, vegetation instancing (65 models) |
| Tile streaming | ✅ USD payloads, validated against full scene | ✗ | ✅ (performance in FPS) |
| Rocks | Golombek–Huertas (adapted from MarsLab) | Golombek–Huertas | ✗ |
| Atmosphere / light | Earth Beer–Lambert aerosol + pvlib clear-sky + real weather | Mars Beer's law τ + COMIMART diffuse | Lighting randomisation (sunrise to dusk) |
| Dust on surfaces | ✅ Particle deposition, washing and electrical coupling | ✗ (airborne τ only) | ✗ |
| Thermal / IR | ✅ Hotspot benchmark | ✗ | ✗ |
| Energy model | ✅ PV string, bypass diodes, SAM-checked; rover Wh | ✗ | ✗ |
| Controlled one-factor sweeps with shared GT | ✅ | ✅ (sun, τ) | ✗ (randomisation for diversity) |
| SLAM benchmark | ORB-SLAM3, FAST-LIO2, KISS-ICP (ATE / RPE, strict gate) | ORB-SLAM, RTAB-Map, MOLA (ATE) | ✗ (FPS only) |
| Place recognition | NetVLAD, MixVPR, BoQ (Recall@1) | NetVLAD, AnyLoc, BoQ (Recall@N) | ✗ |
| Wheel physics | 120 Hz PhysX contact, energy ledger | Articulated rover, wheel odometry | Ground robot (details not reported) |
| Real-world validation | ✗ (planned v0.9) | ✗ | ✗ |

**Positioning.** MarsLab is SolarLab's methodological template: controlled variation over the same ground truth, plus SLAM and place-recognition metrics. AgriGen is the closest structural neighbour: Isaac-based procedural rows and tile streaming. SolarLab's distinct contribution is the PV-specific coupling, where one dust and weather state drives the camera, the panel glass, the thermal signal and the electrical output together. SolarLab also benchmarks row-aliasing localisation against those factors. Neither MarsLab nor AgriGen models soiling-to-power or thermal inspection.

**What we adopted from MarsLab (independently re-implemented, no code copied):** Golombek rock distribution, Beer–Lambert attenuation adapted to Earth, rigid camera-mount checks, acquisition timestamps and configuration pre-checks. We excluded crater chronology and the Mars COMIMART constants because they don't apply to terrestrial farms.

---

## 7. Known limitations

- The dust/glare SLAM question is still open: in v0.7 a truly aligned glare condition exists only at 35° sun elevation (no aligned poses at 15°, 55° or 75°), and 0 of 480 full-route trials passed.
- Lidar sequences include landmark posts, combiners and inverters, and use a straight 9.75 m path without roll.

- All results are synthetic. There has been no physical rover, solar rig or field data yet.
- SLAM success depends heavily on added landmarks. Repetitive appearance and ORB run-to-run variability remain open problems.
- Tile streaming shows no measured VRAM saving and is not yet real-time or long-range validated.
- The route turn is kinematic. Dynamic driving was only demonstrated on a straight lane.
- Wheel contact forces and motor energy need calibration.
- Partial-shade, bypass and soiling electrical results are not independently validated beyond uniform SAM cases.
- Thermal detection thresholds are illustrative until standards review.

## 8. Next plan

| Version | Goal |
|---|---|
| v0.9 | Physical rover and solar-rig calibration: contact forces, motor Wh, soiling ratio, thermal camera |
| v0.9.x | More SLAM trials per condition; landmark factors varied one at a time; dynamic turns |
| v1.0 | Validated simulator, dataset and research release after licensing decisions |

---

## Repository contents

This repository holds the **report, screenshots and rendered images** only. The simulator source, raw datasets, Isaac Sim binaries, third-party model weights and raw weather data stay private and external. See the licence review in the release package for the reasons.

```
README.md        ← this report
docs/img/        ← screenshots and Isaac Sim RTX renders
```

*Weather data credit: European Commission JRC PVGIS 5.3, EUMETSAT CM SAF SARAH3, ERA5 and NASA POWER. Rendered with NVIDIA Isaac Sim 5.1.*
