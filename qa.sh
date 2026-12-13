set -eu
base=$PWD/data/v1/100/dry
.cpu/bin/python tools/fixtures.py
.cpu/bin/python -c "from tools.snap import snap;snap(100,45,hour=9);snap(100,45,hour=15)"
bash private.sh bash monitor.sh qa "$base/repeat" qa "$base"/sweep{0..4} "$base"/none-45-{9,15} "$base/shadow"
