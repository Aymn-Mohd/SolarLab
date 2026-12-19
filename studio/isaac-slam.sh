#!/bin/bash
# Live Isaac Sim + ROS 2 Humble + FAST-LIO2 SLAM for all three SolarLab maps.
# Usage:
#   bash studio/isaac-slam.sh [sand|europe|agri] [--physics|--kinematic] [--night] [--variable-speed] [--target-row N] [--live-weather] [--live-hour H] [--rviz] [--no-rsp] [--check] [--out DIR ...]
# If no map is given, uses `map:` from configs/maps.yaml.
set -euo pipefail
cd "$(dirname "$(realpath "$0")")/.."
test ! -e runs/usage-hold/PAUSED || exit 75

name=
if [[ $# -gt 0 && $1 != --* ]]; then name=$1; shift; fi
use_rviz=0
use_rsp=1
rgb_only=0
sweeps_only=0
out_dir=
pass=()
while [[ $# -gt 0 ]]; do
  case "$1" in
    --rviz) use_rviz=1; shift ;;
    --no-rsp) use_rsp=0; pass+=("$1"); shift ;;
    --rgb-only) rgb_only=1; pass+=("$1"); shift ;;
    --sweeps-only) sweeps_only=1; pass+=("$1"); shift ;;
    --out) out_dir=$2; pass+=("$1" "$2"); shift 2 ;;
    *) pass+=("$1"); shift ;;
  esac
done

read -r name stage_dir < <(.local/v8/bin/python - "$name" <<'PY'
import sys, yaml
c = yaml.safe_load(open('configs/maps.yaml'))
m = sys.argv[1] or c['map']
if m not in c['maps']: sys.exit(f"Unknown map '{m}'. Choose: {', '.join(c['maps'])}")
print(m, c['out'])
PY
)

if [[ -z $out_dir && " ${pass[*]} " != *" --check "* && -z ${DISPLAY:-} ]]; then
  echo 'Launch desktop live SLAM from the ZBOX graphical desktop (or pass --check / --out DIR).'
  exit 2
fi

mkdir -p runs/slam .local
exec 9>.local/gpu.lock
flock -n 9 || { echo 'Another SolarLab GPU job holds the lock.'; exit 75; }

export PYTHONPATH="$PWD"
export ROS_DISTRO=humble
export RMW_IMPLEMENTATION=rmw_fastrtps_cpp
export ROS_DOMAIN_ID="${SOLAR_SLAM_DOMAIN:-105}"
export ROS_LOCALHOST_ONLY=1

kit="${ISAAC_PYTHON:-$HOME/isaac-sim/isaac-sim-standalone-5.1.0-linux-x86_64/python.sh}"
bridge_lib="$HOME/isaac-sim/isaac-sim-standalone-5.1.0-linux-x86_64/exts/isaacsim.ros2.bridge/humble/lib"
lio_pid=
rsp_pid=
rviz_pid=
lio_dir="runs/slam/lio-$name-$(date +%s)-$$"
mkdir -p "$lio_dir/PCD"

cleanup() {
  if [[ -n $rviz_pid ]]; then kill "$rviz_pid" 2>/dev/null || true; fi
  if [[ -n $rsp_pid ]]; then kill "$rsp_pid" 2>/dev/null || true; fi
  if [[ -n $lio_pid ]]; then
    kill -INT "$lio_pid" 2>/dev/null || true
    wait "$lio_pid" 2>/dev/null || true
  fi
  if [[ -n $out_dir && -d $out_dir ]]; then
    cp -f "$lio_dir/fastlio.log" "$out_dir/fastlio.log" 2>/dev/null || true
    for pcd in "$lio_dir/PCD/scans.pcd" "$PWD/.local/v6/fast/PCD/scans.pcd" "$lio_dir/fastlio_map.pcd"; do
      if [[ -s $pcd ]]; then
        mv -f "$pcd" "$out_dir/fastlio_map.pcd"
        break
      fi
    done
  fi
}
trap cleanup EXIT

if [[ $rgb_only == 0 && $sweeps_only == 0 ]]; then
  rm -f "$PWD/.local/v6/fast/PCD/scans.pcd"
  (
    set +u
    source twin/env.sh
    set -u
    export ROS_DOMAIN_ID="${SOLAR_SLAM_DOMAIN:-105}"
    export RMW_IMPLEMENTATION=rmw_fastrtps_cpp
    export ROS_LOCALHOST_ONLY=1
    d="$PWD/.local/v6"
    export LD_LIBRARY_PATH="$d/minstall/lib:$d/fb:${LD_LIBRARY_PATH:-}"
    cd "$lio_dir"
    exec "$d/fb/fastlio_mapping" --ros-args --params-file "$OLDPWD/maps/lio.yaml"
  ) >"$lio_dir/fastlio.log" 2>&1 9>&- &
  lio_pid=$!
  sleep 1
fi

if [[ $rgb_only == 0 && $sweeps_only == 0 && $use_rsp == 1 ]]; then
  (
    set +u
    source twin/env.sh
    set -u
    export ROS_DOMAIN_ID="${SOLAR_SLAM_DOMAIN:-105}"
    export RMW_IMPLEMENTATION=rmw_fastrtps_cpp
    export ROS_LOCALHOST_ONLY=1
    exec ros2 launch "$PWD/launch/rover_state_publisher.launch.py" config:="$PWD/configs/solarlab.yaml"
  ) >"$lio_dir/rsp.log" 2>&1 9>&- &
  rsp_pid=$!
fi

if [[ $use_rviz == 1 ]]; then
  (
    set +u
    source twin/env.sh
    set -u
    export ROS_DOMAIN_ID="${SOLAR_SLAM_DOMAIN:-105}"
    export RMW_IMPLEMENTATION=rmw_fastrtps_cpp
    export ROS_LOCALHOST_ONLY=1
    exec rviz2 -d "$PWD/maps/slam.rviz"
  ) >"$lio_dir/rviz.log" 2>&1 9>&- &
  rviz_pid=$!
fi

LD_LIBRARY_PATH="$bridge_lib:${LD_LIBRARY_PATH:-}" "$kit" -u "$PWD/maps/live_slam.py" "$stage_dir/SolarLab-Maps.usda" --map "$name" --inputs "$stage_dir/inputs.json" "${pass[@]}" 9>&-
