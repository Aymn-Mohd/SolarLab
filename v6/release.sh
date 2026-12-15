set -e
python3 v6/report.py
python3 v6/view.py
bash v6/pack.sh
bash v6/installcheck.sh "$PWD/releases/v0.6-dev/source.tar.gz"
