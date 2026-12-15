set -eo pipefail
test ! -e runs/usage-hold/PAUSED
d=$PWD/releases/v0.8-dev
mkdir -p "$d"
stage=$(mktemp -d "$PWD/.local/pack08.XXXXXX")
git archive HEAD README.md docs notes/decisions.md bin/solarlab twin studio solar sim.py configs/farm.yaml v3/farm.yaml tools/render.py tools/dubai_scene.py assets/README.md requirements.txt v3/launch v6 v7 v8 |tar xf - -C "$stage"
git rev-parse HEAD > "$stage/SOURCE_COMMIT"
tar -C "$stage" -czf "$d/source.tar.gz" .
tar -czf "$d/sample.tar.gz" data/v6/paired/live/snapshot.json data/v8/{reference/layout.json,stream-100-5-flat,stream-100-5-rolling,physical,first-ros,physical-ros,contact3,pv,ir,pose}
cp studio/dist/SolarLab-Studio.html docs/{data_schema,licences,v08}.md data/v8/{view.png,pairs.json,retrieval.json} "$d/"
