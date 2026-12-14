set -eu
for DEV_SEED in 100 101;do
 export DEV_SEED
 test ! -e runs/usage-hold/PAUSED
 .local/v8/bin/python v87/sensor_gate.py
 for TERRAIN in flat rolling;do
  export TERRAIN
  test ! -e runs/usage-hold/PAUSED
  echo "$DEV_SEED $TERRAIN"
  bash v87/ray_gate.sh
 done
done
