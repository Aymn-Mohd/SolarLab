set -eu
old=$PWD;bundle=$old/runs/v3/bundle
cd "$bundle"
isolated=$(mktemp -d "$old/.local/test-install.XXXXXX")
echo "$isolated"
unset PYTHONPATH
export UV_OFFLINE=1 UV_NO_CACHE=1
bash v3/install.sh "$isolated/env"
cd "$isolated"
export PATH="$isolated/env/bin:$PATH"
python -I -c "import solar;print(solar.__file__)"
solarlab run fresh --seed 1620 --policy weekly
solarlab verify fresh
solarlab run repeat --seed 1620 --policy weekly
cmp fresh/checksums.json repeat/checksums.json
solarlab snapshot fresh --policy weekly --day 45
solarlab import-log calibrated --log "$bundle/v3/synthetic.csv"
solarlab run rerun --config calibrated/calibrated.yaml --seed 1620
solarlab verify rerun
python -I "$bundle/v3/baseline.py" "$old/data/v3/SolarLab-0.3"
python -I - <<'PY'
from solar.io import reload
r=reload('fresh')[-1]
assert r['cleans']>0 and r['inspections']>0 and r['meter_kwh']>0
print('PASS fresh deterministic closed-loop mission',r)
PY
