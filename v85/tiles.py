"""Build independent USD payloads, ordered by owner tile, and a checked acquisition schedule."""
from pathlib import Path
import time,sys,json,math,hashlib
import numpy as np
from pxr import Usd,UsdGeom as U,UsdLux as L,Sdf,Gf
from v8.farm import Farm,TileCache
from v8.poses import T,Rot,flip
def pack(src,d,crate=False):
 suffix='.usdc' if crate else '.usda'
 d.mkdir(exist_ok=True,parents=True)
 farm=Farm(json.loads((src/'run.json').read_text())['config'])
 cache=TileCache(farm,tile_m=4,radius_m=8.8,shadow_offset=(.5,-2.4))
 assert json.loads((src/'catalogue.json').read_text())==json.loads(json.dumps(farm.catalogue))
 def layer(path):
  if path.exists():raise FileExistsError(path)
  st=Usd.Stage.CreateNew(str(path.absolute()))
  U.SetStageMetersPerUnit(st,1);U.SetStageUpAxis(st,U.Tokens.z)
  return st
 root=layer(d/'site.usda')
 root.SetDefaultPrim(U.Xform.Define(root,'/World').GetPrim())
 # Continuous local ground apron. Distant table rows are independent payloads.
 x,y=np.meshgrid(np.arange(-13,29.25,.25),np.arange(-9,29.25,.25))
 z=np.broadcast_to(farm.height(x,y),x.shape);h,w=x.shape
 ground=U.Mesh.Define(root,'/World/Ground')
 ground.CreatePointsAttr(np.stack([x,y,z],-1).reshape(-1,3).astype('f').tolist())
 a=np.arange(w*h).reshape(h,w)[:-1,:-1].ravel()
 ground.CreateFaceVertexIndicesAttr(np.stack([a,a+1,a+1+w,a+w],axis=1).ravel().astype('i').tolist())
 ground.CreateFaceVertexCountsAttr([4]*len(a));ground.CreateSubdivisionSchemeAttr('none');ground.CreateDisplayColorAttr([(.59,.39,.19)])
 light=L.DistantLight.Define(root,'/World/Sun');light.CreateIntensityAttr(2200);light.AddRotateXYZOp().Set((38.7558,0,12.895))
 L.DomeLight.Define(root,'/World/Sky').CreateIntensityAttr(240)
 cam=U.Camera.Define(root,'/World/Cam')
 cam.CreateFocalLengthAttr(10);cam.CreateHorizontalApertureAttr(20);cam.CreateVerticalApertureAttr(15)
 cam.CreateClippingRangeAttr((.04,4));cam.AddTransformOp().Set(Gf.Matrix4d(1))
 def block(stage,name,pos,size,rot,color):
  obj=U.Cube.Define(stage,name);obj.CreateSizeAttr(1)
  obj.AddTranslateOp().Set(tuple(pos));obj.AddRotateXYZOp().Set(tuple(rot));obj.AddScaleOp().Set(tuple(size));obj.CreateDisplayColorAttr([color])
 entries={p['id']:p for p in farm.catalogue}
 tiles={};parts=[]
 for i,(key,ids) in enumerate(sorted(cache.tiles.items())):
  name='tile_%04d'%i;tiles[key]=name
  st=layer(d/(name+suffix))
  st.SetDefaultPrim(U.Xform.Define(st,'/Tile').GetPrim())
  for k in ids:
   p=entries[k]
   block(st,'/Tile/'+k,p['center'],p['size'],[p['tilt_deg'],0,p['yaw_deg']],(.03,.09,.17) if p['kind']=='panel' else (.45,.46,.49))
   parts.append(k)
   for foot in p.get('supports',[]):
    label=k+'_'+foot['edge'];parts.append(label)
    block(st,'/Tile/'+label,[*foot['xy'],foot['ground_z']+foot['length']/2],[.07,.07,foot['length']],[0,0,0],(.3,.3,.3))
  st.GetRootLayer().Save()
  prim=U.Xform.Define(root,'/World/'+name).GetPrim()
  prim.GetPayloads().AddPayload('./'+name+suffix)
 root.GetRootLayer().Save()
 assert len(parts)==len(set(parts))
 history=json.loads((src/'history.json').read_text());plant=json.loads((src/'plant.json').read_text())
 selected=[];prev=None;seen=set()
 for i,r in enumerate(history):
  x,y=r['world']['base'][:2]
  dt=(r['ns']-history[i-1]['ns'])/1e9 if i else 1
  vel=(np.array([x,y])-history[i-1]['world']['base'][:2])/dt if i else (0,0)
  cache.update(x,y,*vel);assert cache.check()
  keys=sorted(tiles[k] for k in cache.resident if k in tiles)
  assert set(cache.objects)=={p for k in cache.resident for p in cache.tiles.get(k,[])}
  if i%5==0 or keys!=prev or i==len(history)-1:
   selected.append(dict(frame=i,ns=r['ns'],pose=r['world']['inspection'],tiles=keys,active=len(cache.objects),charge_wh=r['wh'],pv=plant[i]['dc'],sr=plant[i]['sr'],crc=r['checksum'],target='r001_p000' in cache.objects))
   prev=keys
 doc=dict(geometry=farm.digest,source=str(src),ids=['background','Ground']+sorted(parts),tiles=list(tiles.values()),frames=selected,terrain=farm.terrain.mode if hasattr(farm.terrain,'mode') else '',rows=farm.rows if hasattr(farm,'rows') else len(plant[0]['sr']),next_day=plant[-1],units='m ns W Wh',profile='axial 4m 320x240, 4m tiles, 8.8m radius, +shadow halo')
 (d/'plan.json').write_text(json.dumps(doc))
 print(d,len(tiles),len(parts),len(selected),max(r['active'] for r in selected),flush=True)
 validate(d)
def validate(d):
 p=json.loads((d/'plan.json').read_text())
 st=Usd.Stage.Open(str(d/'site.usda'),load=Usd.Stage.LoadNone)
 assert not st.GetLoadSet()
 for f in p['frames']:
  required={Sdf.Path('/World/'+k) for k in f['tiles']}
  current=set(st.GetLoadSet())
  if required!=current:st.LoadAndUnload(list(required-current),list(current-required))
  assert set(st.GetLoadSet())==required
  paths=[q.GetName() for k in required for q in st.GetPrimAtPath(k).GetChildren()]
  assert len(paths)==len(set(paths)) and ('r001_p000' in paths)==f['target']
 assert p['next_day']['sr'][1]>.99
 print('USD_PASS',d,flush=True)
if __name__=='__main__':
 for n in [x for x in sys.argv[1:] if x!='--usdc']:
  if Path('runs/usage-hold/PAUSED').exists():raise SystemExit(75)
  dest=Path("data/v85/tiles")/Path(n).name
  if (dest/"plan.json").exists():validate(dest)
  else:pack(Path(n),dest,'--usdc' in sys.argv)
