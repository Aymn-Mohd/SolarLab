# Researcher quick start • private v0.5 development build

## Watch or change a farm

Open the standalone SolarLab-Studio.html from releases/studio-0.4.0 for interactive WebGL, orbit and free camera controls, live cloud transport, temperature, dust, rainfall, missions, panel/row power and one-click ZIP export. Follow [Studio](../studio/README.md) for controls and assumptions. The Dubai replay is releases/dubai/SolarLab.html. Its controls replay recorded headless Isaac images. The Studio viewport is WebGL. A Mac SSH terminal alone does not display an Isaac desktop.

On a Mac use two terminals. First open a private tunnel and remote shell, then run the following commands on that shell.

```bash
ssh -L 8765:127.0.0.1:8765 user@your-zbox
cd ~/Desktop/SolarLab-72h/SolarLab
source twin/env.sh
bash v3/launch v5-demo "$PWD/bin/solarlab" twin --hours .25 --period 1 --speed 4 --seed 100 --config twin/day.json --out "$PWD/data/v5/demo" --resume
solarlab monitor --data data/v5/demo
```

Visit http://127.0.0.1:8765 on the Mac. The 3D monitor polls the latest state every half second. It is read only. Use the standalone Studio to interact. Ctrl+C stops the monitor. Reconnect in a second Mac terminal to inspect the detached job.

```bash
ssh user@your-zbox 'cd ~/Desktop/SolarLab-72h/SolarLab && ~/.local/bin/tmux ls; tail -5 runs/v3/v5-demo.log; cat data/v5/demo/progress.json'
```

A completed tmux session exits. Read runs/v3/v5-demo.exit for its status. To resume interrupted capture repeat the launch line with the same inputs. Use another output directory for a new experiment. Keep the host awake. There is no automatic agent restart.

## Prepare an Ubuntu 22.04 host

The existing ZBOX is prepared. For a fresh installation use a private Git checkout or extract the source archive to a new location. Install ROS 2 Humble with the base packages listed in twin/humble.lock, Python 3.10 ROS bindings, colcon, message_filters, launch_testing, robot_state_publisher, NumPy 1.21.5 and OpenCV 4.5.4 from Ubuntu. Use Node 24.24.0, npm 11.21.3, uv and Python 3.12 for isolated model environments. The overlay scripts download and extract Debian packages locally. If the host's apt indexes changed, verify every hash against the recorded locks before treating the environment as a reproduction. No driver changes. Run from the project root in Bash.

```bash
npm --prefix studio ci
npm --prefix studio test
npm --prefix studio run build
bash twin/live.sh
bash twin/setup.sh
(cd .local/humble-debs && sha256sum -c ../../twin/overlay.sha256)
bash twin/messages.sh
uv venv .local/model5 --python 3.12
uv pip install --python .local/model5/bin/python -r twin/model.lock
source twin/env.sh
solarlab twin --hours .001 --period .2 --speed 2 --seed 100 --out data/v5/first
solarlab audit --data data/v5/first
solarlab replay data/v5/first --speed 1
solarlab eval --data data/v5/first --model twin.examples:Ratio
```

Use separate ROS_DOMAIN_ID values for independent runs. The environment sets ROS_LOCALHOST_ONLY=1. The default domain is 85. Do not run two clocks in one domain. For a day or week use these commands, each in sequence. Peak rate depends on disk and CPU. The 10 GiB free-space reserve is checked before opening and while writing chunks. Never use a dataset's parent as an output directory for unrelated runs.

```bash
solarlab twin --hours 24 --speed 600 --seed 100 --site dubai --config twin/day.json --out data/v5/day --resume
solarlab twin --hours 168 --speed 12000 --period 300 --seed 101 --out data/v5/week --resume
solarlab twin --hours .01 --speed 60 --seed 102 --period 1 --weather twin/weather.csv --out data/v5/weather
```

The twin accepts JSON config and events relative to the start in whole seconds. See twin/day.json. Weather CSV t_s is elapsed seconds, poa_wm2 overrides irradiance until replaced. Optional air °C, wind m/s, cover percent, rain mm/h and tau are held until changed. The calibration YAML rover keys speed_mps, battery_wh, P_drive_w, P_idle_w and P_payload_w feed the energy profile with --calibration. These inputs remain assumptions. The dynamic Studio engine uses a Kimber-inspired deposition and rain/grace extension. Only the original CPU path runs pvlib Kimber directly. SR is the IEC 61724-1 soiling ratio. Surface loss and atmospheric attenuation are different quantities.

## ROS launch and controls

```bash
source twin/env.sh
ros2 launch "$PWD/twin/launch/twin.launch.py" config:="$PWD/twin/config/twin.yaml"
# From a separate shell in the same domain
ros2 lifecycle set /solarlab_twin deactivate
ros2 lifecycle set /solarlab_twin activate
ros2 service call /solarlab_twin/reset std_srvs/srv/Trigger '{}'
ros2 launch "$PWD/twin/launch/model.launch.py"
rviz2 -d twin/rviz.rviz --ros-args -p use_sim_time:=true
```

Launch files also exist for bench_e1a, bench_e1b, bench_e2 and bench_e3. Copy a YAML with a unique out path for a fresh run. Start the model subscriber before the source, or use integrated --model. Do not run both under one name. Lifecycle nodes configure and activate on startup. Deactivating the recorder backpressures the source. Reset checkpoints the old segment and starts a sibling listed in reset.json. A standalone model can clear its own state through /solarlab_model/reset. The launch remaps duplicate fixed URDF transforms to avoid competing publishers on /tf_static.

