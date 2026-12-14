#!/bin/bash
set -euo pipefail
cd "$(dirname "$(realpath "$0")")/.."
kit=${ISAAC_PYTHON:-$HOME/isaac-sim/isaac-sim-standalone-5.1.0-linux-x86_64/python.sh}
test -x "$kit" || { echo 'Set ISAAC_PYTHON to the installed Isaac python.sh';exit 2; }
if [[ ${1:-} != --check && -z ${DISPLAY:-} ]];then echo 'Run from a terminal inside the ZBOX graphical desktop. No DISPLAY in this shell.';exit 2;fi
mkdir -p .local runs/v7
exec 9>.local/gpu.lock
flock -n 9 || { echo 'Another SolarLab GPU job holds the lock. Try after it finishes.';exit 75; }
export SL_GUI_CHECK=0
if [[ ${1:-} == --check ]];then export SL_GUI_CHECK=1;elif [[ $# != 0 ]];then exit 2;fi
exec "$kit" -u "$PWD/v7/gui.py" > >(tee "$(mktemp "$PWD/runs/v7/gui.XXXXXX")") 2>&1
