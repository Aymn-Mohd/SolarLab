set -eo pipefail
d=$PWD/releases/v0.6-dev
mkdir -p "$d"
stage=$(mktemp -d "$PWD/.local/pack06.XXXXXX")
git archive HEAD README.md docs notes/decisions.md bin/solarlab twin studio solar sim.py configs/farm.yaml v3/farm.yaml tools/render.py tools/dubai_scene.py assets/README.md assets/sky.py assets/fetch.sh requirements.txt v3/launch v6 |tar xf - -C "$stage"
git rev-parse HEAD > "$stage/SOURCE_COMMIT"
tar cf - data/v1/{100,101}/dry/{mission,done,source/layout}.json data/dubai/none-45-12/snapshot.json assets/diffuse.exr |tar xf - -C "$stage"
tar -C "$stage" -czf "$d/source.tar.gz" .
cp studio/dist/SolarLab-Studio.html docs/{data_schema,v06}.md notes/decisions.md "$d/"
cp data/v6/{rviz.png,dunes-*.png,terrain.zip} "$d/"
cp data/v6/paired/dry/0000.png "$d/dirty.png"
cp data/v6/paired/heavy/0000.png "$d/washed.png"
cp data/v6/ir/100-002-10.png "$d/hotspot.png"
tar -czf "$d/sample.tar.gz" data/v6/camera-ms data/v6/paired/{live,preset.json} data/v6/ir data/v6/paired/{dry,heavy}.json
