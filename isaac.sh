set -eu
export VK_ICD_FILENAMES=/usr/share/vulkan/icd.d/nvidia_icd.json
mkdir -p .local
nvidia-smi
exec flock -n "$PWD/.local/gpu.lock" timeout 1800 "$HOME/isaac-sim/isaac-sim-standalone-5.1.0-linux-x86_64/python.sh" -u "$PWD/tools/render.py" "$@"
