set -eu
for seed in 100 101;do
 for stage in seedling mid harvested;do
  test ! -e runs/usage-hold/PAUSED
  key=agrisolar-$seed-$stage
  bash v88/prepare.sh data/v88/integration/more/$key data/v88/parks/$key
  ln -s ../parks/$key data/v88/verified/
 done
done
test ! -e runs/usage-hold/PAUSED
bash v88/web.sh data/v88/allweb data/v88/verified/*-mature data/v88/verified/*-{seedling,mid,harvested}
