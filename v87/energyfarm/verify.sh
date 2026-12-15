#!/bin/bash
# v0.8.7 Phase A energy/farm verification (CPU only, single-thread jobs run concurrently, nice 19).
#   bash v3/launch v87ef-<tag> bash v87/energyfarm/verify.sh <tag> farm|energy [base_tag]
# Outputs and logs: data/v87/energyfarm/<tag>/ (refuses to reuse an existing directory).
# Stops before every step if runs/usage-hold/PAUSED exists.
set -u
cd "$(dirname "$(realpath "$0")")/../.."
export PYTHONPATH=$PWD PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
tag=$1; kind=$2; base=${3:-}
O=data/v87/energyfarm/$tag
PY="nice -n 19 .cpu/bin/python"
W=data/v8energy/weather/dubai_sarah3_2023.csv
paused(){ if test -e runs/usage-hold/PAUSED; then echo "PAUSED present, stopping before: $*"; echo PAUSED > "$O/STATUS"; exit 3; fi; }
if test -e "$O"; then echo "refusing to reuse $O"; exit 4; fi
mkdir -p "$O"
{ git rev-parse HEAD; git status --short -- v8/energy v8/farm v87/energyfarm; git diff --stat -- v8/energy v8/farm; } > "$O/rev.txt"
echo "== $(date -u +%FT%TZ) start $tag $kind load: $(cat /proc/loadavg)"
paused "$kind jobs"
pids=()
job(){ local name=$1; shift; ( s=$(date +%s.%N); "$@" > "$O/$name.log" 2>&1; rc=$?; e=$(date +%s.%N);
       echo "$name rc=$rc wall_s=$(awk "BEGIN{printf \"%.2f\", $e - $s}")" >> "$O/jobs.txt" ) & pids+=($!); }
if [[ $kind == farm ]]; then
  job pytest-farm $PY -m pytest v8/farm/tests -q -p no:cacheprovider
  job dump $PY v87/energyfarm/farm_dump.py "$O/dump"
  job time $PY v87/energyfarm/farm_time.py "$O/farm_time.json" 5
  test -e v87/energyfarm/log_check.py && job logcheck $PY v87/energyfarm/log_check.py
else
  job pytest-energy $PY -m pytest v8/energy/tests -q -p no:cacheprovider
  job annual $PY -m v8.energy annual $W --seed 100 --out "$O/annual-2023-seed100.json"
  job paired $PY -m v8.energy paired $W --seed 100 --out "$O/paired-2023-seed100.json"
  job half144 $PY -m v8.energy paired $W --seed 100 --topology half144 --out "$O/paired-2023-seed100-half144.json"
  job local $PY -m v8.energy paired $W --seed 100 --mppt local --out "$O/paired-2023-seed100-localmppt.json"
  job annual-mar-h144 $PY -m v8.energy annual $W --seed 100 --topology half144 \
      --start 2023-03-01 --end 2023-03-31 --out "$O/annual-2023-03-seed100-half144.json"
fi
for p in "${pids[@]}"; do wait "$p"; done
cat "$O/jobs.txt"
paused "compare"
if [[ -n $base ]]; then
  B=data/v87/energyfarm/$base
  if [[ $kind == farm ]]; then $PY v87/energyfarm/farm_cmp.py "$B/dump" "$O/dump" > "$O/cmp.json"; rc=$?
  else $PY v87/energyfarm/energy_cmp.py "$B" "$O" > "$O/cmp.json"; rc=$?; fi
  cat "$O/cmp.json"; echo "cmp rc=$rc"
  echo "cmp=$rc" > "$O/STATUS"
else
  echo base > "$O/STATUS"
fi
grep -h "passed\|failed\|error" "$O"/pytest-*.log | tail -3
echo "== $(date -u +%FT%TZ) done $tag"
