# v0.5 file register relative to 9c750b7

Paths below the first table are relative to twin/. All generated runs, local package caches and large outputs stay outside Git.

|Path|Reason|
|---|---|
|README.md|State the benchmark purpose and link researcher entry points.|
|docs/architecture.md|Explain timing, experiment boundaries and data flow.|
|docs/researcher.md|Install, run, replay, extend and operate via SSH.|
|docs/data_schema.md|Specify raw stream units, rates, identifiers and trust boundaries.|
|docs/pilot.md|Record measured results and missing research gates.|
|docs/changes.md|Index this release.|
|assets/README.md|Record sky attribution, external runtimes and distribution limits.|
|notes/decisions.md|Retain dated changes, failed fixtures and choices.|
|bin/solarlab|Route v0.5 commands into Humble while retaining older commands.|
|tools/render.py|Select the Dubai lighting setup and all E1a poses for headless RTX.|

|Path under twin/|Reason|
|---|---|
|__init__.py|Declare the Python package.|
|cli.py|Parse arguments and dispatch development commands.|
|run.py|Stream, lock, checkpoint and seal sequences.|
|clock.mjs|Advance the Studio asset with events and optional weather.|
|sensors.py|Generate analytic sensor samples.|
|bridge.py|Construct stamped messages and record allowlisted MCAP.|
|mcap.yaml|Select Zstd and internal block size.|
|inspect_run.py|Audit exports, replay bags and serve loopback state.|
|recovery.py|Compare decoded records and simulation times across processes.|
|crash.sh|Kill and resume a weather fixture at changed speeds.|
|day.json|Exercise clouds, dust, fault, washing and rain.|
|night.json|Exercise zero-power ROS numeric types.|
|weather.csv|Provide a small logged-irradiance input.|
|link.js|Refresh the read-only Studio monitor.|
|live.sh|Build the monitor separately.|
|test_live.py|Exercise the monitor in Chromium.|
|models.py|Join sensor samples and isolate model inference.|
|plugin_worker.py|Load, reset and call an external model in its own process.|
|model_node.py|Provide the standalone ROS subscriber and prediction publisher.|
|examples.py|Provide task baselines, adapters and fault injection.|
|check_models.sh|Verify live and offline fault handling.|
|qa_models.sh|Exercise CPU TorchScript and ONNX scalar inference.|
|bench.py|Construct controlled conditions and score recorded observations.|
|metrics.py|Implement pose alignment, retrieval and clustered uncertainty.|
|uncertainty.py|Compute paired layout effects from earlier validation.|
|aggregate.py|Check raw/result provenance and summarize pilots.|
|perf.sh|Measure a fixed CPU, model and Studio workload.|
|quality.py|Measure paired image quality and valid panel depth.|
|rtx_prepare.py|Reuse exported geometry and generate optical conditions.|
|rtx.sh|Serialize local RTX profiles and sample GPU usage.|
|gazebo.py|Generate geometry and synchronized CPU ray captures.|
|gz_run.sh|Run Gazebo capture with isolated state.|
|gz_parallel.sh|Partition CPU captures across local ROS domains.|
|gz_fast.sh|Recover missing Debian archives with digest checks.|
|gz_env.sh|Resolve Gazebo libraries without global installation.|
|gazebo_setup.sh|Stage Gazebo Debian packages locally.|
|gazebo.sha256|Pin the downloaded Gazebo package set.|
|e1b.sh|Reject repeated scans before lidar evaluation.|
|nav.py|Close the loop on Nav2 velocity commands and log outcomes.|
|nav.sh|Run controller, lifecycle manager and EKF together.|
|trajectory_node.py|Convert Odometry to TUM and GNSS to ENU.|
|ekf_replay.sh|Compare EKF and wheel paths on replay.|
|rover.urdf|Describe body, wheels and sensor mounts.|
|rviz.rviz|Configure inspection of robot, imagery, TF and trajectories.|
|config/ekf.yaml|Select measurements for robot_localization.|
|config/nav.yaml|Configure regulated pure pursuit and lidar costmap.|
|config/twin.yaml|Provide short launch defaults.|
|config/model.yaml|Select the example ratio runner.|
|config/bench_e1a.yaml|Select dev RGB-D flow.|
|config/bench_e1b.yaml|Select dev KISS-ICP.|
|config/bench_e2.yaml|Select dev gallery retrieval.|
|config/bench_e3.yaml|Select dev thermal detection.|
|launching.py|Resolve YAML and construct ROS launch processes.|
|launch/twin.launch.py|Launch the asset and robot state publisher.|
|launch/model.launch.py|Launch the model node.|
|launch/bench_e1a.launch.py|Launch the visual pilot.|
|launch/bench_e1b.launch.py|Launch the lidar pilot.|
|launch/bench_e2.launch.py|Launch the retrieval pilot.|
|launch/bench_e3.launch.py|Launch the IR pilot.|
|launch/test_replay.py|Subscribe, synchronize and check rates and TF on live and replay.|
|ros_test.sh|Run launch_testing and compare decoded records.|
|test_lifecycle.sh|Verify pause, activation and reset into a new directory.|
|env.sh|Select local Humble libraries and loopback ROS.|
|setup.sh|Extract additional Humble packages locally.|
|humble.lock|Record host Humble package versions.|
|overlay.sha256|Pin local Debian additions.|
|model.lock|Pin the independent inference environment.|
|messages.sh|Build custom interfaces with colcon.|
|ros/solarlab_msgs/CMakeLists.txt|Generate ROS types.|
|ros/solarlab_msgs/package.xml|Declare interface metadata and dependencies.|
|ros/solarlab_msgs/msg/Electrical.msg|Declare the measured channel arrays.|
|ros/solarlab_msgs/msg/Environment.msg|Declare environment and privileged state.|
