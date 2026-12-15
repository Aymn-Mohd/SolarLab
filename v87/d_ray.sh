set -eu
export OPENBLAS_NUM_THREADS=1 PYTHONPATH=$PWD
for DEV_SEED in 100 101;do
 export DEV_SEED
 test ! -e runs/usage-hold/PAUSED
 .local/v8/bin/python v87/sensor_gate.py
done
test ! -e runs/usage-hold/PAUSED
.cpu/bin/python -m pytest -q v8/energy/tests v8/farm v88/test_layout.py -p no:cacheprovider
