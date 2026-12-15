set -e
source twin/gz_env.sh
export HOME=$ROOT/.local/gzh
mkdir -p "$HOME"
python3 -m twin.gazebo
