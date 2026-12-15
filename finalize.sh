set -eu
while ! test -f runs/v1/learn.exit; do sleep 3; done
test "$(cat runs/v1/learn.exit)" = 0
bash finish.sh
