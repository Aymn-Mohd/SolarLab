set -eo pipefail
root=$PWD
guard(){ test ! -e "$root/runs/usage-hold/PAUSED" || exit 75; }
guard
d=$root/data/v87/c/$1
mkdir "$d"
git rev-parse HEAD > "$d/SOURCE_COMMIT"
git archive HEAD README.md docs notes/decisions.md bin/solarlab twin studio solar sim.py configs/farm.yaml v3/farm.yaml tools/render.py tools/dubai_scene.py assets/README.md requirements.txt v3/launch v6 v7 v8 v85 v86 v87 v88 | gzip >"$d/source.tar.gz"
cd "$d";tar xzf source.tar.gz
export UV_OFFLINE=1 PYTHONPATH=$PWD OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
mkdir -p runs data/v8
mkdir -p data/v8/reference data/v8energy/cache/pvgis
cp "$root/data/v8/reference/layout.json" data/v8/reference/
cp "$root/data/v8energy/cache/pvgis/dubai_tmy_2005-2023_h1.json" data/v8energy/cache/pvgis/
sha256sum data/v8/reference/layout.json data/v8energy/cache/pvgis/*.json
ln -s "$root/runs/usage-hold" runs/usage-hold
export PATH=$HOME/.local/bin:$PATH
uv venv --python 3.12 .cpu
uv pip sync --python .cpu/bin/python v87/cpu.lock
guard
bash v8/setup.sh
guard
npm --prefix studio ci --offline
npm --prefix studio test
npm --prefix studio run build
guard
bash v8/run.sh demo --stream --out data/v8/fresh --fast-npz
cmp data/v8/fresh/history.json "$root/data/v8/stream-100-5-flat/history.json"
guard
.cpu/bin/python -m v88.layout --preset agrisolar --seed 100 --stage mature --out data/park
cmp data/park/layout.json "$root/data/v88/layout/agrisolar-100-mature/layout.json"
guard
.cpu/bin/python -m pytest v8/energy/tests v8/farm/tests v88/test_layout.py -q -p no:cacheprovider
echo CLEAN_PASS
