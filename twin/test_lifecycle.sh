set -e
source twin/env.sh
export ROS_DOMAIN_ID=102
root=$1
bin/solarlab twin --hours .002 --period .2 --chunk 3 --speed 1 --out "$root" &
p=$!
for i in {1..100}; do if test -e "$root/progress.json";then break;fi;sleep .1;done
ros2 lifecycle set /solarlab_twin deactivate
sleep .5
before=$(cat "$root/progress.json")
sleep 1
test "$before" = "$(cat "$root/progress.json")"
ros2 lifecycle set /solarlab_twin activate
ros2 service call /solarlab_twin/reset std_srvs/srv/Trigger '{}'
wait "$p"
cat "$root/reset.json"
bin/solarlab audit --data "$root"-reset-*
