#!/bin/bash
set -euo pipefail
cd "$(dirname "$(realpath "$0")")/.."
mkdir -p runs/v7
exec 8>.local/v7-grid.lock;flock -n 8 || exit 75
exec 9>.local/gpu.lock;flock -w 60 9 || exit 75
export GRID_LOCKED=1
touch data/v7/grid.active
trap "rm -f data/v7/grid.active" EXIT
python3 v7/plan.py
for c in 0 8 7 10 5 6 9 11 1 2 3 4;do
 for profile in native compact;do
  for seed in 100 101;do
   key=$profile/$seed-$(printf '%02d' "$c")
   d=data/v7/dense/$key
   if test -f "$d/done.json";then continue;fi
   echo "$(date -Is) start $key"
   bash v7/capture.sh "$profile" "$seed" "$c" 5506
   test -f "$d/done.json"
   echo "$(date -Is) done $key"
  done
 done
done
