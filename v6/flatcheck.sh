set -e
export ROS_DOMAIN_ID=104
bin/solarlab twin --hours .1 --seed 100 --speed 12000 --period 1 --chunk 60 --config twin/day.json --out data/v6/flat-control --resume
bin/solarlab audit --data data/v6/flat-control
python3 v6/flatcheck.py
source twin/env.sh
python3 -m twin.recovery data/v6/paired-1-after/twin data/v6/flat-control
