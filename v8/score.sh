set -e
ulimit -c 0
test ! -e runs/usage-hold/PAUSED
.local/v8/bin/python -m v8.scores "$1"
