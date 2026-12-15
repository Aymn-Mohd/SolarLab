set -eu
export PYTHONPATH=$PWD OPENBLAS_NUM_THREADS=1
d=$PWD/data/v87/c/$1
mkdir "$d"
python3 - "$d" <<'PY'
from pathlib import Path
from v87.orb_runner import watch,sys
d=Path(sys.argv[1])
with (d/'timeout.log').open('w') as f:assert watch(['sleep','5'],d,f,2,.15,.05)==124
PY
src=$PWD/data/v88/rtx2/dubai-100-mature
for mode in stock fast;do
 test ! -e runs/usage-hold/PAUSED
 p=$d/$mode;mkdir -p "$p/nav"
 ln -s "$src"/{frames.json,done.json} "$p/"
 ln -s "$src"/nav/{rgb,depth,rgb.txt,groundtruth.txt} "$p/nav/"
 flags=();if [[ $mode == fast ]];then flags+=(--fast-orb);fi
 /usr/bin/time -f '%e sec RSS %M' .local/v8/bin/python -m v85.orb "$p" --forward-rgbd "${flags[@]}"
 grep -q '"valid": true' "$p/scores.json"
done
grep SLB7 "$d/fast/nav/rgbd/tracker.log"
