set -eu
label=$1
release=$PWD/releases/$label
dest=$(mktemp -d "$PWD/.local/unpacked.XXXXXX")
echo "$dest"
unset PYTHONPATH
export UV_OFFLINE=1 UV_NO_CACHE=1
cd "$release"
sha256sum -c SHA256SUMS
tar xzf SolarLab-0.3-software.tar.gz -C "$dest"
tar xf SolarLab-0.3-dataset.tar -C "$dest"
cd "$dest/SolarLab-0.3-software"
bash v3/preflight.sh
bash v3/install.sh "$dest/env"
export PATH="$dest/env/bin:$PATH"
cd "$dest"
solarlab run custom --seed 1629 --policy weekly
solarlab verify custom
solarlab run copy --seed 1629 --policy weekly
cmp custom/checksums.json copy/checksums.json
solarlab snapshot custom --day 45 --hour 12
python -I SolarLab-0.3/baseline.py SolarLab-0.3
python -I - <<'PY'
from solar.io import reload
from solar.loader import Dataset
x=Dataset('SolarLab-0.3')
assert x.verify()
print('Verified extracted files and demo',reload('custom')[-1])
PY
if test "$label" = full; then
  cd SolarLab-0.3-software
  python -I v3/predict.py --hour 12 sample/first/crops/0008-r001_p001.png
  python -I v3/predict.py --hour 12 --ratio .84 sample/first/crops/0008-r001_p001.png
fi
