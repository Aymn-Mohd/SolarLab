set -eo pipefail
test ! -e runs/usage-hold/PAUSED
git diff --exit-code 223850d -- v7 v6 twin/metrics.py
test ! -e data/v7/pilot/compact/101-09
bash v7/capture.sh compact 101 9 60
test ! -e runs/usage-hold/PAUSED
d=$PWD/data/v7/pilot/compact/101-09
test -f "$d/done.json";up=$PWD/.local/v6/orb
sed 's/Camera.fps: 1$/Camera.fps: 20/' data/v6/orb/compact.yaml >"$d/camera.yaml"
cd "$d";ulimit -c 0
LD_LIBRARY_PATH="$up/../prefix/lib:${LD_LIBRARY_PATH:-}" timeout 120 "$up/track" "$up/Vocabulary/ORBvoc.txt" camera.yaml rgbd "$d" pred.txt
test "$(wc -l <pred.txt)" = 60
echo V7_PILOT_OK
