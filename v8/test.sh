set -eo pipefail
test ! -e runs/usage-hold/PAUSED
export PLAYWRIGHT_BROWSERS_PATH=$PWD/.local/browsers
.local/viewqa/bin/python v8/view_test.py
npm --prefix studio test
npm --prefix studio run build
bash v7/check.sh
