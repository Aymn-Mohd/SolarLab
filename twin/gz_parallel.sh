set -e
source twin/gz_env.sh
pids=()
for n in "$@"; do
 (export GZ_SHARD=$n ROS_DOMAIN_ID=$((95+n)) HOME="$ROOT/.local/gzh$n" GAZEBO_MASTER_URI=http://127.0.0.1:$((11374+n))
 mkdir -p "$HOME"
 python3 -m twin.gazebo) >runs/v5/gz-$n.log 2>&1 &
 pids+=($!)
done
status=0
for pid in "${pids[@]}";do wait "$pid" || status=1;done
exit "$status"
