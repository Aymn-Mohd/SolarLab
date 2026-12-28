# SolarLab | Rover and drone inspection in Isaac Sim

[Watch online](https://solarlab.aymnmohd.me/) · [Download the film](https://github.com/Aymn-Mohd/SolarLab/releases/download/overview-v8/SolarLab-YouTube-v8.mp4)

What can a solar inspection robot see that a power meter misses? Ride with the Ratel X rover, fly over three solar parks with the Kestrel 7 drone, and compare their camera and LiDAR views. Follow the electrical output of a 12-panel string as sunlight changes and dust collects on the glass.

## Chapters

- **00:00** SolarLab and the inspection problem
- **00:16** Three solar parks side by side
- **00:26** Rover cameras, depth and LiDAR
- **00:37** Drone surveys
- **00:47** Synchronized airborne sensors
- **00:57** Sunlight and atmospheric haze side by side
- **01:09** Soiling, washing and energy
- **01:19** A day in Dubai with three panel conditions
- **01:32** Reading the power loss at noon
- **01:42** Mapping with LiDAR and RGB-D
- **02:02** Building a coloured 3D map from the drone
- **02:12** Recognising the same row
- **02:22** Detecting meter drift with SolarFusion-MM
- **02:34** Does a night clean pay off?
- **02:46** Website, code and credits

The site comparison shows the Sand and Europe rover routes at simulation speed and Agrisolar at 2.96× speed. The daylight panel views match the simulated sun angles at the displayed hours. Dust grains are visual proxies. The Sand scene uses 550 W panel geometry. The readings are maximum-power values for a separate string of twelve LG400N2T-A5 modules. They are model outputs, not readings from the rendered glass.

The drone RGB-D map back-projects the colour and axial depth images with the camera intrinsics, then uses recorded simulator poses to register points in a shared frame. Only depths between 0.4 and 15 metres are retained. The rotating map is a reconstruction from simulation, not an independent estimate of flight position.

The aerial survey replay shows three waypoint flights at simulation speed. The lower panels are still images at 20 seconds. In the next chapter, all four views share a 10 Hz simulation clock. One missing sample at 21.6 s is shown by holding the 21.5 s views for an extra 0.1 s. The Kestrel controller uses simulator position. The drone is an inspection platform. Cleaning decisions in this video come from separate rover and power experiments.

The electrical comparison holds sunlight and cell temperature fixed across conditions at each hour. Both dusty strings transmit 90% of the light on average. Uniform dust covers every cell. The lower-edge pattern concentrates the same loss on two to four cell rows per panel. At noon the simulated DC losses were 10.3% and 52.6% respectively. These numbers depend on the assumed pattern and cell wiring. The graph uses a cell-resolved model, separate from the simpler uniform soiling-ratio example.

SolarLab benchmark §5.1, Dubai, 21 June 2027, full72, development seed 100. Calculations use pvlib python, Holmgren, Hansen & Mikofski (2018) https://doi.org/10.21105/joss.00884
https://github.com/Aymn-Mohd/SolarLab/blob/main/docs/paper/SOLARLAB_BENCHMARK_REPORT.md

In a simulated season with a persistent +2% meter gain, three evenly spaced camera inspections recovered 99 kWh more than power-only scheduling. With healthy meters, those inspections cost about 3 kWh.

Rover footage and lighting sweeps come from SolarLab v1.0.0. The LiDAR map uses registered ROS 2 points and estimated poses. The coloured reconstruction uses recorded RGB-D frames and simulator camera poses. The place recognition figure measures reverse travel at noon. The lighting pair illustrates the same location, independently of that test. The SolarFusion-MM and cleaning examples come from the original experiments.

All results are simulated. Dust appearance is uncalibrated. Hardware calibration remains future work.

## Code and results

SolarLab by Ayman Mohammed
https://github.com/Aymn-Mohd/SolarLab
https://github.com/Aymn-Mohd/SolarLab/blob/main/docs/reports/vpr-two-way.md

## Asset credits

UGV Ratel X by FLIGHTCLUB, scaled and reoriented for SolarLab
https://sketchfab.com/3d-models/ugv-ratel-x-e36e98026ccc4ced8c62bac33ee2fa5c

Solar Farm HD by Adroneltd, scaled and levelled with rebuilt panels
https://sketchfab.com/3d-models/solar-farm-hd-dfd12813fbdb4c23b895407ca7b0aaf2

Both models are licensed under CC BY 4.0
https://creativecommons.org/licenses/by/4.0/

Full map and asset credits
https://github.com/Aymn-Mohd/SolarLab/blob/main/maps/CREDITS.md

Kestrel 7 procedural airframe and RTX sensor replay by SolarLab. Additional adapted assets from Romea / CropCraft (Apache 2.0), Poly Haven, tevy.dev and Kenney (CC0).
Original instrumental score generated with OpenAI Sound.
