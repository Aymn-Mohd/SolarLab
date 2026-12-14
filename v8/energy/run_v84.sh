#!/bin/bash
# v0.8.4 energy runs (CPU, single thread, nice 19). Stops before any step if runs/usage-hold/PAUSED exists.
# Launch from the checkout root:  bash v3/launch v84-energy bash v8/energy/run_v84.sh [all|paired|annual]
set -eu
cd "$(dirname "$(realpath "$0")")/../.."
export PYTHONPATH=$PWD PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
PY="nice -n 19 .cpu/bin/python"
W=data/v8energy/weather; R=data/v8energy/results
step(){ if test -e runs/usage-hold/PAUSED; then echo "PAUSED present, stopping before: $*"; exit 3; fi; echo "== $(date -u +%FT%TZ) $*"; "$@"; }
what=${1:-all}
step $PY -m pytest v8/energy/tests -q -p no:cacheprovider
step $PY -m v8.energy fetch --years 2022 2023 --offline
mkdir -p $R
for f in $W/*.csv; do step bash -c "$PY -m v8.energy qa '$f' > '$R/qa-$(basename "$f" .csv).json'" || true; done
if [[ $what == all || $what == paired ]]; then
  for s in 100 101; do step $PY -m v8.energy paired $W/dubai_sarah3_2023.csv --seed $s --out $R/paired-2023-seed$s.json; done
  step $PY -m v8.energy paired $W/dubai_sarah3_2023.csv --seed 100 --topology half144 --out $R/paired-2023-seed100-half144.json
  step $PY -m v8.energy paired $W/dubai_sarah3_2023.csv --seed 100 --mppt local --out $R/paired-2023-seed100-localmppt.json
  step $PY -m v8.energy paired $W/dubai_sarah3_2022.csv --seed 100 --out $R/paired-2022-seed100.json
fi
if [[ $what == all || $what == annual ]]; then
  step $PY -m v8.energy annual $W/dubai_sarah3_2023.csv --seed 100 --out $R/annual-2023-seed100.json
  step $PY -m v8.energy annual $W/dubai_sarah3_2023.csv --seed 101 --out $R/annual-2023-seed101.json
  step $PY -m v8.energy annual $W/dubai_sarah3_2023.csv --seed 100 --wash-every-days 14 --out $R/annual-2023-seed100-wash14.json
  step $PY -m v8.energy annual $W/dubai_sarah3_2022.csv --seed 100 --out $R/annual-2022-seed100.json
  step $PY -m v8.energy annual $W/dubai_tmy.csv --seed 100 --out $R/annual-tmy-seed100.json
fi
step $PY -m v8.energy.provenance
echo "DONE $(date -u +%FT%TZ)"
