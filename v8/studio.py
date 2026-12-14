from .scene import ground
"""Offline v8 companion with real analytic frame samples and the same catalogue."""
from pathlib import Path
import cv2,json,base64,subprocess,numpy as np
root=Path('data/v8')
out=Path('releases/v0.8-dev');out.mkdir(exist_ok=True,parents=True)
def get(p):return json.loads(p.read_text())
def picture(im):
 return 'data:image/jpeg;base64,'+base64.b64encode(cv2.imencode('.jpg',im[:,:,::-1],[cv2.IMWRITE_JPEG_QUALITY,88])[1]).decode()
scenes=[]
for name in ['stream-100-5-flat','stream-100-5-rolling','physical']:
 d=root/name
 if not (d/'complete.json').exists():continue
 rows=[];plant=get(d/'plant.json')
 for i,r in enumerate(get(d/'history.json')):
  with np.load(d/f'{i:05d}.npz') as f:
   rows.append(dict(t=plant[i]['t'],xyz=r['world']['base'],wh=r['wh'],objects=r['resident'],tiles=r['tiles'],loaded=r['target_loaded'],ac=sum(plant[i]['watts']),sr=plant[i]['sr'][1],nav=picture(f['nav_rgb']),inspection=picture(f['inspection_rgb']),side=picture(f['side_rgb'])))
 scenes.append(dict(name=name,frames=rows,catalogue=get(d/'catalogue.json'),next=plant[-1],metrics=get(d/'complete.json'),ground=ground(d)[2].tolist()))
payload=dict(scenes=scenes,pv=get(root/'pv/study.json')['cases'],physics=get(root/'contact3/summary.json'))
js=subprocess.check_output(['node','-e',"""process.stdout.write(require('esbuild').buildSync({entryPoints:['../v8/view.js'],bundle:true,minify:true,write:false,nodePaths:[process.cwd()+'/node_modules']}).outputFiles[0].text)"""],cwd='studio',text=True)
credits=(Path('studio/node_modules/three/LICENSE')).read_text()
page=Path('v8/view.html').read_text().replace('<!--script-->','<script>window.pilot='+json.dumps(payload)+';</script><script>'+js.replace('</script','<\\/script')+'</script><!--'+credits+'-->')
(out/'SolarLab-Results.html').write_text(page)
