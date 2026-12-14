set -eo pipefail
root=$PWD
d=$(mktemp -d "$PWD/.local/check07.XXXXXX")
echo "check at $d"
if [ -n "$1" ];then tar -xzf "$1" -C "$d";else git archive HEAD twin studio bin/solarlab v6 |tar -x -C "$d";fi
cd "$d"
mkdir -p .local/overlay runs/v5
(cd "$root/.local/humble-debs" && sha256sum -c --quiet "$d/twin/overlay.sha256")
for f in "$root"/.local/humble-debs/*.deb;do dpkg-deb -x "$f" .local/overlay;done
npm --prefix studio ci --offline
npm --prefix studio run build
bash twin/live.sh
bash twin/messages.sh
uv=$HOME/.local/bin/uv
"$uv" venv .local/model5 --python 3.12 --offline
"$uv" pip install --offline --python .local/model5/bin/python -r twin/model.lock
export ROS_DOMAIN_ID=105
bin/solarlab twin --hours .001 --period .2 --speed 2 --seed 105 --model twin.examples:Ratio --out data/farm
bin/solarlab audit --data data/farm
bin/solarlab eval --data data/farm --model twin.examples:Ratio
bin/solarlab replay data/farm --speed 6
for spec in 'e1a/isaac-compact:Flow:000' 'e1b/gazebo:Kiss:018' 'e2/analytic:Nearest:000' 'e3/prescribed:Hotspot:000';do
 IFS=: read -r exp model seq <<< "$spec"
 p="$PWD/data/probe-$model";cp -r "$root/data/v5/bench/$exp/raw-0/100-$seq" "$p"
 bin/solarlab audit --data "$p"
 bin/solarlab eval --model twin.examples:$model --data "$p"
done
tar -xzf "$root/releases/v0.7-dev/sample.tar.gz"
bin/solarlab audit --data data/v6/camera-ms
bin/solarlab audit --data data/v7/route/100/chunk-000000000
bin/solarlab twin --hours .0005 --period 1 --speed 60 --sensor-rate 20 --config v6/dunes.json --out data/fresh
bin/solarlab audit --data data/fresh
bin/solarlab twin --hours .0005 --period 10 --speed 60 --sensor-rate 20 --render isaac --out data/rendered
bin/solarlab audit --data data/rendered
npm --prefix studio test
echo CLEAN_PASS
