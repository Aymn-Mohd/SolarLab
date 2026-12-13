set -e
while ! test -f runs/v1/finish.exit; do sleep 3; done
test "$(cat runs/v1/finish.exit)" = 0
.cpu/bin/python tools/expand.py
