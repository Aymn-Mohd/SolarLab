# SolarLab Studio 0.4.0

An offline, synthetic solar-farm and rover experiment. This is a browser simulator with an independent command-line runner. It can be used without the original research repository, GPU server or a network connection.

## Install and open

1. Unzip the release in a writable directory. Open **SolarLab-Studio.html** in a recent desktop Chromium browser with WebGL 2 and hardware acceleration enabled. On macOS use Finder → Open With → Google Chrome, or double-click to try your default browser. No server or account is required. The single HTML includes its scripts and licence notices.
2. If the 3D panel reports that WebGL 2 is unavailable, enable browser graphics acceleration and restart the browser. You can still run electrical experiments. If downloads are blocked, allow downloads for this local file. Use the CLI below on headless machines.
3. The clock starts paused. Click **Run**, select a speed, or advance by **+1 s**. Simulation seconds are independent of frame rate. Slow devices can run below the requested rate. Leaving the tab pauses the clock. **Restart** clears interventions and returns to the initial configuration. Save first.

## Five-minute tutorial

* In **Weather**, press **Clear**, then **Overcast** while paused. Power changes immediately. Generated energy changes only when time advances. Press **Broken** and run at 30× to watch moving cover reach different modules. The same cloud field drives shading and electrical calculations.
* Use **Orbit** to drag, right-drag to pan, scroll to zoom. In **Free flight**, click inside the viewport, drag to look, use W/A/S/D and E/Q to ascend/descend. **Follow** tracks the rover. **Rover** looks north from its mast. Orbit resets the view. Click a panel or use the panel selector below the chart.
* Compare the three traces. Clean glass sets SR to 1 at the current light. Clear sky removes the cloud layer at current SR and recalculates cell temperature. Differences overlap. Do not add them. Cloud effect in the interface is actual minus clear sky. The CSV reports the opposite sign as a shortfall.
* Click **+5 pp dust** to add five percentage points of loss. **Wash array** resets surface deposition. Set rain to 60 mm/h and run for 361 seconds from dry conditions to cross 6 mm. Soil, wind and moisture change future deposition. Wind also changes cell cooling and moves clouds.
* In **Farm** choose date, decimal local hour (13.5 means 13:30), fixed UTC offset, site, array dimensions, pitch, south-facing tilt, rating, initial nominal dust and seed. Enter a seed of at least 5. Use **Generate farm**. In **Mission**, configure speed, battery, drive, idle and payload loads, start delay and passes. Both Apply buttons use all fields and start a fresh run. Only weather changes take effect immediately. Insufficient energy stops movement at battery exhaustion. Export or save the previous run first.

## Reproducibility and export

**Generate dataset** pauses and downloads a ZIP computed from time zero. By default this covers 600 seconds at a 10-second reporting interval, including time zero and the final endpoint. The default farm yields 61 samples, 366 row records and 4,392 panel records. In **Export** set a duration and interval or use **End at current time** to export the elapsed run only. The effective end is at least the current clock. Beyond recorded changes, the last weather settings persist. Events between samples are included in the integration. Maximum duration is 86,400 seconds and maximum panel records are 350,000. Increase the reporting interval for large sites.

**Save experiment** stores the configuration, ordered changes, elapsed time and requested export settings in JSON. **Load JSON** reconstructs state deterministically and resumes paused. The chart starts at the restored time. Loading a ZIP's extracted experiment.json reconstructs its final state. Long replays can take a while. Use the CLI for bulk work. The cold-start seed fixes the cloud field and row rates. Different seeds may share the same regular geometry. Group paired experiments together and separate parent seeds before training. No random panel or time split.

Run the included independent verifier with Python 3.10+ and no additional packages:

```bash
python3 verify.py example.zip
```

It checks payload hashes, row and panel joins, SR identity, reference row, battery accounting and energy totals. SHA-256 checksums detect accidental changes. They are not signed authentication. Only load trusted experiments.

### Tables and joins

Each archive contains UTF-8 CSV with headers, period decimals and a run ID. Join farm and mission on (run,t_s), join rows on (run,t_s,row), and panels on (run,t_s,panel_id). Look up panel_id in layout.json under panels.id. Times are elapsed seconds and UTC ISO timestamps. Add config.offset hours to obtain the displayed local time. No DST adjustment.

