set -eo pipefail
test ! -e runs/usage-hold/PAUSED
for j in probes clean3 pairs physical physics-ros tests view2 resume kit-check track1 track2 turn1 turn2;do test "$(cat runs/v3/v8-$j.exit)" = 0;done
d=releases/v0.8-dev
cp data/v8/turn1/paired.jpg "$d/paired-100.jpg"
cp data/v8/turn2/paired.jpg "$d/paired-101.jpg"
cp v8/{scores.py,score.sh,sheet.py} "$d/"
tar czf "$d/evidence.tar.gz" data/v8/{reference/complete.json,farm/bench-20261214a/bench.json,turn{1,2}/{done.json,frames.json,scores.json,*/groundtruth.txt,*/*/score.json}} runs/v3/v8-{probes,tests,view2,contact3,kit-check,clean3,export,physics-ros,track1,track2,turn1,turn2,resume}.log runs/v8/{contact,isaac,turn}.py.csv
python3 - <<'PY'
from pathlib import Path
import json
d=Path('releases/v0.8-dev')
with (d/'REPORT.md').open('w') as f:
 print("""# SolarLab 0.8-dev · Dubai development results

Open SolarLab-Results.html, then read v08.md for run commands, schema and limitations. Synthetic, private, local 4070 Laptop. No physical validation, 3050 certification or MAIN evaluation. Source archive tested from b37df12. The later turn scorers and sheet utility are supplied alongside it for placement under v8. Old v0.7 outcomes remain separate.

## Acquisition and replay

The flat control recorded 73 frames before changes. The pose test covered 1,183 timestamps and four mounts. Maximum USD frustum vs pinhole disagreement was 6.26e−13 px on synthetic calibration targets. The legacy counter-yaw keeps inspection facing north. The old identity quaternion does not describe the optical frame. Calibrated physical imagery has not been tested.

All six analytic pairs matched on image, depth, masks, points, noise, labels and electrical data. One second between recorded frames, 120 samples per run. The seeded panel was evicted, then returned with the same ID. A separate test washed it at midnight while unloaded. A frame-60 restart reproduced the uninterrupted history byte for byte. Flat and physical ROS audits passed at 120/2520 and 150/3150 frames/messages. Fresh installation rebuilt the flat run and replayed MCAP with matching digest. The measured-power ratio plugin achieved 0.344 pp MAE on 120 synthetic samples.

| Seed | Terrain | Rows | Full p95 ms | Stream p95 ms | Stream RSS MiB | Stream MiB/min | Late |
|---|---|---:|---:|---:|---:|---:|---:|""",file=f)
 for a in json.load(open(d/'pairs.json')):
  q=a['stream']
  print('|',a['seed'],'|',a['terrain'],'|',a['rows'],'|',round(a['full']['p95_s']*1000,2),'|',round(q['p95_s']*1000,2),'|',round(q['rss_kib']/1024,2),'|',round(q['bytes']/2**20*60/q['seconds'],2),'|',q['late'],'|',file=f)
 print("""
See pairs.json for first-frame delay and medians. The global catalogue and CPU geometry remain in memory. Streaming bounds the active set. The USD stage is fully loaded. Large-farm RTX timing, repeat noise and streaming fidelity remain unverified.

## Paired Isaac turn

Two compact full-scene runs at 20 Hz, 641 paired timestamps per seed. RTX rendering took 33.3 and 31.8 seconds with a sampled 2,102 MiB device peak. One upstream ORB-SLAM3 process per view and mode. A headland includes 471 turn poses. No trial passed the full trajectory guard, so no full ATE, relative ATE or RPE is reported. The forward camera sees few landmarks on entry. These plain materials and short turns cannot establish improvement over v0.7. No large v0.8 sweep.

| Seed | Camera | Mode | Tracked % | Longest frames | Maps | Resets | Lost on turn |
|---|---|---|---:|---:|---:|---:|---:|""",file=f)
 for i in (1,2):
  for r in json.load(open(f'data/v8/turn{i}/scores.json')):
   assert not r['valid']
   print('|',99+i,'|',r['view'],'|',r['mode'],'|',round(100*r['tracked'],2),'|',r['longest'],'|',r['maps'],'|',r['resets'],'|',r['headland_untracked'],'|',file=f)
 print("""
## Contact and downstream controls

PhysX used six independent 15 s lanes with 120 Hz integration and 10 Hz logging. First mesh run warned about materials, oversized box test failed downhill. contact3 with small tangent patches showed zero sampled stalls, penetration over 1 cm or lift over 1 cm. Estimated Wh/m was 0.0262 flat, 0.0323 uphill and 0.0235 downhill. Encoder drift reached 1.19 m on wet ground. These estimates are uncalibrated. The combined uneven streaming dynamics run, E1b rebenchmark, pretrained E2 and physical thermal validation remain open.

E2 nearest-thumbnail control scored 11 correct, zero correct-row/wrong-position and 17 wrong-row of 28 per seed. The 1 K independent E3 control produced 0/750 false alarms at 0.2 K spread and 132/750 at 0.8 K. Threshold provisional.

PV optical transmission 90% produced 90%, 42.2% and 71.6% electrical ratios in uniform, lower-edge and substring controls. Power-only made six unnecessary cleans across 14 paired cases, color and fusion made four each. No method missed a prescribed useful clean. See pv/study.json in sample.tar.gz for errors and costs. External PV data, component calibration and lifecycle analysis are outside this pilot.

Studio retains the prior live physics controls. Traverse shows recorded changing tile residency and camera paths. Windowed v0.8 was not launched. The headless moving USD stage, offline WebGL interaction and export passed. No external redistribution rights granted.
""",file=f)
PY
(cd "$d";find . -maxdepth 1 -type f ! -name SHA256SUMS -print0|sort -z|xargs -0 sha256sum >SHA256SUMS;sha256sum -c --quiet SHA256SUMS)
echo HANDOFF_PASS
