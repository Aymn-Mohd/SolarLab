#!/bin/bash
set -eo pipefail
test ! -e runs/usage-hold/PAUSED
mkdir -p runs/v85
g++ -std=c++17 -O3 -march=native -ffp-contract=off -fPIC -shared v85/ray.cpp -o runs/v85/scan.so
source twin/env.sh
export ROS_DOMAIN_ID=103
d=$PWD/.local/v6
export LD_LIBRARY_PATH=$d/minstall/lib:$d/fb:$LD_LIBRARY_PATH
sed 's/scan_rate: 20/scan_rate: 10/' "$d/lio.yaml" >runs/v85/lio.yaml
for k in flat rolling;do for s in 100 101;do
 test ! -e runs/usage-hold/PAUSED
 dir=data/v85/lidar/$s-$k
 if test -e "$dir/result.json";then continue;fi
 "$d/fb/fastlio_mapping" --ros-args --params-file "$PWD/runs/v85/lio.yaml" >"runs/v85/fast-$s-$k.log" 2>&1 & pid=$!
 trap 'kill -INT "$pid" 2>/dev/null || true' EXIT
 python3 -u v85/spin.py "$s" "$k"
 kill -INT "$pid";wait "$pid" || true;trap - EXIT
 test ! -e runs/usage-hold/PAUSED
 PYTHONPATH=$PWD .local/model5/bin/python v85/kiss.py "$dir"
done;done
