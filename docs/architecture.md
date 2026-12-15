# SolarLab 0.5

The research goal is an open ROS 2 + Isaac Sim solar-farm simulator and controlled-variation benchmark. The novelty is a seeded generator paired with a reproducible protocol, following MarsLab (arXiv 2609.34702 and survey 2609.34743). AgriGen (2609.25725) is related work only. No priority or public release claim.

The Studio energy and soiling layer, GRUs, Kalman filtering, camera regression, fusion and cleaning scheduler remain use cases. Studio's clock and panel states drive the twin. Independent raw observations, truth and prediction channels allow offline replay. E1a isolates surface loss and glare, E1b repetitive geometry and range noise, E2 retrieval ambiguity, E3 thermal contrast. Dev pilots cannot authorize MAIN or validate field performance.

## How the pieces connect

Studio runs the interactive WebGL viewport and energy engine locally. The headless twin imports the same engine into a streaming Node process with seeded cloud motion, row deposition, interventions, exposure and power. The Python coordinator commits one bounded raw chunk at a time and publishes the same observations over Humble. Hardware calibration only changes the configured inputs. The simulated asset does not track a measured plant yet.

The deterministic route supplies reference poses. Nav2 FollowPath is a separate lidar-costmap feedback test on a kinematic base. The EKF fuses reported wheel poses, IMU yaw rate and GNSS projected into local ENU. It does not consume ground truth. The camera simulator uses an analytic lightweight projection for monitoring. E1a replaces RGB-D and segmentation with recorded local Isaac RTX frames. Legacy E1b optionally uses Gazebo Classic CPU rays. The v0.8.5 trials use analytic spinning rays on the landmark-equipped farm with pitch only, omitting roll. Rendering and replay are separate jobs. Each inference process receives only task-specific observation channels. Metrics consume both predictions and privileged references.

See [the researcher guide](researcher.md), [the raw interface](data_schema.md) and [the development evidence](pilot.md). This is a private research build. No licence for publication has been granted.
