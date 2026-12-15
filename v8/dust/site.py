import json,hashlib
from pathlib import Path
import pvlib,numpy as np,pandas as pd
from pvlib.atmosphere import get_relative_airmass
src=Path('data/v8/stream-100-5-flat');out=Path('data/v8dust');out.mkdir(exist_ok=True)
panels=[p for p in json.loads((src/'catalogue.json').read_text()) if p['kind']=='panel']
sun=json.loads((src/'plant.json').read_text())[0]['sun']
el=sun['elevation']
table=[float(get_relative_airmass(90-e/10)) for e in range(901)]
assert np.isfinite(table).all()
site=dict(panels=panels,sun=sun,pvlib=pvlib.__version__,airmass=table,reference_am=float(get_relative_airmass(90-el)),layout_sha256=hashlib.sha256((src/'catalogue.json').read_bytes()).hexdigest(),stage_sha256=hashlib.sha256((src/'farm.usda').read_bytes()).hexdigest())
(out/'site.json').write_text(json.dumps(site))
print(len(panels),site['reference_am'],sun)
