set -e
node v6/paired.mjs
PYTHONPATH=. .cpu/bin/python v6/isaac.py > data/v6/paired/list
