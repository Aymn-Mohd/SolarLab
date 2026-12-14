set -e
df -h .
export ROS_DOMAIN_ID=91
/usr/bin/time -v -o runs/v3/hour.time bin/solarlab twin --seed 100 --hours 1 --speed 60 --sensor-rate 20 --period 10 --chunk 600 --out data/v6/hour --resume
bin/solarlab audit --data data/v6/hour
