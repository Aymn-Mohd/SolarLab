set -eu
test ! -e runs/usage-hold/PAUSED
mkdir "$1"
cp runs/maps/rc/in1/inputs.json "$1/"
node maps/web.mjs "$1"
export PLAYWRIGHT_BROWSERS_PATH=$PWD/.local/browsers
.local/viewqa/bin/python -u maps/check_web.py "$1"
