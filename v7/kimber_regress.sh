# v0.6 regression suite re-run against the v0.7 Kimber default, CPU only, isolated outputs.
set -e
export CUDA_VISIBLE_DEVICES= ROS_DOMAIN_ID=${ROS_DOMAIN_ID:-73}
q=data/v7/kimber/qa
test ! -e $q || { echo "$q exists; move it first"; exit 1; }
mkdir -p $q
(cd studio && node --test test.js) > $q/studio_test.txt 2>&1
bin/solarlab twin --hours .0005 --sensor-rate 20 --period 1 --model twin.examples:Constant --speed 60 --out $q/rate
bin/solarlab audit --data $q/rate > $q/rate_audit.json
bin/solarlab eval --data $q/rate --model twin.examples:Constant > $q/rate_eval.txt
bash twin/ros_test.sh $q/ros
bash twin/crash.sh $q/recovery
bash twin/check_models.sh $q/faults
source twin/env.sh
python3 -m unittest -v twin.test_opt
