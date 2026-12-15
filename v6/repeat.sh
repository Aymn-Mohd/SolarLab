set -eo pipefail
root=$PWD
base=$(mktemp -d "$PWD/.local/before.XXXX")
git archive 0787487 twin studio bin/solarlab |tar xf - -C "$base"
mkdir "$base/.local";ln -s "$root"/.local/{overlay,rosinstall} "$base/.local/"
ln -s "$root/studio/node_modules" "$base/studio/node_modules"
ln -s "$root/data" "$base/data"
mkdir -p "$base/runs/v5"
opt=$(mktemp -d "$PWD/.local/opt.XXXX")
git archive d0a4a84 twin studio bin/solarlab |tar xf - -C "$opt"
ln -s "$base/.local" "$opt/.local"; ln -s "$root/studio/node_modules" "$opt/studio/node_modules"; ln -s "$root/data" "$opt/data";mkdir -p "$opt/runs/v5"
for i in 1 2 3;do
 order="before after"
 if test "$i" = 2;then order="after before";fi
 for mode in $order;do
   src=$opt; if test "$mode" = before;then src=$base;fi
   (cd "$src"; bash twin/perf.sh "data/v6/paired-$i-$mode")
 done
 cmp "data/v6/paired-$i-before/example.zip" "data/v6/paired-$i-after/example.zip"
 (source twin/env.sh; python3 -m twin.recovery data/v6/paired-$i-{before,after}/twin)
done
