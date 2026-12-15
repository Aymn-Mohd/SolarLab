set -eu
node v87/js_gate.mjs dust
test ! -e runs/usage-hold/PAUSED
root=$PWD
work=$(mktemp -d "$PWD/data/v87/dust.XXXXXX")
mkdir -p "$work/data/v8dust"
ln -s "$root/data/v8dust/site.json" "$work/data/v8dust/site.json"
(cd "$work" && node "$root/v8/dust/test.mjs")
cmp "$work/data/v8dust/tests.json" data/v8dust/tests.json
node v8/dust/export.mjs "$1"
for f in summary.json movie.json impacts.json checkpoint.json;do cmp "data/v8dust/$1/$f" "data/v8dust/synced/$f";done
