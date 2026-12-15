set -e
source twin/env.sh
export ROS_DOMAIN_ID=96
d=$PWD/.local/v6
export LD_LIBRARY_PATH=$d/minstall/lib:$d/fb:$LD_LIBRARY_PATH
sed 's/scan_rate: 20/scan_rate: 10/' "$d/lio.yaml" >runs/v7/lio.yaml
run_case(){
 local dir=data/v7/lidar/$1-$2-$3-$4-$5
 if test -f "$dir/result.json";then return;fi
 echo "$(date -Is) $dir"
 "$d/fb/fastlio_mapping" --ros-args --params-file "$PWD/runs/v7/lio.yaml" >"runs/v7/$(basename "$dir").log" 2>&1 & pid=$!
 trap 'kill -INT "$pid" 2>/dev/null || true' EXIT
 python3 -u v7/matched.py "$@"
 kill -INT "$pid";wait "$pid" || true;trap - EXIT
 PYTHONPATH=$PWD .local/model5/bin/python v7/kiss.py "$dir"
}
for terrain in flat rolling;do for s in 100 101;do run_case "$s" 6 portrait .02 "$terrain";done;done
for p in 5 6 7 8 10;do for g in portrait landscape double;do for n in 0 .01 .02 .05;do for s in 100 101;do run_case "$s" "$p" "$g" "$n" flat;done;done;done;done
