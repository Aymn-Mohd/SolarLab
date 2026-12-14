#!/bin/bash
set -eo pipefail
cd "$(dirname "$(realpath "$0")")/.."
test ! -e runs/usage-hold/PAUSED
export PYTHONPATH=$PWD OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 ROS_DOMAIN_ID=104
case "$1" in
 poses|demo|compare|pv|studio) module=$1;shift;.local/v8/bin/python -m v8.$module "$@" ;;
 export) source twin/env.sh;python3 -m v8.export "$2" "$3";bin/solarlab audit --data "$3";;
 *) echo 'poses | demo --out DIR | export DIR ROSDIR | compare | pv | studio';exit 2;;
esac
