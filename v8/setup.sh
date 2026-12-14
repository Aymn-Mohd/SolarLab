#!/bin/bash
set -e
test ! -e runs/usage-hold/PAUSED
uv=${UV_BIN:-$HOME/.local/bin/uv}
"$uv" venv --python /usr/bin/python3 --system-site-packages .local/v8
"$uv" pip install --python .local/v8/bin/python usd-core==25.5.1 --only-binary :all:
.local/v8/bin/python -c 'from pxr import Usd;import numpy,cv2,scipy;print(Usd.GetVersion(),numpy.__version__,cv2.__version__,scipy.__version__)'
