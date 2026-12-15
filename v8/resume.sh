set -euo pipefail
test ! -e runs/usage-hold/PAUSED
dir=$(mktemp -d data/v8/resume.XXXXXX)
src=data/v8/stream-100-5-flat
cp "$src"/run.json "$src"/000[0-5]?.npz "$dir/"
bash v8/run.sh demo --stream --out "$dir"
cmp "$dir/history.json" "$src/history.json"
echo RESUME_OK
