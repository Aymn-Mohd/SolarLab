#!/bin/bash
set -eu
cd "$(dirname "$(realpath "$0")")/.."
hostname; whoami; pwd; TZ=Asia/Dubai date; df -h .
command -v uv || test -x "$HOME/.local/bin/uv" || echo "Use Python 3.12 venv with pip and the wheel directory."
test -r configs/farm.yaml; test -r v3/ensemble.npz; test -r v3/bands.json
if test -e manifest.sha256; then sha256sum --quiet -c manifest.sha256;fi
if test "${1:-}" = gpu; then
  test -x "${ISAAC_PYTHON:-$HOME/isaac-sim/isaac-sim-standalone-5.1.0-linux-x86_64/python.sh}"
  if nvidia-smi -L; then :; else bash gpucheck.sh; fi
  mkdir -p .local
  flock -n .local/gpu.lock true || { echo 'SolarLab GPU busy'; exit 2; }
fi
if test "${1:-}" = ros; then test -f /opt/ros/humble/setup.bash;fi
