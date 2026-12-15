set -e
export PYTHONPATH=$PWD
npm --prefix studio test
npm --prefix studio run build
bash twin/live.sh
bash v6/studio.sh
export PLAYWRIGHT_BROWSERS_PATH=$PWD/.local/browsers
.local/viewqa/bin/python v6/terrain_test.py
.local/viewqa/bin/python v6/webcheck.py
source twin/env.sh
python3 -m unittest -v twin.test_opt
