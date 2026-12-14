set -e
mkdir -p data/v6/qa
bin/solarlab twin --hours .0005 --sensor-rate 20 --period 1 --model twin.examples:Constant --speed 60 --out data/v6/qa/rate
bin/solarlab audit --data data/v6/qa/rate
bin/solarlab eval --data data/v6/qa/rate --model twin.examples:Constant
bash twin/ros_test.sh data/v6/qa/ros
bash twin/crash.sh data/v6/qa/recovery
bash twin/check_models.sh data/v6/qa/faults
source twin/env.sh
python3 -m unittest -v twin.test_opt
