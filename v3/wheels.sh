set -eu
export PATH="$HOME/.local/bin:$PATH"
unset PYTHONPATH
w=$PWD/runs/v3/bundle/wheels
mkdir -p "$w"
uv build --wheel --out-dir "$w"
if ! test -d .local/piptool; then uv venv --seed --python 3.12 .local/piptool;fi
.local/piptool/bin/python -m pip download --disable-pip-version-check --only-binary=:all: -d "$w" -r experiments/v1/cpu.txt
