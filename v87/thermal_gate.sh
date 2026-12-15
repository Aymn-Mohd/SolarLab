set -eo pipefail
root=$PWD
d=$(mktemp -d "$root/data/v87/ir.XXXXXX");echo "$d";cd "$d"
ln -s "$root/runs" runs
python3 "$root/v85/thermal.py" >log
cmp data/v85/ir/results.json "$root/data/v85/ir/results.json"
cmp data/v85/ir/summary.json "$root/data/v85/ir/summary.json"
cat data/v85/ir/timings.json
