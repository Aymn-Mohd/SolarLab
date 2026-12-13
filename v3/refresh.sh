set -eu
export PATH="$HOME/.local/bin:$PATH"
.cpu/bin/python -m pytest -q test_sim.py v3/test_release.py v3/test_hardware.py
sha256sum --quiet -c v3/freeze.sha256
sha256sum --quiet -c v3/grid_protocol.sha256
new=$(mktemp -d "$PWD/.local/wheel.XXXXXX")
uv build --wheel --out-dir "$new"
mv "$new"/solarlab_energy*.whl runs/v3/bundle/wheels/
bash v3/clean.sh
