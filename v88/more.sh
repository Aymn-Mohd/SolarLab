set -eu
mkdir -p data/v88/integration/more
for preset in agrisolar dubai tracker europe;do
 for stage in mature seedling mid harvested;do
  if [[ "$preset" != agrisolar && "$stage" != mature ]];then continue;fi
  for seed in 101 100;do
   test ! -e runs/usage-hold/PAUSED || exit 75
   if [[ $seed == 100 && $stage == mature ]];then continue;fi
   key=$preset-$seed-$stage
   d=data/v88/integration/more/$key
   .cpu/bin/python -m v88.layout --preset "$preset" --seed "$seed" --stage "$stage" --out "$d"
   test ! -e runs/usage-hold/PAUSED || exit 75
   if [[ $stage == mature ]];then
    bash v88/prepare.sh "$d" "data/v88/parks/$key" || echo "failed $key"
   fi
  done
 done
done
