#!/bin/bash
set -eu
cd "$(dirname "$(realpath "$0")")"
export PLAYWRIGHT_BROWSERS_PATH=$PWD/../.local/browsers
../.local/viewqa/bin/python smoke.py
