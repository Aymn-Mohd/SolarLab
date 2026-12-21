set -eu
cd "$(dirname "$0")/.."
nvidia-smi --query-gpu=timestamp,memory.used,utilization.gpu --format=csv,noheader,nounits -l 5 >> runs/fresh/gpu.csv &
monitor=$!
trap 'kill "$monitor" || true' EXIT
for day in 10 25 44 45 52 60 85 110; do
    if [[ -s runs/fresh/obs$day.json ]]; then continue; fi
    date
    bash thesis/render-day.sh "$day"
    flock -w 300 .local/gpu.lock bash thesis/run.sh thesis/infer.py "$day"
done
bash thesis/run.sh thesis/finish.py
