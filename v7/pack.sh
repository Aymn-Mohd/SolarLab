set -eo pipefail
d=$PWD/releases/v0.7-dev
mkdir -p "$d"
stage=$(mktemp -d "$PWD/.local/pack07.XXXXXX")
git archive HEAD README.md docs notes/decisions.md bin/solarlab twin studio solar sim.py configs/farm.yaml v3/farm.yaml tools/render.py tools/dubai_scene.py assets/README.md assets/sky.py assets/fetch.sh requirements.txt v3/launch v6 v7 |tar xf - -C "$stage"
git rev-parse HEAD > "$stage/SOURCE_COMMIT"
tar cf - data/v1/{100,101}/dry/{mission,done,source/layout}.json data/dubai/none-45-12/snapshot.json assets/diffuse.exr |tar xf - -C "$stage"
tar -C "$stage" -czf "$d/source.tar.gz" .
cp studio/dist/SolarLab-Studio.html docs/{data_schema,v06,v07,licences}.md notes/decisions.md "$d/"
cp v6/{weights.sha256,upstream.lock} data/v7/rviz.png data/v7/ir/view-*.png "$d/"
cp data/v7/lidar/scores.csv "$d/lidar_trials.csv"
tar -czf "$d/sample.tar.gz" data/v6/camera-ms data/v6/paired/{live,preset.json} data/v7/ir data/v7/route/100/chunk-000000000
