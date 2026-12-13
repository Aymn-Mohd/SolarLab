#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
python -m pytest -q
python evaluate.py
python app.py --export
