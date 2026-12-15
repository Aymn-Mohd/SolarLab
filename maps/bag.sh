set -e
test ! -e runs/usage-hold/PAUSED
source twin/env.sh
python3 -m maps.bag "$@"
