set -e
base=$1;mkdir "$base"
export ROS_DOMAIN_ID=89
args=(--hours .01 --period 1 --chunk 4 --seed 102 --weather twin/weather.csv)
bin/solarlab twin "${args[@]}" --speed 4 --out "$base"/crash &
p=$!
while ! test -e "$base"/crash/progress.json;do kill -0 "$p";sleep .1;done
kill -KILL "$p"
wait "$p" || true
bin/solarlab twin "${args[@]}" --speed 60 --out "$base"/crash --resume
bin/solarlab twin "${args[@]}" --speed 120 --out "$base"/control
for run in crash control;do bin/solarlab audit --data "$base"/$run > "$base"/$run.json;done
source twin/env.sh; python3 -m twin.recovery "$base"/{crash,control}
cat "$base"/crash.json
