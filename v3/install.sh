#!/bin/bash
set -eu
cd "$(dirname "$(realpath "$0")")/.."
export PATH="$HOME/.local/bin:$PATH"
unset PYTHONPATH
envdir="${1:-$PWD/.solarlab}"
if test -x "$envdir/bin/python";then echo "Use an empty environment target";exit 1;fi
uv venv --python 3.12 "$envdir"
if test -d wheels;then
 uv pip install --python "$envdir/bin/python" --no-index --find-links wheels -r experiments/v1/cpu.txt solarlab-energy==0.3.0
else
 uv pip install --python "$envdir/bin/python" -r experiments/v1/cpu.txt .
fi
uv pip check --python "$envdir/bin/python"
