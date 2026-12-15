set -e
export ROS_DOMAIN_ID=89
d=$1
for name in Ratio Slow Crash;do
 bin/solarlab twin --hours .001 --speed 60 --period 1 --model twin.examples:$name --timeout .2 --out "$d/$name"
 bin/solarlab audit --data "$d/$name"
 bin/solarlab eval --data "$d/$name" --model twin.examples:$name --timeout .2
 head -1 "$d/$name"/chunk-*/predictions.jsonl
done
