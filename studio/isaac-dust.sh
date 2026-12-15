#!/bin/bash
set -euo pipefail
cd "$(dirname "$(realpath "$0")")/.."
test ! -e runs/usage-hold/PAUSED || exit 75
if [[ " $* " != *" --ui-check "* ]];then : "${DISPLAY:?Use the ZBOX desktop}";fi
export PYTHONPATH=$PWD SL_DUST_ROVER=1
mkdir -p runs/v86
mkdir -p .local
export DUST_PROFILE=synced
test -f data/v8dust/synced/movie.json
exec bash v8/kit.sh v8/dust/isaac.py --gui "$@"
