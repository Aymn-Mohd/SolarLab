#!/bin/bash
set -euo pipefail
cd "$(dirname "$(realpath "$0")")/.."
guard(){ test ! -e runs/usage-hold/PAUSED || exit 75; }
guard
src=$(realpath "$1");out=$2
test -f "$src/layout.json";mkdir "$out"
cp "$src/layout.json" "$out/"
.cpu/bin/python v88/solar.py "$out/layout.json" "$out/sky.json"
guard
node v88/settle.mjs "$out/layout.json" "$out/weather.json" "${WEATHER:-}"
node v88/weather_test.mjs "$out"
guard
python3 v88/atlas.py "$out/layout.json" "$out/atlas"
guard
.local/v8/bin/python -m v88.stage "$out" "$out/site.usdc" "${STATE:-dusty}"
guard
.local/v8/bin/python -m v88.observe "$out" "$out/sensors"
sha256sum "$out"/{site.usdc,weather.json,layout.json,sky.json,sensors/summary.json} >"$out/seal.tmp"
mv "$out/seal.tmp" "$out/ready.sha256"
