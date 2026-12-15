set -eu
cd "$(dirname "$(realpath "$0")")/.."
test ! -e runs/usage-hold/PAUSED || exit 75
mkdir -p runs/v88 runs/v86
export PYTHONPATH=$PWD
export SOLAR_GPU_CSV="$PWD/runs/v88/$1.csv"
shift
exec bash v8/kit.sh v88/drive.py "$@"
