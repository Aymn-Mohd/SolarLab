set -eu
parent=$1;shift
mkdir "$parent"
sha256sum v88/{layout,power}.py v88/configs/*.json >"$parent/inputs.sha256"
for preset in "$@";do
 test ! -e runs/usage-hold/PAUSED
 .cpu/bin/python -m v88.layout --preset "$preset" --seed 100 --stage mature --out "$parent/$preset" || echo "fixture failed $preset"
done
sha256sum -c "$parent/inputs.sha256"
