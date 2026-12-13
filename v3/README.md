# SolarLab Energy 0.3

A local, offline-capable simulator for synthetic row soiling, PV output and energy-aware mission decisions. Start in this extracted folder. Read report.md for results, DATA_CARD.md for scope, PROTOCOL.md for the frozen comparisons and HARDWARE.md before using measured logs. Open replay.html locally for four actual RTX tracks. No server or internet is needed at runtime.

## Linux CPU quick start

The bundled wheelhouse targets CPython 3.12 on Linux x86_64. Ubuntu 22.04 was tested. Provide uv and user-managed Python 3.12 or use an existing Python 3.12 venv and pip. Use a new destination for every run. No root access is needed.

```bash
bash v3/preflight.sh
UV_OFFLINE=1 bash v3/install.sh "$PWD/.env"
export PATH="$PWD/.env/bin:$PATH"
cd /tmp
solarlab run my-farm --seed 1620 --policy weekly
solarlab verify my-farm
solarlab snapshot my-farm --policy weekly --day 45 --hour 12
```

Alternative installation from this folder: python3.12 -m venv .env, then .env/bin/python -m pip install --no-index --find-links wheels -r experiments/v1/cpu.txt solarlab-energy==0.3.0. Set PATH as above. The wheel installs solar, sim and configuration assets. To change settings copy v3/farm.yaml to your own file and pass --config /absolute/file.yaml. Run solarlab --help. Policies are none, fixed, threshold, risk, price, planner, weekly, targeted, random, gru and oracle. The demo uses a 5% loss threshold, the frozen scheduling comparison uses 1% selected on separate dev seeds. Weekly and targeted measurements are noisy simulated proximity readings. They are not physical measurements or synthetic CNN predictions.

Python from the installed environment:

```python
from solar.io import BASE, export, reload
from solar.loader import Dataset
cfg = {**BASE, "seed": 1621}
print(export(cfg, "planner", "run-1621"))
print(reload("run-1621"))
ds = Dataset("/absolute/path/to/SolarLab-0.3")
print(ds.power(300).head())
print(ds.paired("300/dry/none-45-12", truth=True).head())
```

From the release folder run python v3/baseline.py /absolute/path/to/SolarLab-0.3. This reads the independent validation rows and checks image decoding. Dataset(...).verify() streams each file against its digest. The simulator refuses sealed seeds. A deployment snapshot is a JSON exchange boundary. Regenerate it locally after moving output folders because the Isaac texture paths are absolute.

## Optional Isaac and ROS

On a GPU host with an existing functional Isaac Sim 5.1 standalone installation set ISAAC_PYTHON to its absolute python.sh. Run bash v3/preflight.sh gpu, then bash v3/rtx.sh /absolute/path/to/my-farm/weekly-45-12 smoke. Replace smoke by full for all poses. One GPU worker only. New captures retain raw PNG, NPY depth and mask, JSON transforms and stable IDs. v3/isaac.py consumes exported geometry and environment. Small south-facing portrait arrays are the verified geometry. The initial pilot used private libraries during a driver mismatch. The ZBOX now reports a matching system stack. The launcher selects the native path when available. The portable package deliberately omits those binaries. Never change system drivers as part of setup.

For ROS 2 Humble use the host ROS Python with PIL and NumPy. Run bash v3/preflight.sh ros, then bash v3/ros.sh /absolute/path/to/my-farm/weekly-45-12 /absolute/new/bag 2. SQLite3 rosbag2 export, CDR byte comparison and local playback are tested. Topics /solarlab/rgb, /solarlab/depth and /solarlab/instance use sensor_msgs/Image (rgb8, 32FC1 radial metres and 32SC1). /solarlab/gt/pose is geometry_msgs/PoseStamped in map. /solarlab/pv contains observed row power and irradiance as JSON in std_msgs/String. Sensor stamp is solar epoch plus elapsed seconds. PV solar time stays fixed. This is a sampled data replay, not a live-rate TF, control or perception stack.

## Reproduction on the ZBOX

Use the original project root. Source and all datasets remain private there. The helper scripts require bash, ~/.local/bin/tmux, .cpu and .train. Study models are on CPU. Run bash v3/status.sh for jobs and bash v3/resume.sh for safe continuation. Live jobs and completed stages are skipped. Do not run v0.1 resume over the new release. For a new research reproduction, copy the source into an isolated folder with original v1 inputs, run v3/fit.sh with PYTHONPATH set to the root, use v3/vision.sh for image fit and calibration, and compare newly computed weights to the frozen hashes before treating it as the same confirmatory study. Train and CPU pins are under experiments/v1. Torch CPU comes from the PyTorch CPU index. Exact model files are included to avoid retraining variability. The research worktree uses tools/power.py, tools/batch.py, tools/expand.py from the initial simulator for original captures. The release wheel supports new scenarios without that worktree.

In the ZBOX root run PYTHONPATH=. .cpu/bin/python v3/verify.py --full for the full evidence gate and .cpu/bin/python -m pytest -q test_sim.py v3/test_release.py v3/test_hardware.py for regression tests. v3/confirm.sh checks the protocol and model hashes, resumes each completed paired seed, scores power and fusion, and verifies the freeze again. v3/controls.py reconstructs default-study shards. v3/archive.py builds the initial sensor index and v3/extend.py validates the completed expansion. Use a fresh output tree for regeneration, not a published dataset copy. v3/grid.py handles the secondary comparison. All jobs write step logs and status markers in runs/v3. SolarLab is a simulator, not a physical robot controller.

## Portable visual inference

Use the offline CPU environment from the extracted software folder. For the image-only estimate run
```bash
python v3/predict.py --hour 12 sample/first/crops/0008-r001_p001.png
```
For fusion add --ratio followed by the measured row/reference ratio averaged over eligible measurements through that hour. Use only masked 224 × 224 crops from one row at a single solar snapshot. An omitted ratio selects the image-only band. The .npz weights are checked against PyTorch before packaging. These empirical bands have limited calibration support and can miss their nominal coverage. The optional CNN training stack is unnecessary for this command.
