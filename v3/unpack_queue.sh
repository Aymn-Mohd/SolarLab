set -eu
while ! test -f "runs/v3/$1.exit"; do sleep 5; done
test "$(cat "runs/v3/$1.exit")" = 0
bash v3/unpack_test.sh "$2"
