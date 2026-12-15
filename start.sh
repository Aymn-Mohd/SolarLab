set -eu
while [ ! -f runs/v1/libs.exit ]; do sleep 1; done
test "$(cat runs/v1/libs.exit)" = 0
bash isaac.sh "$PWD/data/v1/100/dry/none-45-12" smoke
