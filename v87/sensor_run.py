"""Deterministic short-range research demo. Resume by replaying cheap state, skipping sealed sensor frames."""
from v8.poses import *
from v8.sensors import Sensors
from v8.farm import Farm, TileCache
import resource,os,subprocess,time,hashlib,argparse,fcntl
from v87.storage import save
def digest(x):return hashlib.sha256(x).hexdigest()
def write(p,obj):
 q=p.with_suffix('.part');q.write_text(json.dumps(obj,sort_keys=True,allow_nan=False));q.replace(p)
def main(a,drive=False):
 started=time.monotonic()
 if not 100<=a.seed<=109 or a.rows not in (5,40,100):raise ValueError('dev only')
 out=a.out;out.mkdir(parents=True,exist_ok=True)
 lock=open(out/'.lock','w');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 cfg=dict(seed=a.seed,rows=a.rows,columns=12,pitch=6.,terrain=a.terrain,features=dict(markers=True,combiners=True,inverters=True))
 if drive and (a.motion!='physics' or a.seed!=100 or a.rows!=5):raise ValueError('measured dynamic trace requires seed 100, five rows')
 if not drive and a.motion=='physics' and a.terrain!='flat':raise ValueError('only the flat contact clip is mapped to the flat corridor')
 farm=Farm(cfg);cache=TileCache(farm,tile_m=4.,radius_m=7.)
 model=Sensors(farm,a.seed);rig=Rig(160,120)
 seq=route(1);trace=None
 if a.motion=='physics':
  src=Path(os.environ.get('SOLAR_DRIVE_ROOT','data/v85'))/f'drive-{a.terrain}/trace.json' if drive else Path('data/v8/contact3/flat.json')
  trace=json.loads(src.read_text())
  seq=[];dist=0
  for i,r in enumerate(trace):
   x,y,z=r['xyz']
   if i:dist+=np.linalg.norm(np.subtract(r['xyz'],trace[i-1]['xyz']))
   seq.append([T0+(i+1)*100000000,x if drive else x+1,y if drive else y+3,r['rpy'][2],dist])
 spec=dict(**cfg,times=[(p[0]-T0)*1e-9 for p in seq]+[86400])
 plant=[json.loads(s) for s in subprocess.check_output(['node','v8/plant.mjs'],input=json.dumps(spec).encode()).splitlines()]
 assert plant[-1]['sr'][1]>plant[0]['sr'][1] and len(plant)==len(seq)+1
 code=hashlib.sha256(Path(__file__).read_bytes())
 if trace:code.update(src.read_bytes())
 code.update(Path('v8/rays.py').read_bytes())
 for f in sorted([*Path('v8/farm').rglob('*.py'),*[Path('v8')/x for x in ['demo.py','sensors.py','poses.py','plant.mjs']],Path('studio/engine.js'),Path('studio/kimber.js')]):code.update(f.read_bytes())
 meta=dict(profile='v0.8.3-drive-6m' if drive else 'v0.8-analytic-6m',seed=a.seed,config=cfg,motion=a.motion,stream=a.stream,code=code.hexdigest(),layout=digest(json.dumps(farm.catalogue,sort_keys=True).encode()),source=dict(rgb='analytic',depth='analytic',instance='analytic',thermal='analytic',lidar='analytic',imu='analytic',gnss='analytic',pv='Kimber dry analytic',wheel='Isaac PhysX replay' if trace else 'prescribed replay'),classes=model.classes,range_m=6,collision=('PhysX 120 Hz triangle apron' if drive else 'PhysX 120 Hz patches') if trace else 'kinematic',axes='ENU m, FLU base, optical right/down/forward, TUM xyzw',units='ns m W Wh degC',asset='procedural',commit=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip() if not Path('SOURCE_COMMIT').exists() else Path('SOURCE_COMMIT').read_text().strip())
 path=out/'run.json'
 if path.exists():
  old=json.loads(path.read_text());meta['commit']=old['commit']
  if old!=meta:raise ValueError('changed run, choose fresh output')
 else:write(path,meta)
 write(out/'ground.json',model.ht.tolist());write(out/'catalogue.json',farm.catalogue);write(out/'plant.json',plant)
 target='r001_p000';history=[];times=[];energy=0.;lastv=np.zeros(3);odom=np.array([1.,3.,0.]);start=None
 for i,(ns,x,y,yaw,s) in enumerate(seq):
  if Path('runs/usage-hold/PAUSED').exists():raise SystemExit(75)
  tic=time.monotonic();B=basepose(x,y,yaw,farm)
  if trace:
   B=T(Rot.from_euler('xyz',trace[i]['rpy']).as_matrix(),[x,y,trace[i]['xyz'][2]])@T(p=[0,0,-.24])
  m=rig.measure(B,yaw);p=plant[i]
  dt=(ns-seq[i-1][0])*1e-9 if i else 1.
  ds=s-seq[i-1][4] if i else 0;dyaw=(yaw-seq[i-1][3]) if i else 0
  vel=(B[:3,3]-prev[:3,3])/dt if i else np.zeros(3)
  acc=B[:3,:3].T@((vel-lastv)/dt+[0,0,9.81])
  gyro=Rot.from_matrix(prev[:3,:3].T@B[:3,:3]).as_rotvec()/dt if i else np.zeros(3)
  if trace:
   energy=trace[i]['battery_wh'];odom=np.add([1,3,0],trace[i]['encoder']);rad=trace[i]['rad_s']
  else:
   if i:energy+=((25+60*(ds>0))*dt+35*9.81*max(0.,vel[2]*dt)/.7)/3600
   odom[:2]+=ds*np.array([math.cos(odom[2]+dyaw/2),math.sin(odom[2]+dyaw/2)]);odom[2]+=dyaw
   rad=[(ds-y0*dyaw)/dt/.13 for y0 in (-.34,.34,-.34,.34)]
  prev=B;lastv=vel
  if a.stream:
   cache.update(x,y,float(vel[0]),float(vel[1]));assert cache.check()
   loaded=list(cache.objects.values())
  else:loaded=farm.catalogue
  ids={o['id'] for o in loaded};assert len(ids)==len(loaded)
  fn=out/f'{i:05d}.npz'
  if fn.exists():
   with np.load(fn) as saved:r=json.loads(str(saved['meta']))
   assert r['ns']==ns and r['resident']==len(ids)
  else:
   views,points,scan,labels=model.read(m,loaded,ns,p,inspection_thermal_only=True)
   rng=np.random.default_rng([a.seed,ns,77])
   obs=dict(imu=(np.r_[acc,gyro]+rng.normal(0,.002,6)).tolist(),gnss=(np.array([25.2+y/111320,55.3+x/100730,B[2,3]+.65])+rng.normal(0,[1e-6,1e-6,.1])).tolist(),odom=odom.tolist(),rad_s=rad,dc=(np.array(p['dc'])*(1+rng.normal(0,.003,a.rows))).tolist())
   arrays={name+'_'+k:v for name,images in views.items() for k,v in images.items() if name=='inspection' or k!='thermal'}
   arrays.update(lidar=points,scan=scan)
   checksum=hashlib.sha256(json.dumps([obs,labels,p],sort_keys=True).encode())
   for v in arrays.values():checksum.update(v.tobytes())
   r=dict(ns=ns,frame=i,world={k:tum(A) for k,A in m.items()},extrinsics={k:tum(np.linalg.inv(B)@m[k]) for k in rig.cams},labels=labels,obs=obs,wh=energy,meters=s,resident=len(ids),tiles=sorted(map(str,cache.resident)) if a.stream else ['full'],target_loaded=target in ids,checksum=checksum.hexdigest())
   with fn.with_suffix('.tmp').open('wb') as f:save(f,getattr(a,'fast_npz',False),meta=json.dumps(r),**arrays)
   fn.with_suffix('.tmp').replace(fn)
  times.append(time.monotonic()-tic);history.append(r)
  if i==0:start=time.monotonic()-started
  if i%30==0:print(i,r['resident'],r['target_loaded'],flush=True)
 for k in m:
  with (out/(k+'.tum')).open('w') as f:
   for r in history:print(stamp(r['ns']),*r['world'][k],file=f)
 write(out/'history.json',history)
 flags=[r['target_loaded'] for r in history]
 result=dict(n=len(seq),first_s=start,median_s=float(np.median(times)),p95_s=float(np.percentile(times,95)),late=sum(t>(.1 if trace else 1) for t in times),rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,bytes=sum(f.stat().st_size for f in out.glob('*.npz')),seconds=plant[-2]['t'],wh=energy,meter_wh=(energy+50)/.9,unloaded=False in flags,reloaded=flags[0] and not all(flags) and flags[-1],checksum=digest(''.join(r['checksum'] for r in history).encode()))
 print(result);write(out/'complete.json',result)
def cli(drive):
 p=argparse.ArgumentParser();p.add_argument('--fast-npz',action='store_true');p.add_argument('--out',type=Path,required=True);p.add_argument('--seed',type=int,default=100);p.add_argument('--rows',type=int,default=5);p.add_argument('--stream',action='store_true');p.add_argument('--terrain',choices=['flat','rolling'],default='flat');p.add_argument('--motion',choices=['replay','physics'],default='replay')
 main(p.parse_args(),drive)
