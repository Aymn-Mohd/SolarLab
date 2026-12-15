set -eu
name=$1;shift
bash v85/gpu.sh "$name" v8/dust/isaac.py "$name" --sequence "$@"
test ! -e runs/usage-hold/PAUSED
.local/v8/bin/python v8/dust/replay.py "$name" --isolated
