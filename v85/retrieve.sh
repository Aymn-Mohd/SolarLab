#!/bin/bash
set -eo pipefail
test ! -e runs/usage-hold/PAUSED
exec 9>.local/gpu.lock
flock -n 9 || exit 75
nvidia-smi --query-gpu=timestamp,memory.used,utilization.gpu --format=csv,noheader,nounits -lms 250 >runs/v85/retrieval-$(date +%s).csv 9>&- &
p=$!
trap 'kill "$p" 2>/dev/null || true' EXIT
for name in thumb mix boq netvlad;do
 test ! -e runs/usage-hold/PAUSED
 device=cuda
 if test "$name" = thumb;then device=cpu;fi
 .local/v6/cuda/bin/python -m v85.retrieval "$name" "$device" data/v85/vpr/{100,101}-{plain,service}
done
