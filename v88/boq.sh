set -eu
test ! -e runs/usage-hold/PAUSED
exec 9>.local/gpu.lock
flock -n 9 || exit 75
name=$1;shift
test ! -e "runs/v88/$name.csv"
nvidia-smi --query-gpu=timestamp,memory.used,utilization.gpu --format=csv,noheader,nounits -lms 250 >"runs/v88/$name.csv" 9>&- &
pid=$!
trap 'kill "$pid" 2>/dev/null || true' EXIT
.local/v6/cuda/bin/python -m v88.boq "$@"
