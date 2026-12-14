set -eu
root=$PWD
o=$(mktemp -d "$root/data/v87/b/energy.XXXXXX")
echo "$o"
mkdir -p "$o/data/v85"
ln -s "$root/.local" "$o/.local"
for d in v8 v8dust;do ln -s "$root/data/$d" "$o/data/$d";done
py=$root/.cpu/bin/python
"$py" v87/cache_test.py
(cd "$o" && "$py" "$root/v85/energy.py")
"$py" -c 'import json,sys;d=json.load(open(sys.argv[1]));m=max(x[-1] for x in d["sam"]);print("SAM max %",m*100);assert m<=.00025' "$o/data/v85/energy.json"
test ! -e runs/usage-hold/PAUSED
"$py" -m pytest v8/energy/tests -q -p no:cacheprovider
test ! -e runs/usage-hold/PAUSED
"$py" -m v8.energy annual data/v8energy/weather/dubai_sarah3_2023.csv --seed 100 --out "$o/annual.json"
