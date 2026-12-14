set -e
source twin/env.sh
export ROS_DOMAIN_ID=89 LIBGL_ALWAYS_SOFTWARE=1 DISPLAY=:97
d=$PWD/.local/v6/sys/usr
export LD_LIBRARY_PATH=$d/lib/x86_64-linux-gnu:$LD_LIBRARY_PATH
pids=()
trap 'kill "${pids[@]}" 2>/dev/null || true' EXIT
"$d/bin/Xvfb" :97 -screen 0 1440x900x24 -nolisten tcp & pids+=($!)
sleep 1
/opt/ros/humble/lib/robot_state_publisher/robot_state_publisher twin/rover.urdf --ros-args -p use_sim_time:=true & pids+=($!)
rviz2 -d "$PWD/twin/rviz.rviz" --ros-args -p use_sim_time:=true & pids+=($!)
sleep 5
bin/solarlab replay data/v6/hour/chunk-000000000 --speed 1 & pids+=($!)
sleep 14
.cpu/bin/python -c "from PIL import ImageGrab;ImageGrab.grab(xdisplay=':97').save('data/v6/rviz.png')"
