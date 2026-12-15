#!/bin/bash
set -eu
cd "$(dirname "$(realpath "$0")")/.."
folder=$(realpath "$1")
test -f "$folder/snapshot.json"
isaac=${ISAAC_PYTHON:-$HOME/isaac-sim/isaac-sim-standalone-5.1.0-linux-x86_64/python.sh}
mkdir -p .local
if nvidia-smi -L; then
  exec flock -n .local/gpu.lock timeout 1800 "$isaac" -u "$PWD/v3/isaac.py" "$folder" "${2:-smoke}"
else
  bash gpucheck.sh
  exec bash private.sh bash v3/gpu.sh "$folder" "${2:-smoke}"
fi
