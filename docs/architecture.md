# SolarLab 0.5

The research goal is an open ROS 2 + Isaac Sim solar-farm simulator and controlled-variation benchmark. The novelty is a seeded generator paired with a reproducible protocol, following MarsLab (arXiv 2609.34702 and survey 2609.34743). AgriGen (2609.25725) is related work only. No priority or public release claim.

The Studio energy and soiling layer, GRUs, Kalman filtering, camera regression, fusion and cleaning scheduler remain use cases. Studio's clock and panel states drive the twin. Independent raw observations, truth and prediction channels allow offline replay. E1a isolates surface loss and glare, E1b repetitive geometry and range noise, E2 retrieval ambiguity, E3 thermal contrast. Dev pilots cannot authorize MAIN or validate field performance.
