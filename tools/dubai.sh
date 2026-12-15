#!/bin/bash
set -eu
cd "$(dirname "$(realpath "$0")")/.."
export PYTHONPATH=$PWD
mode=${1:-dubai}
[[ $mode == dubai || $mode == preview ]]
exec 9>.local/gpu.lock
flock -n 9 || exit 75
root=$PWD/data/dubai
export DUBAI_PREVIEW=0
if [[ $mode == preview ]]; then
  export DUBAI_PREVIEW=1
  root=$PWD/data/dubai-preview
fi
.cpu/bin/python tools/dubai_scene.py
unset PYTHONPATH
isaac=${ISAAC_PYTHON:-$HOME/isaac-sim/isaac-sim-standalone-5.1.0-linux-x86_64/python.sh}
timeout 1800 "$isaac" -u "$PWD/tools/render.py" "$root/sweep0" "$mode" "$root"/{none-45-12,night-45-12,night-46-12,none-60-12}
