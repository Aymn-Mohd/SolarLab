#!/bin/bash
# Resume this experiment without a Mac connection. Use the same lock as SolarLab.
set -eu
cd "$(dirname "$0")/.."
mkdir -p runs/fresh data/fresh
if [[ ! -e .local ]]; then ln -s ../SolarLab/.local .local; fi
root=$PWD
~/.local/bin/tmux new-session -d -s postwash "cd '$root'; bash thesis/pipeline.sh >> '$root/runs/fresh/postwash.log' 2>&1; echo \$? > '$root/runs/fresh/postwash.exit'"
