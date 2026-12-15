#!/bin/bash
set -euo pipefail
cd "$(dirname "$(realpath "$0")")/.."
test ! -e runs/usage-hold/PAUSED || exit 75
if [[ " $* " == *" --ground "* || " $* " == *" --terrain "* ]]; then
    if [[ " $* " != *" --check "* && -z ${DISPLAY:-} ]];then echo 'Use the ZBOX desktop.';exit 2;fi
    export PYTHONPATH=$PWD
    mkdir -p runs/v86 .local
    exec bash v8/kit.sh v86/show.py "$@"
fi
kit=${ISAAC_PYTHON:-$HOME/isaac-sim/isaac-sim-standalone-5.1.0-linux-x86_64/python.sh}
test -x "$kit" || { echo 'Set ISAAC_PYTHON to the installed Isaac python.sh'; exit 2; }
export SL_GUI_CHECK=0 SL_GUI_TEST=0
case "${1:-}" in
    --check) export SL_GUI_CHECK=1 ;;
    --window-test) export SL_GUI_TEST=1 ;;
    "") ;;
    *) echo 'Usage: bash studio/isaac-gui.sh [--check|--window-test]'; exit 2 ;;
esac
if [[ $SL_GUI_CHECK == 0 && -z ${DISPLAY:-} ]]; then
    echo 'Run in a terminal inside the ZBOX graphical desktop. No DISPLAY in this shell.'
    exit 2
fi
mkdir -p .local runs/v7
exec 9>.local/gpu.lock
flock -n 9 || { echo 'Another SolarLab GPU job holds the lock. Try after it finishes.'; exit 75; }
log=$(mktemp "$PWD/runs/v7/gui.XXXXXX")
echo "SolarLab startup log: $log"
echo 'The first RTX shader build can take several minutes. If Ubuntu asks, choose Wait.'
# The native window can stop processing events during the driver shader build.
# Follow Kit progress from outside Python so the terminal remains informative.
(
    while ! grep -q 'STAGE_READY' "$log"; do
        sleep 10
        if grep -q 'STAGE_READY' "$log"; then break; fi
        kitlog=$(sed -n 's/^.*Logging to file: //p' "$log" |head -1)
        if [[ -f "$kitlog" ]]; then
            echo "SolarLab startup ($SECONDS s): $(tail -1 "$kitlog" |cut -c1-165)"
        fi
    done
) 9>&- &
watcher=$!
trap 'kill "$watcher" 2>/dev/null || true' EXIT
"$kit" -u "$PWD/v7/gui.py" 2>&1 | tee "$log" || {
    echo "Isaac exited with an error. See $log" >&2
    exit 1
}
