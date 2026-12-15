#!/bin/bash
set -euo pipefail
test ! -e runs/usage-hold/PAUSED || exit 75
base=$1
mkdir "$base"
for key in europe sand agri;do
 test ! -e runs/usage-hold/PAUSED || exit 75
 bash studio/isaac-map.sh "$key" --out "$base/$key" --pilot 6 --weather dust
 for scope in rows panels;do
  cmp "$base/$key/$scope.csv" "runs/maps/rc/sample1/$key-mature/dust-$scope.csv"
 done
 echo "PAIRED $key PASS"
done
for key in sand agri;do
 test ! -e runs/usage-hold/PAUSED || exit 75
 bash v85/gpu.sh "maps-$key-$(date +%s)" maps/drive_farm.py data/maps/rc1/SolarLab-Maps.usda --out "$base/$key-contact" --map "$key"
done
