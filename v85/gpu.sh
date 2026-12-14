#!/bin/bash
set -eo pipefail
cd "$(dirname "$(realpath "$0")")/.."
test ! -e runs/usage-hold/PAUSED || exit 75
mkdir -p runs/v85 .local
export PYTHONPATH=$PWD
name=$1;shift
export SOLAR_GPU_CSV="$PWD/runs/v85/$name.csv"
exec bash v8/kit.sh "$@"
