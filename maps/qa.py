"""Compatibility entry for Maps RC1 checks."""
import runpy
from pathlib import Path
runpy.run_path(str(Path(__file__).with_name('check_web.py')),run_name='__main__')
