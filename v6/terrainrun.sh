set -e
export ROS_DOMAIN_ID=99
PYTHONPATH=. python3 v6/verify.py
for i in 1 2;do
 p=data/v6/terrain-$i
 bin/solarlab twin --hours .0005 --speed $((i*10)) --sensor-rate 20 --period 1 --config v6/dunes.json --chunk 20 --out "$p"
 bin/solarlab audit --data "$p"
done
cmp data/v6/terrain-{1,2}/terrain.obj
source twin/env.sh
python3 -m twin.recovery data/v6/terrain-{1,2}
