set -e
export ROS_DOMAIN_ID=97
for seed in 100 101;do
 path=data/v7/route/$seed
 test -f data/v7/dense/native/$seed-00/done.json || continue
 bin/solarlab twin --hours 0.07645833333333334 --period 10 --sensor-rate 20 --seed "$seed" --render isaac --rtx-route native --speed 60 --chunk 200 --out "$path" --resume
 bin/solarlab audit --data "$path"
done
