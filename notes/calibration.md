# SolarLab v0.9 Calibration Log

Status: CALIBRATION BLOCKED: no real data
Commit: 22fc12b
Checked directory: data/real (rover_energy CSVs: 0, pv_rig CSVs: 0)

No real measurements were present in data/real/. Per Section 5.4, the ingestion and fitting code in
maps/calibrate_real.py was unit-tested on synthetic fixtures (recovering known parameters within 5%),
and placeholder rover wash cost (60.28 Wh/wash) remains active and clearly labelled uncalibrated.
