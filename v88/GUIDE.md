# SolarLab Park Studio • 0.8.8-dev

Private dev handoff. Open SolarLab-Parks-Studio.html locally on the Mac. Select a park and seed, choose a growth stage on the farm, drag to orbit and scroll to zoom. Drive starts the inspection. Follow and Rover attach the view to the vehicle. Glass frames an exposed module. Dust pulse releases representative grains, Wash removes retained material, and airborne particles can deposit again. Export saves a local JSON observation log. Raw Isaac captures are in the per-park folders. The HTML uses a WebGL proxy with downsampled ground maps, not Isaac.

## ZBOX desktop

From /home/aymnmohd/Desktop/SolarLab-72h/SolarLab use one of these commands with the GPU free. The native interactive viewport is on the ZBOX display. A normal Mac SSH terminal can run headless checks with --check appended, or launch a headless recording.

    bash studio/isaac-park.sh dubai
    bash studio/isaac-park.sh tracker
    bash studio/isaac-park.sh europe
    bash studio/isaac-park.sh agrisolar

## New isolated run

Check that the Mac .usage-hold/TRIGGERED and project runs/usage-hold/PAUSED are absent first. Use the installed environments on the ZBOX. This source snapshot depends on those environments, the locally cached URDF, Poly Haven assets, pvlib and the existing ORB-SLAM3 and BoQ installations. It does not contain third-party weights. Run the following commands separately, checking exit 0 under runs/v3 before each next step. Replace trialA with a new ID for each attempt. Never launch overlapping GPU jobs.

    bash v3/launch trialA-layout .cpu/bin/python -m v88.layout --preset agrisolar --seed 100 --stage mature --out data/v88/trialA-layout
    bash v3/launch trialA-site bash v88/prepare.sh data/v88/trialA-layout data/v88/trialA-site
    bash v3/launch trialA-rtx bash v88/run.sh trialA data/v88/trialA-site data/v88/trialA-rtx --video --pilot 201
    bash v3/launch trialA-web bash v88/web.sh data/v88/trialA-web data/v88/trialA-site

Use fresh destinations. The ready.sha256 and audit.json files mark finished steps. Restart only incomplete steps under new names. Default capture is the settled state. Set STATE=clean or STATE=washed on the prepare job to render a control. WEATHER accepts a JSON object with wind, cross, retention, aod and cloud. The fixed solar snapshot is independent of the advancing rover clock.

## Reading the data

layout.json contains the generated geometry and the hourly electrical experiment. weather.json is the separate 570 W/module live dust proxy with a clear, settled and washed state. The live comparison uses each layout’s local clear-sky day and a row inverter, with direct-beam cloud and aerosol attenuation. It does not combine those losses with another soiling law. The offline hourly study and the live proxy are separate estimates. Do not infer crop yield, calibrated weather or physical field accuracy.

summary.json links the analytic channels by layout hash, relative clock, IDs and camera poses. 000.npz includes arrays from the first observation. Full analytic sequences stay under each ZBOX site's sensors directory. Crop envelopes, thermal contrast, GNSS, encoders and power readings are synthetic. RTX uses instanced plant geometry. The vehicle is a kinematically replayed URDF, without suspension or tire dynamics. Displayed trajectory validity requires at least 90% tracking, one map, no resets, a completed run and a plausible path length. Invalid estimates retain tracking diagnostics. No main-study or sealed-seed conclusions follow from the pilots.

## Pilot boundaries

The sealed ZBOX scene directories are under data/v88/verified2 and captures under data/v88/rtx2. Each key has the form agrisolar-100-mature. A 201-frame run covers 4 m on the first interior straight corridor, beginning 1.55 m along the local row axis. This is neither the entire route nor a turn test. The desktop rover loops along the straight section. BoQ uses nine forward images as a gallery and nine new renders 0.24 m to the side. The preliminary tracker-100 capture with a wider fence margin is excluded. Four seed-100 movies are included.

The 550 W hourly shade study uses a generic central inverter and site-specific clear sky. The independent 570 W live inspection proxy uses that same solar input with prescribed injection, panel transmission and a separate row inverter. They have different output magnitudes. The hourly study includes fixture shadows. The live proxy does not include those shadows. Crop light is supplied by the hourly study and is not a forecast of growth or harvest. Geometry represents plant envelopes for sensors and procedural leaves in Isaac. No torque tubes, full dynamics or field calibration are claimed.

The irradiance table uses the preset's local standard hours, while the short kinematic clips use a common synthetic ROS time origin with 50 ms camera spacing. The clips hold solar noon fixed. The point clouds and thermal arrays in the NPZ files are separate 2 Hz analytic snapshots. Device memory is sampled over the entire GPU at 250 ms. Validation on the ZBOX RTX 4070 Laptop cannot certify an RTX 3050.
