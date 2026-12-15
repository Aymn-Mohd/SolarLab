set -eu
if [[ ${GRID_LOCKED:-0} != 1 ]];then exec 9>.local/gpu.lock;flock -w 60 9 || exit 75;fi
df -h .
nvidia-smi --query-gpu=timestamp,memory.used,utilization.gpu --format=csv,noheader,nounits -lms 500 >>runs/v7/gpu.csv &
pid=$!
trap 'kill "$pid" 2>/dev/null || true' EXIT
/usr/bin/time -v "$HOME/isaac-sim/isaac-sim-standalone-5.1.0-linux-x86_64/python.sh" -u "$PWD/v7/render.py" "$@" 8>/dev/null 9>/dev/null
