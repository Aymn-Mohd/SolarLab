#!/bin/bash
# SolarLab drone (UAV Kestrel 7) in Isaac Sim 5.1: 3D lidar, RGB-D camera, MAVLink and ROS 2 Humble.
# Usage:
#   bash studio/isaac-drone.sh [sand|europe|agri] [--survey] [--ros2] [--rviz] [--mavlink URL|off]
#                              [--headless --max-time S] [--check] [--out DIR [--stills T...]]
# MAVLink goes to udpout:127.0.0.1:14550 (QGroundControl). Needs: pip install --target .local/pydeps pymavlink
# If no map is given, uses `map:` from configs/maps.yaml.
set -euo pipefail
cd "$(dirname "$(realpath "$0")")/.."
test ! -e runs/usage-hold/PAUSED || exit 75

name=
if [[ $# -gt 0 && $1 != --* ]]; then name=$1; shift; fi
use_rviz=0
use_rsp=1
use_ros2=0
out_dir=
pass=()
while [[ $# -gt 0 ]]; do
  case "$1" in
    --rviz) use_rviz=1; use_ros2=1; pass+=(--ros2); shift ;;
    --ros2) use_ros2=1; pass+=("$1"); shift ;;
    --no-rsp) use_rsp=0; pass+=("$1"); shift ;;
    --out) out_dir=$2; pass+=("$1" "$2"); shift 2 ;;
    *) pass+=("$1"); shift ;;
  esac
done

py_bin=".local/v8/bin/python"
[[ -x "$py_bin" ]] || py_bin="python3"
read -r name stage_dir < <("$py_bin" - "$name" <<'PY'
import sys, yaml
c = yaml.safe_load(open('configs/maps.yaml'))
m = sys.argv[1] or c['map']
if m not in c['maps']:
    sys.exit(f"Unknown map '{m}'. Choose: {', '.join(c['maps'])}")
print(m, c['out'])
PY
)

if [[ -z $out_dir && " ${pass[*]} " != *" --check "* && " ${pass[*]} " != *" --headless "* && -z ${DISPLAY:-} ]]; then
  echo 'Launch desktop Isaac Sim drone from the ZBOX graphical desktop (or pass --check, --headless or --out DIR).'
  exit 2
fi

kit="${ISAAC_PYTHON:-$HOME/isaac-sim/isaac-sim-standalone-5.1.0-linux-x86_64/python.sh}"
if [[ ! -x "$kit" ]]; then
  echo "Isaac Sim 5.1 launcher not found at $kit."
  echo "Set ISAAC_PYTHON, or fly without Isaac: python3 -m maps.drone"
  exit 2
fi

mkdir -p runs/drone .local
exec 9>.local/gpu.lock
flock -n 9 || { echo 'Another SolarLab GPU job holds the lock.'; exit 75; }

export PYTHONPATH="$PWD:$PWD/.local/pydeps"
export ROS_DISTRO=humble
export RMW_IMPLEMENTATION=rmw_fastrtps_cpp
export ROS_DOMAIN_ID="${SOLAR_SLAM_DOMAIN:-105}"
export ROS_LOCALHOST_ONLY=1

bridge_lib="$(dirname "$kit")/exts/isaacsim.ros2.bridge/humble/lib"
rsp_pid=
rviz_pid=
log_dir="runs/drone/isaac-$name-$(date +%s)-$$"
mkdir -p "$log_dir"

cleanup() {
  if [[ -n $rviz_pid ]]; then kill "$rviz_pid" 2>/dev/null || true; fi
  if [[ -n $rsp_pid ]]; then kill "$rsp_pid" 2>/dev/null || true; fi
}
trap cleanup EXIT

if [[ $use_ros2 == 1 && $use_rsp == 1 && -f twin/env.sh ]]; then
  (
    set +u
    source twin/env.sh
    set -u
    export ROS_DOMAIN_ID="${SOLAR_SLAM_DOMAIN:-105}"
    export RMW_IMPLEMENTATION=rmw_fastrtps_cpp
    export ROS_LOCALHOST_ONLY=1
    exec ros2 launch "$PWD/launch/drone_state_publisher.launch.py" config:="$PWD/configs/solarlab_drone.yaml"
  ) >"$log_dir/rsp.log" 2>&1 9>&- &
  rsp_pid=$!
fi

if [[ $use_rviz == 1 && -f twin/env.sh ]]; then
  (
    set +u
    source twin/env.sh
    set -u
    export ROS_DOMAIN_ID="${SOLAR_SLAM_DOMAIN:-105}"
    export RMW_IMPLEMENTATION=rmw_fastrtps_cpp
    export ROS_LOCALHOST_ONLY=1
    exec rviz2 -d "$PWD/maps/drone.rviz"
  ) >"$log_dir/rviz.log" 2>&1 9>&- &
  rviz_pid=$!
fi

LD_LIBRARY_PATH="$bridge_lib:${LD_LIBRARY_PATH:-}" "$kit" -u "$PWD/maps/drone_isaac.py" "$stage_dir/SolarLab-Maps.usda" --map "$name" --inputs "$stage_dir/inputs.json" "${pass[@]}" 9>&-
