# SolarLab v0.8-dev • Dust Studio
Private research build, Dubai, 14 December 2026. Separate from the unchanged v0.8-dev farm and v0.7 campaigns.

## Try it
Open SolarLab-Dust-Studio.html in a WebGL2 browser offline. Pick 6× to settle faster. Compare the gold clean trace with the green DC trace. Wash glass, choose Night then Noon, or change cloud and aerosol independently. Reset and reverse east wind before pressing Play. New source settings require Apply source & restart. Choose Ground view and Rocky ground to compare with bare sand. Orbit, zoom and pan with the mouse. Select a panel for its own power and deposit map. Save state and Restore preserve the integrator. Export data gives the selected RTX observation or live JSON. Chart history is a display sample, not a fixed-rate time series.

The Isaac RTX captures tab is a fixed-camera gallery, separate from the free WebGL camera. SolarLab-Isaac-Dust.mp4 shows the actual headless render. It holds key states and advances from 1× to 10× after 20 simulated seconds. The ground shots return to the deposited state. Measurements appear below the raw pixels.

From a ZBOX desktop terminal with Isaac Sim 5.1 installed and the GPU free, run

    cd ~/Desktop/SolarLab-72h/SolarLab
    bash studio/isaac-dust.sh --rocks

Omit --rocks for flat ground. Play/pause advances through the generated states. Clean, Settled and Wash jump to recorded instants. Use Toggle rocks and the viewport navigation controls. Direct execution uses the project GPU lock and session-layer edits. Set ISAAC_PYTHON to the absolute Isaac python.sh path if needed. Window construction and state jumps were tested headless. No visible window was launched for this extension. The desktop command replays a seeded simulation. Live parameter changes run in Dust Studio.

## Reproduce
Extract dust-demo.tar.gz into a fresh directory and work from its root. Precomputed inputs are included. Tested with Node 24, Python 3.10 with NumPy 1.21.5 and OpenCV 4.5.4, pvlib 0.16.1 in an isolated environment for rebuilding site.json, imageio-ffmpeg 0.6.0 for movie encoding. Isaac runs only in its own Python. Use an isolated browser-test environment with Playwright Chromium for qa.py. No user data or remote compute is needed.

    mkdir -p .local
    npm --prefix studio ci --offline
    python3 -m v8.dust.rocks
    node v8/dust/test.mjs
    node v8/dust/export.mjs repeat
    cmp data/v8dust/{synced,repeat}/summary.json
    node v8/dust/build.mjs kit3
    python3 v8/dust/qa.py

Offline npm requires a populated local cache. With an empty cache, install the pinned packages with npm ci in studio. Optional site refresh runs python v8/dust/site.py with pvlib. To render a fresh sequence on a free local GPU, use a new capture name every time.

    DUST_PROFILE=repeat bash v8/kit.sh v8/dust/isaac.py repeat-rtx --sequence
    node v8/dust/build.mjs repeat-rtx
    python3 v8/dust/replay.py repeat-rtx

The exporter accepts a third argument, a JSON file such as {"seed":101,"wind":-0.35,"aod":0.2,"cloud":0.1}. Use new profile names. The layout remains the flat seed-100 reference. CLI checkpoint example for the default run

    node --input-type=module <<'JS'
    import {Dust} from './v8/dust/engine.mjs'
    import fs from 'node:fs'
    const read=p=>fs.readFileSync('data/v8dust/'+p+'.json','utf8')
    const sim=Dust.restore(JSON.parse(read('site')),read('synced/checkpoint'))
    while(sim.state.tick<180||sim.state.air.length)sim.step()
    console.log(sim.read().panels.r001_p001)
    JS

## Assumptions and measurements
Seed 100 injects 4,096 weighted representatives over six seconds above three modules on the 25° tilted farm. A representative stands for 220,000 equal spheres of density 2,650 kg/m³. Uniform 20–44 µm diameters, synthetic concentration, 0.18 m/s east wind, 0.88 sticking probability. ENU metres, 30 Hz, analytical Stokes relaxation, buoyancy and gravity. Swept front-face intersections choose the first tilted pane hit. Rejected impacts go immediately to ground. Escaped and washed material have separate sinks. Every fourth trajectory is shown with an enlarged 12 mm marker. No CFD, resuspension, splash, or empirical optical calibration.

Local grain projected area and mass are deposited into 16 × 32 cells per module. Mean exp(−projected area / cell area) multiplies clean DC once. The material is a display proxy of this same map. No Kimber stacking. The main Studio retains its own Kimber and legacy modes. Clean power uses 570 W nameplate, fixed 25°C ambient and 2 m/s cooling wind, a temperature correction and the Studio inverter per row. The particle wind control affects transport only. No string mismatch or brush energy is inferred.

Dubai noon, 15 Feb 2027, reference DNI 773.56 W/m² and diffuse 155.13 W/m². Direct normal irradiance is DNI_ref × exp(−pvlib relative air mass × extra aerosol optical depth) × (1 − cloud beam loss). Noon air mass 1.281243. Other elevations sample a 0.1° table. This is a controlled sensitivity experiment with constant reference flux and azimuth. The diffuse channel remains separate. Both go to zero at and below the horizon. Electrical SR then has no value. No Mars irradiance constants.

At 64.9 s, 47.12978 g emitted equals 40.58830 g on glass plus 6.54148 g ground within 1.1e−16 kg. No airborne or outflow remainder in the default run. Panel r001_p001 lost 37.34 W, from 473.40 to 436.06 W. Full wash recovered 473.40 W. Row 1 went from 5680.81 to 5565.81 W and back. Farm AC went from 27311.48 to 27201.61 W and back. Integrated AC 490.5933 Wh remains unchanged across the instantaneous wash. json summary mass is kg, electrical power W, AC energy Wh, time s. Tests include dark, zero source, opposite winds, outflow, zero retention, cloud, aerosol, partial wash and exact restart.

The optional Golombek-style placement target F(D) = k exp[−(1.79 + 0.152/k)D] uses diameters in metres and F=0 for k=0. Bins use differences in cumulative area over 0.06–0.52 m. Smaller and larger stones are excluded. Seed 100, k=0.13, 28 m² patch, 125 placements, 198 rejected attempts, 8.095% target and 7.983% nominal disc coverage. Placement rejects overlaps, fixtures, an approach margin and the 1.1 m clear lane. Mesh silhouettes differ from nominal discs. This is a visual stress test, without wheel collisions, geological interpretation or crater chronology.

## Evidence
summary.json contains six electrical states. capture.json records pose, fixed exposure and displayed counts. checks.json records mean absolute RGB differences on the panel ROI and the ground pair. The RTX clean repeat differs by 0.96 levels, settled by 30.32 and washed by 1.51 on an 8-bit scale. The wash restores electrical output exactly. Temporal rendering noise remains. 247 source states, 361 decoded presentation frames, 36.1 s. Headless capture took 56.51 s on RTX 4070 Laptop. Peak sampled device-wide memory 2313 MiB, process peak RSS 4898088 KiB. No RTX 3050 or field validation. Keep the source and asset notices with the private bundle.
