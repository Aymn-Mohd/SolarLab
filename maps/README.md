# SolarLab Maps RC4 (Final Revision)

Private local build • synthetic data • seed 100

Baseline: `sand` 576 modules in 12 rows, `europe` 10,824 modules in 24 rows, `agri` 200 modules in 5 rows. Rover is UGV Ratel X. Weather can be real-time Open-Meteo + CAMS (`--live-weather`, `--live-hour 0..23`). `maps/samples.mjs` accepts RC3/RC4 counts and still recognises legacy RC1 inputs (60/90 modules). Some sections below were written for RC1, so their older figures (for example the 60-module sand and 90-module agri layouts) are historical. All data are synthetic and unvalidated against physical hardware.

Open **SolarLab-Studio.html** directly on a Mac with a WebGL 2 browser. No server or internet connection is needed. Select the park, then the physical row and module ID. Double-click visible glass to focus that module. Drag to orbit, right-drag to pan, scroll to zoom. Drive follows a route. WASD and arrows let you steer after clicking the view. Drive retraces a manual detour. Use Reset to start again. The two smaller parks use one inspection lane, Europe uses a 31-lane route. Studio steering uses conservative clearance tests. It does not run PhysX.

## Getting data

* **Europe-all-panels.csv** has the 10,824 simulated modules at dusty noon. **Europe-24-rows.csv** has 24 corresponding row totals. **Europe-24-example-panels.csv** records the first module in each row across 24 hours. Physical row 1 corresponds to the zero-based row key 0 and panel r000_p0000. Physical row 24 has key 23. Counts differ between rows.
* **hourly** has each map's 24 panel files, rows.csv, row-energy.csv and one-panel-per-row.csv. Join by map, stage, layout hash, hour, row and panel_id where applicable. Keep the manifest with each folder. Hourly panels use the deposit pattern of the dusty snapshot. Synthetic row DC is the sum of individual module DC. AC is converted separately by row. Each row-energy entry is the sum of hourly power times one hour. These are local-hour scenario sweeps with constant atmospheric and surface conditions, not measured days.
* **snapshots** contains clean noon, night, cloud with aerosol, a pulse spread across one module per row, rain at 30 mm/h for 60 seconds and full wash. It includes all four crop stages. The different cases are controlled experiments. Particle elapsed time and solar hour are independent. The cloud case combines two changes. Panel IDs and positions remain stable. Panel index follows the catalogue and on Europe the USD instancer. Table and tier only apply when present. String tags describe geometric grouping, not surveyed wiring.
* **Row panels CSV**, **Rows CSV** and **All panels CSV** save the current state. **24 h dataset** generates a ZIP from the current sun model, weather settings and retained material. Airborne particles and new rain are paused for this calculation. **Export observation log** includes selected-panel and row readings, changes and particle events. Switches of map, crop stage or seed reset the trial. The hour slider preserves deposits, mission progress and energy. Driving and dust playback advance simulation time. Rain acts only as time advances. A wash removes retained material. Particles still falling can land afterwards.
* DC, clean DC and AC are watts. SR is the ratio to the same module or row under the same sun, shade and temperature with clean glass. It is blank at zero clean power. Transmission is still defined at night. Mass is kg, module-plane irradiance W/m², cell temperature °C, positions ENU metres, solar hour local. Row AC is a synthetic inverter result. The snapshot module and row CSV files are simulated values without meter noise. Sensor row_dc adds seeded 0.3% meter noise. There are no physical panel meters in this release.

## Assumptions

Europe uses a 210 m assumed scan width. The module pitches are about 1.328 by 0.794 m. Built widths and lengths average about 1.308 by 0.774 m after gaps. The geometry supplies 128 tables, 10,824 modules and 1,752 posts. The previous 72-module European test layout supplies sky metadata only for the electrical experiment. Its readings are excluded. On the other maps the panel nameplate assumption is 550 W, on Europe 225 W.

Hourly beam shade uses four samples per panel against other panels, including neighbouring rows. Additional optical depth attenuates direct light with relative air mass, cloud attenuation acts on the remaining beam, and diffuse light is separate. The thermal proxy uses ambient 25 °C, wind and incident power. DC scales with irradiance, temperature and optical transmission once. There is no string mismatch, measured wiring, surveyed nameplate, crop yield, diffuse obstruction, building shade or field calibration. Rain washes exponentially with an assumed 5 mm scale. The representative population has 4,096 parcels, 220,000 grains each, sizes 20–44 µm. Emission is near selected glass. Retention, transport and optical coverage are experimental. Studio shows aggregate tints. Native points exaggerate airborne grain size and show deposits by area. Dust quantities should not be interpreted as measured site loading.

