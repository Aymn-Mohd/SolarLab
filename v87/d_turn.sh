set -eu
export PYTHONPATH=$PWD
d=$PWD/data/v87/c/$1;mkdir "$d"
for v in v8 v85;do
 test ! -e runs/usage-hold/PAUSED
 export SOLAR_TURN_CHECK=$d/$v
 SOLAR_TURN_CHECK=$d/$v bash v85/gpu.sh "$1-$v" "$v/turn.py" 100 service --compact-masks
 old=data/v8/turn1
 if [[ $v == v85 ]];then old=data/v85/turn-100-service;fi
 .local/v8/bin/python -m v87.turn_check "$d/$v" "$old"
done
