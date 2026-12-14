set -eu
src=$1;shift
for p in "$@";do
 test ! -e runs/usage-hold/PAUSED
 bash v88/prepare.sh "$src/$p" "data/v88/parks/$p-100-mature" || echo "failed $p"
done
