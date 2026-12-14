set -eu
out=$1;shift
test ! -e runs/usage-hold/PAUSED
.local/v8/bin/python -m v88.build "$out" "$@"
node v88/build.mjs "$out"
test ! -e runs/usage-hold/PAUSED
bash v88/qa.sh "$out"
