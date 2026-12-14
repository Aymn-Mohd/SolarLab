#!/bin/bash
set -eo pipefail
export PYTHONPATH=$PWD PXR_WORK_THREAD_LIMIT=3 ROS_DOMAIN_ID=107
guard(){ test ! -e runs/usage-hold/PAUSED; }
for k in flat rolling;do
 guard
 test -f data/v85/drive-$k/trace.json
 for arm in stream full;do
  guard
  flags=()
  if test "$arm" = stream;then flags+=(--stream);fi
  d=data/v85/$arm-drive-$k
  if ! test -e "$d/complete.json";then
   .local/v8/bin/python -m v85.sensor_run --terrain "$k" --out "$d" --motion physics "${flags[@]}"
  fi
 done
 guard
 d=data/v85/stream-drive-$k
 .local/v8/bin/python -m v85.tiles "$d"
 if ! test -e "$d-ros/manifest.json";then
  (source twin/env.sh;python3 -m v8.export "$d" "$d-ros")
 fi
 guard
 bin/solarlab audit --data "$d-ros"
 guard
 sub=$(mktemp -d data/v85/resume-$k.XXXXXX)
 cp "$d"/run.json "$d"/00{0??,1[0-5]?}.npz "$sub/"
 .local/v8/bin/python -m v85.sensor_run --terrain "$k" --out "$sub" --motion physics --stream
 cmp "$d/history.json" "$sub/history.json"
 echo CHECKPOINT_OK "$k"
done
python3 -m v85.contact_check
