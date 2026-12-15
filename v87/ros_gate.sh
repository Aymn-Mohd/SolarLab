set -e
export ROS_DOMAIN_ID=112
root=$(mktemp -d "$PWD/data/v87/c/ros.XXXXXX")
echo "$root"
for profile in stock compact loose;do
 test ! -e runs/usage-hold/PAUSED
 opts=()
 if [[ $profile != stock ]];then opts+=(--compact-recording --headless --large-mcap --no-cdr-hashes --fast-discovery);fi
 if [[ $profile == loose ]];then opts+=(--export-loose);fi
 dest=$root/$profile
 /usr/bin/time -f '%e s' bin/solarlab twin --seed 100 --hours 0.0005 --period 1 --speed 60 --sensor-rate 20 --chunk 15 --out "$dest" "${opts[@]}"
 bin/solarlab audit --data "$dest"
 bin/solarlab replay "$dest" --speed 100 --fast-discovery
 du -sb "$dest"
done
source twin/env.sh
python3 v87/parity.py "$root"
