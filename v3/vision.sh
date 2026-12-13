set -e
.train/bin/python v3/image.py fit
.train/bin/python v3/fusion.py cal
