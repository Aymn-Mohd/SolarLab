#!/bin/bash
set -eo pipefail
test ! -e runs/usage-hold/PAUSED
d=releases/v0.8.5-dev
for k in v7-final v85-{ir2,review,energy,regress,turngate,lidar,pack,retrieve,sensors,score1,score2,score3,score4};do test "$(cat runs/v3/$k.exit)" = 0;done
grep -q CLEAN_PASS runs/v3/v85-pack.log
python3 - <<'PY'
import json,glob
f=glob.glob('data/v85/tiles/*/comparison.json')
assert len(f)==6 and all(case['ok'] for p in f for case in json.load(open(p)).values())
assert len(json.load(open('data/v85/turns.json')))==32
assert len(glob.glob('data/v85/vpr/*/*-*.json'))==16
PY
cp v85/{REPORT,STATUS}.md docs/{licences,data_schema,v08}.md runs/v85/external.sha256 data/v85/{energy,turns,contact}.json data/v8energy/PROVENANCE.json "$d/"
cp v8/energy/README.md "$d/Energy-Guide.md"
cp data/v8energy/RESULTS.md "$d/Energy-Results.md"
cp v8/dust/README.md "$d/Dust-Guide.md"
cp releases/v0.8-dust-dev/{SolarLab*,dust-demo.tar.gz} releases/v0.8-dev/SolarLab-Studio.html "$d/"
tar czf "$d/evidence.tar.gz" data/v85/{ir/*.json,lidar/*/{*.tum,result.json,source.json},turn-*/{done.json,frames.json,scores.json,*/groundtruth.txt,*/*/{camera.yaml,score.json,pred.txt}},vpr/*/*.json,tiles/*/{comparison.json,plan.json,floor.json,*/summary.json},drive-*/trace.json,*texture.json} runs/v85/*.csv runs/v3/v85-*.{log,exit} runs/v3/v84-energy.exit data/v8dust/{checks.json,tests.json,kit3/capture.json,synced/summary.json}
(cd "$d"; find . -maxdepth 1 -type f ! -name SHA256SUMS -print0 |sort -z|xargs -0 sha256sum > SHA256SUMS;sha256sum --quiet -c SHA256SUMS;du -sh .;wc -l SHA256SUMS)
echo VERIFIED
