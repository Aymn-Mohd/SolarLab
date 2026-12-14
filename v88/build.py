"""Collect generated layouts and downsampled visual assets for the offline Studio."""
import cv2,numpy as np,base64,sys,json,hashlib
from pathlib import Path
from .site import Site
out=Path(sys.argv[1]);out.mkdir(exist_ok=False,parents=True)
data=dict(ref=json.load(open('data/v8dust/site.json')),parks={},textures={})
data['ref'].pop('panels')
for arg in sys.argv[2:]:
 s=Site(arg);l=s.layout;key=f"{s.preset}-{s.seed}";l['hash']=s.hash
 l['sky']=json.loads((s.root/'sky.json').read_text())
 l['poses']=[s.pose(float(d)).tolist() for d in np.linspace(0,s.length,101)]
 l['length']=s.length
 data['parks'][key+'-'+l['stage']]=l
 if key in data['textures']:continue
 a=s.root/'atlas';b=json.loads((a/'bounds.json').read_text())
 x,y=np.meshgrid(np.linspace(b[0],b[2],129),np.linspace(b[1],b[3],129))
 item=data['textures'][key]=dict(bounds=b,z=s.height(x,y).round(4).reshape(-1).tolist())
 for name in ['color','normal','rough']:
  mat=cv2.imread(str(a/(name+'.jpg')));assert mat is not None
  im=cv2.resize(mat,(1280,1280),interpolation=cv2.INTER_AREA)
  item[name]='data:image/jpeg;base64,'+base64.b64encode(cv2.imencode('.jpg',im,[cv2.IMWRITE_JPEG_QUALITY,86])[1]).decode()
(out/'inputs.json').write_text(json.dumps(data,separators=(',',':'),allow_nan=False))
