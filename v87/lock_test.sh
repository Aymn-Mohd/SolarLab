set -eu
name=locktest-$$
exec 8>.local/gpu.lock
flock -n 8 || exit 75
code=0
ISAAC_PYTHON=/bin/false bash v85/gpu.sh "$name" unused.py || code=$?
test "$code" = 75 && test ! -e "runs/v85/$name.csv"
