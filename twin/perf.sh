set -eo pipefail
d="$PWD/$1"
mkdir "$d"
export ROS_DOMAIN_ID=104
/usr/bin/time -v -o "$d/twin.time" bin/solarlab twin --hours .1 --seed 100 --speed 12000 --period 1 --chunk 60 --config twin/day.json --out "$d/twin"
bin/solarlab audit --data "$d/twin"
/usr/bin/time -v -o "$d/model.time" bin/solarlab eval --data "$d/twin" --model twin.examples:Ratio
/usr/bin/time -v -o "$d/flow.time" bin/solarlab eval --data data/v5/bench/e1a/isaac-compact/raw-0/100-000 --model twin.examples:Flow
/usr/bin/time -v -o "$d/studio.time" node studio/cli.js default "$d/example.zip"
sha256sum "$d/example.zip"
grep -hE 'Elapsed|Maximum resident' "$d"/*.time
