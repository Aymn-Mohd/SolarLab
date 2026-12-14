set -eo pipefail
root=$PWD;d=$(mktemp -d "$PWD/.local/check08.XXXXXX")
echo "$d"
cd "$d";tar xzf "$root/releases/v0.8.5-dev/source.tar.gz";tar xzf "$root/releases/v0.8.5-dev/sample.tar.gz"
export UV_OFFLINE=1 PYTHONPATH=$PWD OPENBLAS_NUM_THREADS=1
bash v8/setup.sh
.local/v8/bin/python -m unittest discover -s v8/farm/tests
bash v8/run.sh poses
bash v8/run.sh demo --stream --out data/v8/fresh
cmp data/v8/{fresh,stream-100-5-flat}/history.json
mkdir -p .local/overlay runs/v5
(cd "$root/.local/humble-debs" && sha256sum -c --quiet "$d/twin/overlay.sha256")
for f in "$root"/.local/humble-debs/*.deb;do dpkg-deb -x "$f" .local/overlay;done
npm --prefix studio ci --offline
npm --prefix studio run build
bash twin/messages.sh
bash v8/run.sh export data/v8/fresh data/v8/fresh-ros
bin/solarlab replay data/v8/fresh-ros --speed 60
bin/solarlab eval --data data/v8/fresh-ros --model twin.examples:Ratio |tee evaluation.json
python3 -c "import json;v=json.loads(open('evaluation.json').read().splitlines()[-1]);assert v['frames']==120 and not v['failed']"
.local/v8/bin/python -m v85.tiles data/v8/stream-100-5-flat
python3 -m v85.contact_check
cmp data/v85/contact.json "$root/data/v85/contact.json"
bin/solarlab audit --data data/v85/stream-drive-rolling-ros
echo CLEAN_PASS
