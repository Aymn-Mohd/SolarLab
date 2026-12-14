set -eo pipefail
ulimit -c 0
for d in data/v86/turn-{100,101}-{plain,textured};do
 test ! -e runs/usage-hold/PAUSED
 .local/v8/bin/python -m v85.orb "$d" --forward-rgbd
done
