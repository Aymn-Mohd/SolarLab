set -eu
export LD_LIBRARY_PATH="$PWD/.local/match"
export VK_ICD_FILENAMES=/usr/share/vulkan/icd.d/nvidia_icd.json
mkdir -p .local
echo "waiting for exclusive RTX access"
exec flock -w 240 "$PWD/.local/gpu.lock" timeout -k 1 "${SL_TIMEOUT:-1800}" "$HOME/isaac-sim/isaac-sim-standalone-5.1.0-linux-x86_64/python.sh" -u "$PWD/v3/isaac.py" "$@"
