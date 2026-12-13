set -eu
sha256sum -c v3/freeze.sha256
.cpu/bin/python -m solar.study confirm
.cpu/bin/python -m solar.est heldout
.train/bin/python v3/fusion.py evaluate
sha256sum --quiet -c v3/freeze.sha256
