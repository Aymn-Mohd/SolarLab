ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
source /opt/ros/humble/setup.bash
source "$ROOT/.local/rosinstall/local_setup.bash"
ov=$ROOT/.local/overlay
h=$ov/opt/ros/humble
export AMENT_PREFIX_PATH=$h:$AMENT_PREFIX_PATH LD_LIBRARY_PATH=$h/lib:$ov/usr/lib/x86_64-linux-gnu:$LD_LIBRARY_PATH
export PYTHONPATH=$ROOT:$h/local/lib/python3.10/dist-packages:$h/lib/python3.10/site-packages:$PYTHONPATH
export PATH=$ROOT/bin:$h/bin:$PATH ROS_LOCALHOST_ONLY=1 ROS_DOMAIN_ID=${ROS_DOMAIN_ID:-105} OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export ROS_LOG_DIR=$ROOT/runs/v5/roslog
