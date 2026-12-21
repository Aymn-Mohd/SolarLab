#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
export MM_ROOT=${MM_ROOT:-$HOME/solarfusion-mm}
export LAB_DATA=${LAB_DATA:-$PWD/../solarlab-thesis/data/v1}
export PYTHONPATH="$PWD:$MM_ROOT:$PWD/../SolarLab/.cpu/lib/python3.12/site-packages"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
exec "$MM_ROOT/.venv/bin/python" "$@"
