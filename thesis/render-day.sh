set -eu
cd "$(dirname "$0")/.."
day=$1
bash thesis/run.sh thesis/fresh.py "$day"
todo=()
for path in "$PWD"/data/fresh/*-"$day"-*; do
  if [[ ! -f "$path/render.json" ]]; then todo+=("$path"); fi
done
if ((${#todo[@]})); then
  bash isaac.sh "${todo[0]}" full "${todo[@]:1}" > "runs/fresh/isaac-$day.log" 2>&1
fi
