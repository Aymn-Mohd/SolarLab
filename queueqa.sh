set -eu
while ! test -e runs/v1/traversal.exit; do sleep 1; done
bash qa.sh
