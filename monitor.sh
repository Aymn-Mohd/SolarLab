set -eu
nvidia-smi --query-gpu=timestamp,memory.used,utilization.gpu --format=csv,noheader,nounits -l 1 > "$PWD/runs/v1/$1.csv" &
pid=$!
trap 'kill "$pid" || true' EXIT
shift
bash isaac.sh "$@"
