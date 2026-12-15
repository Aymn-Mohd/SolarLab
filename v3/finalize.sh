set -eu
while ! test -f runs/v3/grid.exit; do sleep 10;done
test "$(cat runs/v3/grid.exit)" = 0
.cpu/bin/python v3/verify.py --full
.cpu/bin/python v3/report.py --full
.cpu/bin/python v3/package.py full