| File | Meaning |
| --- | --- |
| experiment.json | Version, initial settings, ordered timed patches/actions, duration and reporting interval |
| layout.json | Panel centers (m east, north, up), row and column, waypoints, route segments and distance |
| farm.csv | Solar angles, cloud/weather inputs, irradiance, instantaneous W, cumulative AC Wh, clean-glass and cloud-free comparisons |
| rows.csv | Row SR, mean cloud weight, mean plane-of-array irradiance, DC and inverter AC W, cumulative AC Wh |
| panels.csv | Module cloud weight, direct transmittance, DNI, DHI, incident POA W/m², cell °C, true SR, clean and dirty DC W |
| mission.csv | Kinematic position, yaw in radians from east toward north, corridor (−1 outside), travelled m, consumed and remaining Wh, status |
| manifest.json | Model version, run ID, geometry hash, counts, final energies, units and payload SHA-256 digests |

Values are simulation truth. There are no physical meter readings, sensor noise, image data or observed SR labels in this export. Do not train a predictor using truth columns as if they were observations. Do not sum cumulative Wh over time. Use the last value minus the first. The archive preserves 1-second integration even for sparse samples.

## Source installation and automation

The browser file stands alone. For development, unpack the separate source archive. The tested toolchain is Node 24.24.0, npm 11.21.3 and Ubuntu 22.04 x86-64. Dependencies are pinned in package-lock.json. Initial installation requires npm access or a populated cache. No Isaac Sim or Python dependencies are needed for the browser build or CLI.

```bash
npm ci
npm test
npm run build
node cli.js default sample.zip
python3 verify.py sample.zip
unzip -p sample.zip experiment.json > experiment.json
node cli.js experiment.json reproduced.zip
```

The browser build is dist/SolarLab-Studio.html. The CLI refuses to overwrite a dataset. Change config.seed in the JSON for another realization. Events are ordered objects, for example {"t":60,"patch":{"cover":100,"tau":4}} and {"t":180,"action":"wash"}. Use the full configuration from the archive. Valid ranges are in engine.js. Unknown fields and structural edits during a run are rejected. Use the same release and compare numerical tolerances across different JS engines. The bundled test suite covers geometry, power, weather, integration, actions and joins.

Optional numerical check: install pvlib 0.16.1, NumPy 2.3.5 and pandas 2.2.3 in an isolated Python 3.12 environment, then run python validate.py. For browser QA, install playwright 1.66.0 in an isolated environment, run playwright install chromium --only-shell and python smoke.py after npm run build. QA writes evidence under ../runs/studio. The repository helper qa.sh uses the ZBOX-specific QA environment.

## Model boundaries

* Solar angles are calculated from Julian time, declination and equation of time. Geometric elevation, sea-level Ineichen irradiance and user-specified Linke turbidity are used. The time loop does not read prior power tables, forecasts or frames.
* A seeded, periodic 512 m noise field represents a single horizontal cloud layer 120 m above ground. Each module projects a ray toward the sun and samples the wind-advected field. Cover controls approximate area. It is not a prescribed local loss. Beam transmission is exp(−weight × optical depth / max(0.04, sin elevation)). Diffuse light is clear DHI × (0.5 + 0.5 × transmission) plus 32% of intercepted horizontal beam. These are uncalibrated proxies. Patterns repeat in space. Ground reflections are isotropic. No series mismatch, electrical row shadows or terrain occlusion.
* SAPM open-rack glass/glass cell temperature uses a = −3.47, b = −0.0594 and ΔT = 3 °C. Module DC follows PVWatts with −0.0029/°C. All modules in a row inherit one SR. DC sums before the row inverter with nominal efficiency 96%. Clear and clean counterfactuals each recompute AC. The browser integrates one-second trapezoids in Wh. User interventions change the next interval without retroactively changing accrued energy.
* Row 0 is clean. Seeded row multipliers from 0.75 to 1.25 affect initial loss and deposition. Kimber-style accumulation uses configured pp/day × row multiplier × soil availability × (0.5 + wind/4) × (1 − moisture fraction). Gravel, sand and silt have factors 0.35, 1 and 1.6. Loss is capped at 30%. Rain is integrated by local day. More than 6 mm resets soiling and starts 14 days of grace. This one-day lab cannot test the whole grace period. A wash action is an external intervention without a brush-energy charge.
* The inspection robot is kinematic with 2 m headlands. Drive, idle and payload are constant W while travelling. Idle and payload are active during the start delay. Loads stop at completion or depletion. No traction, charging, cleaning or return-to-dock dynamics. Generated AC and rover battery Wh are separate ledgers.
* Studio uses a regular layout, geometric ephemeris and its own seed streams. It is separate from the frozen Isaac and thesis studies. It does not recreate their random layouts or labels. The WebGL scene is illustrative. Real equipment and local meteorological data are required before field claims.

## Distribution

This release is private. Obtain the project owner's permission before redistribution. Three.js and fflate notices are included in the HTML. No remote service, telemetry, cloud account or public hosting is required.
