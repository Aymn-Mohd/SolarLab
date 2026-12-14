#!/bin/bash
set -euo pipefail
cd "$(dirname "$(realpath "$0")")/.."
test ! -e runs/usage-hold/PAUSED
exec 9>.local/gpu.lock
flock -n 9 || exit 75
mkdir -p runs/v8
if [[ -n ${SOLAR_GPU_CSV:-} ]]; then
  (set -C; : >"$SOLAR_GPU_CSV") || exit 1
  metrics=$SOLAR_GPU_CSV; period=250
else
  metrics="runs/v8/$(basename "$1").csv"; period=500
fi
nvidia-smi --query-gpu=timestamp,memory.used,utilization.gpu --format=csv,noheader,nounits -lms "$period" >>"$metrics" 9>&- &
p=$!
trap 'kill "$p" 2>/dev/null || true' EXIT
/usr/bin/time -v "${ISAAC_PYTHON:-$HOME/isaac-sim/isaac-sim-standalone-5.1.0-linux-x86_64/python.sh}" -u "$@" 9>&-
