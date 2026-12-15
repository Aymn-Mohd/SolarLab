"""Check the complete development matrix against generator artifacts and exported observations."""
import json,sys,hashlib,numpy as np
from pathlib import Path
read=lambda f:json.loads(f.read_text())
sites=Path(sys.argv[1]);out=[]
for root in sorted(sites.iterdir()):
 raw=(root/'layout.json').read_bytes()
 assert raw==(Path('data/v88/layout')/root.name/'layout.json').read_bytes()
 h=hashlib.sha256(raw).hexdigest()
 l=json.loads(raw);s=read(root/'sensors/summary.json');weather=read(root/'weather.json')
 assert h==s['layout']==weather['layout']
 assert weather['clean']['watts']==weather['washed']['watts']>weather['dusty']['watts']
 assert len(l['power'])==24 and all(r['dc_w']>=0 and r['ac_w']>=0 for r in l['power'])
 frames=sorted((root/'sensors').glob('*.npz'));assert len(frames)==len(s['history'])==36
 crop=s['classes'].get('crop',-1);pixels=points=0
 for f in frames:
  with np.load(f,allow_pickle=False) as a:
   assert len(a['row_dc'])==len(s['rows']) and a['imu'].shape==(6,)
   assert len(a['lidar'])==len(a['lidar_semantic'])
   points+=np.count_nonzero(a['lidar_semantic']==crop)
   for key in ('nav','side','inspection'):
    mask=a[key+'_semantic']==crop
    assert a[key+'_rgb'].shape[:2]==mask.shape
    if mask.any():
     assert (a[key+'_depth'][mask]>0).all() and (a[key+'_thermal'][mask]>0).all()
     pixels+=int(mask.sum())
 assert (pixels,points)==(s['crop_pixels'],s['crop_returns'])
 if l['preset']=='agrisolar':assert pixels*points>0
 out.append(dict(layout=root.name,sha256=h,crop_pixels=pixels,crop_points=points,samples=len(frames)))
assert len(out)==14
with Path(sys.argv[2]).open('x') as file:json.dump(out,file,indent=2)
print(len(out),sum(r['samples'] for r in out))
