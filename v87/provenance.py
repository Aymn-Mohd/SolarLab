"""Package-level wrapper keeps the original component hashes and version intact."""
import json,sys
from pathlib import Path
src=Path('data/v8energy/PROVENANCE.json')
component=json.loads(src.read_text())
out=dict(version='0.8.5-dev',report_revision='0.8.7-dev',scope='v0.8.5 measurements, revised documentation',energy_component=component)
with (Path(sys.argv[1])/'PROVENANCE.json').open('x') as f:json.dump(out,f,indent=1)