## ZBOX

The local installation uses Ubuntu, the existing Isaac Sim 5.1 environment, Node 24, USD Python, ROS 2 Humble and the local overlay. Run from /home/aymnmohd/Desktop/SolarLab-72h/SolarLab. Launch a window from the ZBOX desktop. Only run one Isaac command at once. Exit 75 means stop and check the usage hold or GPU lock. Never terminate someone else's session.

```bash
bash studio/isaac-map.sh europe
bash studio/isaac-map.sh sand
bash studio/isaac-map.sh agri
```

The window drives the URDF kinematically. The live pulse starts on three selected modules, with a wash at 30 s that scavenges remaining airborne parcels to ground. The terminal prints METERS. Use --weather clean, dust or wash for frozen comparisons. Optional --hour 12 --cloud 0.2 --wind 0.18 --aod 0.1 --rain 10. The headless default with --out is frozen dust. Sunlight is fixed at the selected local hour. Live IR, LiDAR and SLAM are separate analytic exports. The USD map selector reloads state. A separate dynamic contact test uses a simplified 31 kg body with four driven wheels. It does not validate the URDF dynamics.

For SSH or a fresh local verification, use a new output name. Run in order and wait for each command to finish. For longer tests use bash v3/launch with a unique job name and check its log and exit file under runs/v3. Check both usage guards first.

```bash
cd ~/Desktop/SolarLab-72h/SolarLab
test ! -e runs/usage-hold/PAUSED || exit 75
run=runs/maps/check-$(date +%s)
mkdir "$run"
inp=data/maps/rc3/inputs.json
node maps/samples.mjs "$inp" "$run/cases"
node maps/days.mjs "$inp" "$run/day"
cp "$inp" "$run/inputs.json"
node maps/web.mjs "$run"
.local/v8/bin/python -m maps.validate
bash maps/sensor_test.sh "$run/observations" "$run/cases"
bash studio/isaac-map.sh europe --out "$run/europe" --pilot 6
bash v85/gpu.sh maps-drive-$(date +%s) maps/drive_farm.py data/maps/rc3/SolarLab-Maps.usda --map europe --out "$run/patrol"
.local/v8/bin/python -m maps.check_run "$run/patrol" "$run/europe"
```

Replay the existing local ROS recording with the following commands. In RViz2 set the fixed frame to map and add /solarlab/lidar as PointCloud2 with decay time 20 s. Set the ROS domain and localhost settings by sourcing the same environment on both terminals.

```bash
source twin/env.sh
ros2 bag play runs/maps/rc/obs5/ros/europe
```

## Sensor evidence

Unpack sensors-and-ros.tar.gz for each map's 36 analytic snapshots at 2 Hz, 7 m of motion, and a replayable MCAP. In each sensors directory, summary.json maps IDs and timestamps to poses. NPZ contains nav, side and inspection RGB, depth (divide by 5,000 for metres), thermal (divide by 100 for K), instance and semantic images, LiDAR XYZI and labels, horizontal scan, IMU, GNSS ENU, wheel radians and noisy row watts. The 160×120 inspection camera looks up 20° or 55° under the elevated farm. Camera range is 6 m or 12 m for agri, LiDAR 6 m. Shapes approximate objects with boxes. Analytic streams are separate from 20 Hz RTX RGB-D. Both use the frozen dusty noon snapshot. They are not simultaneous measurements.

The 3D map uses encoder and gyro prediction with point-to-plane local ICP. There is no loop closure. The initial point matcher drifted 2.28–3.05 m RMS over 7 m. A strict rejection test rejected every correction. Wheel/gyro alone gave 0.025, 0.131, 0.025 m RMS for sand, Europe and agri. The retained ICP demo gave 0.286, 0.302, 0.457 m respectively. Odometry alone did better on these routes. Estimated transforms are published on /tf. Pose truth is used for evaluation. The previous RViz clip is identified separately and predates route repair.

Thermal comparisons put the original at left and an injected +8 °C compact spot at right. Tests use a 3 K local ring contrast and three connected pixels. Three simulated controls were detected. Across 324 unmodified images there were three false regions. The controls were used in development and have no claim to field accuracy.

All prior releases remain separate. This is a private candidate for the existing installation. Source and map snapshots require that installation, including local USD references and external assets. Source code is MIT (root LICENSE). Third-party assets, weather feeds and external software keep their own licences. See CREDITS.md and docs/licences.md.
