set -e
export ROS_DOMAIN_ID=102
for r in 10 20 50 100;do
 dir=data/v6/ticks-$r
 bin/solarlab twin --hours .0005 --period 1 --sensor-rate "$r" --chunk 19 --out "$dir" --speed 60 --resume
 bin/solarlab audit --data "$dir"
 python3 v6/cost.py "$dir" --strict
done