## Model deployment

Create a trusted module in a local directory and export SOLARLAB_PLUGIN_PATH pointing to it. For an isolated custom interpreter set SOLARLAB_MODEL_PYTHON to its absolute Python executable. The subprocess uses pickle for input and finite JSON for output. This isolates ordinary crashes and timeouts, not hostile code. A trusted plugin can access the filesystem. No model or data is sent to an external service.

```python
class Example:
    def load(self, config):
        self.device = config['device']
    def reset(self):
        pass
    def predict(self, observation):
        strings = [r for r in observation['electrical'] if r[0].startswith('string')]
        ref = strings[0][3]
        return dict(type='sr', value=strings[1][3]/ref if ref else 1.0)
```

Save as my_model.py. Use --model my_model:Example in twin or eval. Plain functions also work. The integrated runner subscribes to eight channels listed in twin/models.py and joins by timestamp. Twin SR scoring uses row 1, including night, as a smoke test. Use filtered daytime windows for thesis results. For task scoring use eval on a benchmark sequence. E1 receives RGB and optional depth or lidar with IMU and returns type pose with xyz and optional yaw. E2 receives RGB and a database flag and returns type row with top-1 gallery index. This allows location scoring as well as corridor scoring. E3 receives thermal and returns type ir with boolean value or type boxes with a list of detections, scored as presence. No segmentation, events, truth or row metadata is passed. Include sim_ns for all tasks. Models must reset per sequence. The Torch and Onnx examples take --weights with a scalar RGB regressor configured for NCHW float in [0,1]. Torch uses .train, ONNX uses .local/model5. CPU is the default. GPU requires a compatible local runtime and --device cuda, subject to exclusive GPU use. CPU adapters were tested. For C++ implement an rclcpp lifecycle subscriber using the same SensorData QoS and exact stamp join. Publish JSON predictions as std_msgs/String. The built-in scoring bridge uses the Python contract.

## Development experiments and checks

Gazebo Classic uses a separate local dependency overlay. Use bash twin/gazebo_setup.sh, verify twin/gazebo.sha256 from .local/gz-debs and extract the packages into .local/gazebo (the setup script stages .local/gz-root). Run bash twin/gz_parallel.sh 0 1 2 3 4 5 and bash twin/e1b.sh 0 1 2. No graphical display is needed. Headless RTX requires the existing local Isaac 5.1 installation, CPU environment, CC0 sky and saved v1 dev mission geometry and Dubai snapshot. Run bash twin/rtx.sh once with exclusive GPU access. The local compact 320×240 and native 640×480 profiles use the same poses. Keep results separate. Use a fresh --out for a changed model, config or weights. Existing completed benchmarks return frozen results.

```bash
source twin/env.sh
solarlab bench --exp e1a --seeds 100,101 --model twin.examples:Flow --profile compact
solarlab bench --exp e1a --seeds 100,101 --model twin.examples:Flow --profile native
solarlab bench --exp e1b --seeds 100,101 --model twin.examples:Kiss
solarlab bench --exp e2 --seeds 100,101 --model twin.examples:Nearest
solarlab bench --exp e3 --seeds 100,101 --model twin.examples:Hotspot
solarlab eval --data data/v5/bench/e2/analytic/raw-0/100-000 --model twin.examples:Nearest
bash twin/ros_test.sh data/v5/rostest
bash twin/crash.sh data/v5/recovery-new
bash twin/test_lifecycle.sh data/v5/life-new
bash twin/check_models.sh data/v5/plugin-new
bash twin/qa_models.sh
bash twin/nav.sh runs/v5/nav-new
bash twin/ekf_replay.sh data/v5/bench/e1b/gazebo/raw-0/100-018 runs/v5/ekf-new
python3 -m twin.aggregate
python3 -m twin.quality
PYTHONPATH=. .cpu/bin/python twin/uncertainty.py
```

New paths are required for new QA captures. The TUM converter accepts extra name=/topic arguments for nav_msgs/Odometry. The benchmark plugin writes estimates directly in TUM format. No test seed is permitted by the new CLI. The future MAIN freeze requires independent approval, the protocol and the exact commit message `prereg: Phase 3 MAIN (E1a E1b E2 E3)`. No such commit has been made.

## Private sample archive

Verify SHA256SUMS from the release directory. Unpack source.tar.gz into an empty directory. Keep SOURCE_COMMIT for provenance. Extract sample.tar.gz into a separate sample/ subdirectory. It contains a 19-frame live-format fixture and 366 raw benchmark observations. Each sequence is independent. For a portable probe after installing dependencies use the following.

```bash
source twin/env.sh
solarlab audit --data sample/rostest
solarlab replay sample/rostest --speed 2
solarlab eval --data sample/bench/e1a/isaac-compact/raw-0/100-000 --model twin.examples:Flow
solarlab eval --data sample/bench/e1b/gazebo/raw-0/100-018 --model twin.examples:Kiss
solarlab eval --data sample/bench/e2/analytic/raw-0/100-000 --model twin.examples:Nearest
solarlab eval --data sample/bench/e3/prescribed/raw-0/100-000 --model twin.examples:Hotspot
```

The portable subset supplies dev seed 100 and the corresponding recorded control inputs. Prior estimator datasets and their trained weights, CUDA runtimes and proprietary software remain on the ZBOX. For regenerating E1a only, prepare .cpu with Python 3.12, requirements.txt and Pillow 13.0.0. The CC0 derived sky and the two exported pose/layout inputs are included. Use the full private checkout for legacy commands and earlier validation analysis.
