set -eo pipefail
d=$PWD/releases/v0.7-dev
python3 v7/verify.py --final
python3 v7/lidar_report.py
python3 v7/report.py --final
PLAYWRIGHT_BROWSERS_PATH=$PWD/.local/browsers .local/viewqa/bin/python v7/view_test.py
cp data/v7/highlight.png "$d/"
for k in route qa7 clean7; do test "$(cat runs/v3/v7-$k.exit)" = 0; done
grep -q CLEAN_PASS runs/v3/v7-clean7.log
grep -hE 'URDF_BOUNDS|STAGE_READY|WINDOW_TEST_OK' runs/v7/gui.* >"$d/gui-check.txt"
grep -q 'WINDOW_TEST_OK 360' "$d/gui-check.txt"
test "$(tar -xOf "$d/source.tar.gz" ./SOURCE_COMMIT)" = "$(git rev-parse HEAD)"
tar -czf "$d/evidence.tar.gz" data/v7/{spec,integrity,az-*.json,ir/summary.json,lidar/summary.json,kimber/{parity,legacy_regression,weather-*}.json,route/*/complete.json,dense/*/*/{config,done}.json,orb/*/{score.json,camera.yaml}} runs/v3/v7-{route,qa7,clean7,grid*,slam*,spec*}.log runs/v7/gpu.csv
(cd "$d"; find . -maxdepth 1 -type f ! -name SHA256SUMS -print0 |sort -z|xargs -0 sha256sum > SHA256SUMS;sha256sum -c --quiet SHA256SUMS)
echo RELEASE_PASS
