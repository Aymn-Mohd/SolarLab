#!/bin/bash
set -euo pipefail
cd "$(dirname "$(realpath "$0")")/.."
guard(){ test ! -e runs/usage-hold/PAUSED || exit 75; }
guard
tag=$1;site=$2;out=$3;shift 3
test ! -e "$out";sha256sum -c "$site/ready.sha256"
ulimit -c 0
bash v88/gpu.sh "$tag" "$site" --out "$out" "$@"
guard
if test -d "$out/motion";then .local/v8/bin/python v88/movie.py "$out";fi
guard
if test -f "$out/done.json";then
 .local/v8/bin/python -m v85.orb "$out" --forward-rgbd
 guard
 bash v88/boq.sh "$tag-boq" "$out"
fi
guard
.local/v8/bin/python v88/audit.py "$site" "$out" "runs/v88/$tag.csv"
