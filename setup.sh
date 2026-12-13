set -ex
uv python install 3.12
uv venv --python 3.12 .cpu
uv pip install --python .cpu/bin/python -r requirements.txt
uv venv --python 3.12 .train
uv pip install --python .train/bin/python numpy==2.3.5 pandas==2.2.3 pyarrow==26.0.1
uv pip install --python .train/bin/python torch --index-url https://download.pytorch.org/whl/cpu
