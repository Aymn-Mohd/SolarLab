set -eu
export PLAYWRIGHT_BROWSERS_PATH=$PWD/.local/browsers
.local/viewqa/bin/python v88/webqa.py "$1"
