#!/bin/bash
set -euo pipefail
cd "$(dirname "$(realpath "$0")")/.."
exec 9>.local/gpu.lock
flock -n 9 || exit 75
base=${1:-data/v5/rtx}
mkdir -p "$base"
for profile in compact native;do
 df -h .
 dir=$base/$profile
 PYTHONPATH=. .cpu/bin/python twin/rtx_prepare.py "$profile" "$dir" > "$base/$profile.list"
 mapfile -t todo <"$base/$profile.list"
 if [[ ${#todo[@]} -eq 0 ]];then continue;fi
 nvidia-smi --query-gpu=timestamp,memory.used,utilization.gpu --format=csv,noheader,nounits -lms 250 >"$base/$profile.csv" &
 pid=$!
 trap 'kill "$pid" 2>/dev/null || true' EXIT
 /usr/bin/time -v -o "$base/$profile.time" timeout 1500 "$HOME/isaac-sim/isaac-sim-standalone-5.1.0-linux-x86_64/python.sh" -u "$PWD/tools/render.py" "${todo[0]}" e1a "${todo[@]:1}"
 kill "$pid";trap - EXIT
done
