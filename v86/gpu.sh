#!/bin/bash
set -eo pipefail
cd "$(dirname "$(realpath "$0")")/.."
test ! -e runs/usage-hold/PAUSED || exit 75
mkdir -p runs/v86 .local
export PYTHONPATH=$PWD
name=$1;shift
test ! -f "runs/v86/$name.csv"
# One GPU job. Kit uses v8's global lock. Per-job samples retained separately.
nvidia-smi --query-gpu=timestamp,memory.used,utilization.gpu --format=csv,noheader,nounits -lms 250 >"runs/v86/$name.csv" &
pid=$!
trap 'kill "$pid" 2>/dev/null || true' EXIT
bash v8/kit.sh "$@"
