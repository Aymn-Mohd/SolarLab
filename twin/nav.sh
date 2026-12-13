set -e
source twin/env.sh
export ROS_DOMAIN_ID=91
"$h/lib/nav2_controller/controller_server" --ros-args --params-file twin/config/nav.yaml &
c=$!
"$h/lib/robot_localization/ekf_node" --ros-args -r __node:=ekf_filter_node --params-file twin/config/ekf.yaml &
e=$!
"$h/lib/nav2_lifecycle_manager/lifecycle_manager" --ros-args -p use_sim_time:=true -p autostart:=true -p "node_names:=['controller_server']" &
l=$!
trap 'kill -INT $c $e $l 2>/dev/null || true; wait' EXIT
python3 -m twin.nav "$1"
