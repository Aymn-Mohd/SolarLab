set -e
exec 9>.local/gpu.lock
flock 9
df -h .
test $(find data/v6/vpr -name render.json|wc -l) = 20
test $(wc -l < data/v6/paired/list) = 10
nvidia-smi --query-gpu=timestamp,memory.used,utilization.gpu --format=csv,noheader,nounits -lms 250 >data/v6/gpu.csv &
pid=$!
trap 'kill "$pid" 2>/dev/null || true' EXIT
mapfile -t todo <data/v6/paired/list
if ! test -f data/v6/paired/live/render.json;then
 /usr/bin/time -v -o data/v6/paired.time "$HOME/isaac-sim/isaac-sim-standalone-5.1.0-linux-x86_64/python.sh" -u "$PWD/v6/render.py" "${todo[0]}" e1a "${todo[@]:1}"
fi
for m in thumb mix boq netvlad;do
 date
 /usr/bin/time -v -o data/v6/$m.time .local/v6/cuda/bin/python -u v6/vpr.py "$m" cuda
done
.local/v6/cuda/bin/python v6/cuda.py
