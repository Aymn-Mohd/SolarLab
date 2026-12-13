set -e
sha256sum -c runs/v1/power.freeze
.cpu/bin/python tools/power.py validation
.train/bin/python tools/train.py validation
