# SolarLab v0.8.7-dev · private ZBOX handoff

Open SolarLab-Results.html offline to inspect corrected historical v0.8.5 tables. The E2 by scene tab separates plain rows and service equipment. See CHANGES.md for optimization comparisons. The last section is the original Phase A record. The singleton MPPT issue described there was fixed in Phase B.

The viewers folder contains three independent WebGL pages. The fast copies enable instancing and the lower-density terrain mesh. The stock copies retain the original defaults. Open SolarLab-Studio-fast.html to configure a farm and export observations. SolarLab-Dust-fast.html runs the interactive dust demo with stored Isaac controls. SolarLab-Replay-fast.html shows the analytic replay. Watch Isaac-Dust.mp4 for actual RTX output with the fast PNG profile. For the four distinct park scenes use the separate v0.8.8-dev handoff.

## ZBOX checkout

From the desktop use the project root below. The visible launch requires the active ZBOX display. Use --check from SSH for the headless verification.

```bash
cd ~/Desktop/SolarLab-72h/SolarLab
bash studio/isaac-park.sh agrisolar
bash studio/isaac-gui.sh --check
```

Before each job check .usage-hold/TRIGGERED in the Mac project and runs/usage-hold/PAUSED on the ZBOX. Stop if either exists. After a usage reset continue automatically from the last verified checkpoint once both are clear. A direct user pause overrides that rule. Keep only one GPU run active. All examples use existing local dependencies. Use a new tag for every launch. Inspect the log and require exit 0.

```bash
cd ~/Desktop/SolarLab-72h/SolarLab
tag=v87-demo-$(date +%s)
bash v3/launch "$tag" bash v8/run.sh demo --stream --seed 100 --fast-npz --out "$PWD/data/v87/c/$tag"
~/.local/bin/tmux ls
tail -n 10 "runs/v3/$tag.log"
cat "runs/v3/$tag.exit"
```

To resume an interrupted demo, repeat with a fresh tmux name but the same --out path, code and configuration. For sealed comparison jobs use fresh output trees. A finished session alone does not establish success.

| Purpose | Command from checkout, replacing UNIQUE |
|---|---|
| Compact offline ROS comparison | bash v3/launch v87-ros-UNIQUE bash v87/export_gate.sh ros-UNIQUE |
| Twin compact vs loose | bash v3/launch v87-twin-UNIQUE bash v87/ros_gate.sh |
| Fast PNG dust | bash v3/launch v87-dust-UNIQUE bash v87/dust_render.sh dust-UNIQUE --fast-dust |
| Full, repeat and streamed RTX | bash v3/launch v87-tile-UNIQUE bash v87/tiles_gate.sh tile-UNIQUE |
| Stock vs cached ORB on 201 saved frames | bash v3/launch v87-orb-UNIQUE bash v87/orb_gate.sh orb-UNIQUE |
| Exact retrieval check | bash v3/launch v87-reuse-UNIQUE bash v87/vpr.sh reuse-UNIQUE |
| WebGL build and offline QA | bash v3/launch v87-web-UNIQUE bash v87/web.sh web-UNIQUE |
| Offline clean build | bash v3/launch v87-clean-UNIQUE bash v87/clean.sh clean-UNIQUE |

## Dependencies and scope

source.tar.gz contains the tested local Git export listed in SOURCE_COMMIT. It excludes third-party binaries, private weather data, model weights, Kit and the ORB vocabulary. Use v87/cpu.lock with uv and Python 3.12, v8/setup.sh for the separate Ubuntu USD environment, and npm ci --offline inside studio with the local npm cache. The clean check uses the ZBOX caches, system Python scientific modules and two existing local fixtures whose SHA-256 hashes are in evidence/clean2.log. It rebuilds the browser app, reproduces the 120-frame mission history and mature seed-100 agrisolar layout, and runs 64 Python tests. The first clean attempt lacked the TMY and reference fixtures. These are now staged explicitly. No external weather file is included. The source archive alone does not install Isaac or ROS. Build the optional binary vocabulary locally with bash v87/build_orb.sh against the pinned ORB checkout. Never use a vocabulary from an untrusted source.

Turn masks use --compact-masks, with v87.storage.read_mask accepting either format. For ROS use --compact-recording, --export-loose, --large-mcap and --no-cdr-hashes as needed. Only the live twin has --headless and --fast-discovery. For the benchmark-compatible retrieval profile use --reuse-model with a fresh VPR_RESULTS directory. Avoid --batch32 for exact comparisons. The --atlas experiment requires a packed bank. The default fast PNG command above avoids the atlas contrast change. Older code and results remain available in their original release archives.
