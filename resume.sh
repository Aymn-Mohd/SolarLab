#!/bin/bash
set -euo pipefail
cd "$(dirname "$(realpath "$0")")"
export PATH="$HOME/.local/bin:$PATH" TZ=Asia/Dubai PYTHONPATH="$PWD"
mkdir -p runs/v1
if [[ ${1:-} != worker ]]; then
  if tmux ls 2>/dev/null | grep '^solar-' | grep -v '^solar-awake:'; then echo 'Active SolarLab workers above. No duplicate launched.';exit 0;fi
  bash job.sh resume bash "$PWD/resume.sh" worker
  exit
fi
R=runs/v1
if ! test -f "$R/config.yaml"; then cp experiments/v1/config.yaml "$R"; fi
if ! test -x .train/bin/python || ! test -x .cpu/bin/python; then
  uv python install 3.12
  for env in cpu train; do
    test -x ".$env/bin/python" || uv venv --python 3.12 ".$env"
    uv pip install --python ".$env/bin/python" -r "experiments/v1/$env.txt"
  done
fi
if ! test -f .baseline/results/checks.json; then
  mkdir -p .baseline; cp -r configs *.py check.sh dashboard.html .baseline/
  bash baseline.sh
fi
.cpu/bin/python tools/power.py dev train cal
.train/bin/python tools/train.py fit
if ! test -f "$R/power.freeze"; then sha256sum sim.py tools/{power,train}.py runs/v1/{splits.json,config.yaml,gru.pt} > "$R/power.freeze"; fi
bash validate.sh
.cpu/bin/python tools/exports.py
.train/bin/python tools/stress.py
bash gpucheck.sh
if ! test -e data/v1/100/dry/none-45-12/.done; then bash sequence.sh 100 45; fi
if ! test -e data/v1/100/dry/shadow/render.json; then bash qa.sh; fi
.cpu/bin/python tools/visual.py
.cpu/bin/python tools/eval_loop.py --stage dev
.cpu/bin/python tools/batch.py dev
.cpu/bin/python tools/replay.py
node tools/check_replay.js
.cpu/bin/python tools/batch.py train
.train/bin/python tools/cnn.py fit
.train/bin/python tools/cnn.py dev
if ! test -e "$R/freeze.sha256"; then sha256sum tools/*.py experiments/v1/* runs/v1/{config.yaml,splits.json,gru.pt,cnn.pt} > "$R/freeze.sha256"; fi
sha256sum -c "$R/freeze.sha256"
.cpu/bin/python tools/batch.py validation
.cpu/bin/python tools/visual.py
.cpu/bin/python tools/eval_loop.py --stage validation
.train/bin/python tools/cnn.py validation
bash finish.sh
