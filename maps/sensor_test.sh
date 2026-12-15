set -e
test ! -e runs/usage-hold/PAUSED
mkdir "$1"
.local/v8/bin/python -m maps.observe data/maps/rc1/inputs.json "$2" "$1/sensors"
test ! -e runs/usage-hold/PAUSED
bash maps/bag.sh "$1/sensors" "$1/ros"
.local/v8/bin/python -m maps.thermal "$1/sensors" "$1/ir"
