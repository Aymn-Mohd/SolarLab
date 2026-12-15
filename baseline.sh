set -e
source .cpu/bin/activate
cd .baseline
python -m pytest -q
bash check.sh
