"""Pre-integration fixture from a preserved Dubai dev layout. No preset scores."""
from pathlib import Path
import json
src=Path('data/v8/stream-100-5-flat')
d=Path('data/v88/smoke');d.mkdir(exist_ok=False)
cfg=json.loads((src/'run.json').read_text())['config']
layout=dict(preset='dubai',stage='mature',terrain='flat',seed=100,farm_config=cfg,catalogue=json.loads((src/'catalogue.json').read_text()),route=[[-2,3,0],[15.828,3,0]],bounds=[-4,-3,18,27])
(d/'layout.json').write_text(json.dumps(layout))
