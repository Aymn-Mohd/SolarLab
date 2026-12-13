# SolarLab raw data 0.5.0

All streams are synthetic. Read config.json and layout.json before combining sequences. Keys are run, sequence, integer sim_ns and channel or instance. Never merge on timestamp alone. Seed denotes a parent and noise_seed a repeated measurement. Group by parent, including gallery and query, if developing predictors. Dev farms 100–109 cannot serve as independent test results. Never mix the earlier estimator splits with the perception protocol.

## Clocks and persistence

The source is the simulated plant clock. Header stamps and MCAP log times use simulated Unix time, with UTC nanoseconds as integers. frames.jsonl adds the shared wall_ns acquisition timestamp, monotonically assigned frame index within a sequence, tag in seconds with nine decimals, observations, labels, events and CDR hashes per topic. The wall clock can jump on resume. Wall rate is limited by the machine. Speed changes pacing only. All 19 core topics are sampled together, including at time zero and at the exact final time. Default period is 10 simulated seconds (0.1 Hz), day 10 s, week 300 s, launch test 0.2 s. The final interval can be short. This is sparse monitoring, unsuitable as a high-rate inertial dataset. E1a uses consecutive exported pose times, E1b 0.625 s, E2 1.25 s and E3 1/30 s. E2 gallery/query boundaries and E3 contrast steps are experiment interventions, not physical motion.

Each twin chunk contains bag/ (rosbag2 MCAP, CDR, Zstd, 1 MiB internal blocks), rgb/, depth/, semantic/, instance/, thermal/, velodyne/, rgb.txt, depth.txt, groundtruth.txt, electrical.csv, frames.jsonl, checkpoint.json and manifest.json. Standalone benchmark sequences use the same files directly and no clock checkpoint. RGB and depth indexes and poses follow TUM. Ground truth records t x y z qx qy qz qw in metres and unit quaternions. Each KITTI bin is little-endian float32 N×4. Each electrical row includes frame, sim_ns, wall_ns, channel, volts, amps, watts, poa_wm2, cell_c. String power sums metered panels. String voltage sums illustrative panel voltages. Current is implied by P/V. Zero at night. No IV-curve or mismatch validation.

The root SHA-256 manifest covers config, layout and child manifests. Each child covers its files, including MCAP metadata and saved messages. Verify with solarlab audit. Progress, latest preview, locks and interrupted directories are outside the immutable sample set. Resume from the latest verified complete chunk. Never include .pending-* or .interrupted-* in training. Preserve wall time and CDR padding differences separately from physical equivalence.

## Topic contract

Short names have prefix /solarlab/. Types below omit /msg/. S means SensorData best effort volatile, R reliable volatile depth 10, T reliable transient local depth 1. All listed streams use the common rate above except where noted. All lengths use metres. X east, Y north and Z up. Yaw positive anticlockwise. The analytic camera looks north at 20° up with a yaw mount. Mount transforms record locations, not a calibrated optical rotation. Use the supplied camera model for projection.

|Topic|ROS type|Frame|Content|QoS|
|---|---|---|---|---|
|/clock|rosgraph_msgs/Clock|simulation|sec and nanosec|R|
|/tf|tf2_msgs/TFMessage|map|map → odom → base_link and map → gt_base. Wheel transforms added by robot_state_publisher during launch|R|
|/tf_static|tf2_msgs/TFMessage|base_link|camera_link, thermal_link, lidar_link, imu_link, gnss_link|T|
|rgb|sensor_msgs/Image|camera_link|rgb8, lossless PNG|S|
|depth|sensor_msgs/Image|camera_link|16UC1 axial metres × 5000, zero invalid or beyond encoding range|S|
|semantic|sensor_msgs/Image|camera_link|mono8, 0 background, 1 analytic ground, 2 panel|S|
|instance|sensor_msgs/Image|camera_link|16UC1, zero background, 1 + row × columns + column|S|
|thermal|sensor_msgs/Image|thermal_link|16UC1 centikelvin. E3 prescribed scene uses case altitude and view|S|
|camera_info, thermal_info|sensor_msgs/CameraInfo|respective camera|K, P in pixels, zero distortion|S|
|lidar|sensor_msgs/PointCloud2|lidar_link|x y z intensity, uncalibrated intensity|S|
|scan|sensor_msgs/LaserScan|lidar_link|analytic 360 rays, radians, metres, infinity for no hit. Independent from Gazebo 3D rays|S|
|imu|sensor_msgs/Imu|imu_link|m/s², rad/s, orientation unavailable, gravity plus noise proxy|S|
|gnss|sensor_msgs/NavSatFix|gnss_link|degrees, altitude m, no fix −1 and NaNs under tables|S|
|wheel|nav_msgs/Odometry|odom|estimated pose of base_link|S|
|joint_states|sensor_msgs/JointState|base_link|wheel angles rad|S|
|gt/odom|nav_msgs/Odometry|map|privileged gt_base truth|R|
|electrical|solarlab_msgs/Electrical|map|schema 1, equal-length channel, V, A, W DC, POA W/m², cell °C arrays|S|
|environment|solarlab_msgs/Environment|map|schema 1, sun elevation/azimuth degrees, cloud fraction, row SR fractions, row and corridor indices, along_m east coordinate, AC energy Wh, battery Wh|R|
|model/NAME/predictions|std_msgs/String|timestamp in JSON|optional one output per sample with sim_ns, output or error and latency_ms|R|
|/diagnostics|diagnostic_msgs/DiagnosticArray|source|live updater nominal 1 s simulation time subject to executor cadence, disk bytes, GPU MiB, common source rate, gaps, model drops, latency|R|

Only core topics and optional in-process runner predictions enter the recording. Diagnostics count missing source periods and incomplete model inputs, not arbitrary DDS subscriber losses. Navigation pilot uses 20 Hz simulation clock and wheel/IMU, 10 Hz scan, 2 Hz GNSS, reliable fix_enu (nav_msgs/Odometry in odom), /cmd_vel (geometry_msgs/Twist, m/s and rad/s) and /odometry/filtered. Run it in its own domain.

Zero-based IDs r000_p000 and string000. Corridor k faces row k+1, headland −1. Truth includes SR, environment, label, poses, instance and semantic masks. Never expose these to estimators. API filtering restricts estimator inputs further by task. Logged AC and Wh are simulated truth, not observations. Raw thermal is a prescribed image in E3. The co-recorded ground rover remains independent of the virtual overhead camera. No UAV flight dynamics, physically calibrated emissivity or atmospheric transfer.
