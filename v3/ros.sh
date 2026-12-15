set -e
source /opt/ros/humble/setup.bash
export ROS_LOCALHOST_ONLY=1 ROS_DOMAIN_ID=84
/usr/bin/python3 v3/ros.py "$1" "$2" "${3:-20}"
ros2 bag info "$2"
ros2 bag play "$2" --rate 20 --clock 20
