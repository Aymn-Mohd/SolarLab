set -eu
root=$PWD
d=$(mktemp -d "$root/data/v87/ir-refactor.XXXXXX");echo "$d";cd "$d"
ln -s "$root/runs" runs
for v in v85 v8 v7;do
 test ! -e runs/usage-hold/PAUSED
 /usr/bin/time -f "$v %e s" python3 "$root/$v/thermal.py" > "$v.log"
 for f in results.json summary.json raw-0.png raw-10.png view-0.png view-10.png;do
  cmp data/$v/ir/$f "$root/data/$v/ir/$f"
 done
 echo "$v exact"
done
