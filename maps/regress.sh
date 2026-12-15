set -eu
test ! -e runs/usage-hold/PAUSED
mkdir -p "$1/data/v8dust"
cp data/v8dust/site.json "$1/data/v8dust"
root=$PWD
(cd "$1" && node "$root/v8/dust/test.mjs")
if test -e data/v8dust/tests.json;then cmp data/v8dust/tests.json "$1/data/v8dust/tests.json";fi
node --test studio/test.js
