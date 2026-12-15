set -eu
export SOLAR_DRIVE_ROOT=$PWD/data/v87/c/$1 PYTHONPATH=$PWD OPENBLAS_NUM_THREADS=1
mkdir "$SOLAR_DRIVE_ROOT"
guard(){ test ! -e runs/usage-hold/PAUSED || exit 75; }
guard; bash v87/lanes.sh "$1"
for k in flat rolling; do guard; bash v85/gpu.sh "$1-$k" v85/drive.py "$k" --crop-ground; done
for k in flat rolling; do for arm in stream full;do guard; flags=();if [[ $arm == stream ]];then flags+=(--stream);fi; .local/v8/bin/python -m v85.sensor_run --terrain "$k" --out "$SOLAR_DRIVE_ROOT/$arm-drive-$k" --motion physics --fast-npz "${flags[@]}"; done;done
.local/v8/bin/python v85/contact_check.py
python3 - "$SOLAR_DRIVE_ROOT/contact.json" <<'PY'
import json,sys
assert all(not any(r[k] for k in ('penetrations','lift','stalls')) for r in json.load(open(sys.argv[1])))
PY
