set -e
source twin/env.sh
export ROS_DOMAIN_ID=94 TEST_RECORD=$PWD/$1
bin/solarlab twin --hours .001 --speed 2 --period .2 --chunk 8 --seed 100 --out "$TEST_RECORD" --resume
bin/solarlab audit --data "$TEST_RECORD"
launch_test twin/launch/test_replay.py
