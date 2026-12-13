set -eu
while ! test -f runs/v3/extend.exit; do sleep 10; done
test "$(cat runs/v3/extend.exit)" = 0
sha256sum -c v3/grid_protocol.sha256
.train/bin/python v3/grid.py
