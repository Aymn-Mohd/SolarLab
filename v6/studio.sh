set -e
export PLAYWRIGHT_BROWSERS_PATH=$PWD/.local/browsers
cd studio
../.local/viewqa/bin/python -u ../v6/studio_test.py
