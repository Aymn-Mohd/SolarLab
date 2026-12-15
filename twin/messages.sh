set -e
cd "$(dirname "$(realpath "$0")")/.."
source /opt/ros/humble/setup.bash
colcon --log-base .local/roslog build --base-paths twin/ros --build-base .local/rosbuild --install-base .local/rosinstall --merge-install --cmake-args -DPython3_EXECUTABLE=/usr/bin/python3
