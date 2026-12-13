set -eu
dir="$PWD/data/v1/$1/dry/none-$2-12"
.cpu/bin/python tools/snap.py "$1" "$2"
bash private.sh bash monitor.sh "$1-$2" "$dir" full
.cpu/bin/python tools/crops.py "${dir#$PWD/}"
test "$(find "$dir" -name '*.mask.npy' | wc -l)" = "$(python3 -c "import json;print(len(json.load(open('$dir/snapshot.json'))['poses']))")"
date > "$dir/.done.tmp"; mv "$dir/.done.tmp" "$dir/.done"
