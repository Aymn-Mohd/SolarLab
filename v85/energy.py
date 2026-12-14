"""Couple the measured simulated deposit map to the optional CEC model, preserving area."""
from pathlib import Path
import json,subprocess,sys
import numpy as np
from v8.energy import electrical as el,study as st
from v8.farm import Farm,TileCache
D=Path('data/v85')
def remap(a,n):
 x=np.arange(a)/a;y=np.arange(n)[:,None]/n
 return np.maximum(0,np.minimum(x+1/a,y+1/n)-np.maximum(x,y))*n
def check_sam(mod,sm):
 p=mod.params
 items=[dict(I=irr,T=tc,alpha_isc=p['alpha_sc'],a_ref=p['a_ref'],Il_ref=p['I_L_ref'],Io_ref=p['I_o_ref'],Rsh_ref=p['R_sh_ref'],Rs_ref=p['R_s'],Adj_ref=p['Adjust']) for irr in (400,800,1000) for tc in (25,50)]
 code="""import json,sys,PySAM.Singlediode as S,PySAM.Singlediodeparams as P
for item in json.load(sys.stdin):
 a=P.new();a.SingleDiodeModel.assign(item);a.execute()
 b=S.new();b.SingleDiodeModel.assign(a.Outputs.export());b.execute()
 print(b.Outputs.V*b.Outputs.I)
"""
 sam=subprocess.check_output(['.local/sam85/bin/python','-c',code],input=json.dumps(items).encode())
 report=[]
 for p,w in zip(items,map(float,sam.splitlines())):
  dc=el.mpp(sm.I,sm.module(np.full(mod.shape,p['I']),p['T'])[0])['p']
  report.append([p['I'],p['T'],dc,w,abs(dc/w-1)])
 print('PySAM',report,flush=True)
 assert len(report)==6 and max(r[-1] for r in report)<.01
 return report
def run(seed,plant):
 src=Path(f'data/v8/stream-{seed}-5-flat')
 farm=Farm(json.loads((src/'run.json').read_text())['config'])
 assert json.loads(json.dumps(farm.catalogue))==json.loads((src/'catalogue.json').read_text())
 panels=[o for o in farm.catalogue if o.get('row')==1 and o['kind']=='panel']
 assert len(panels)==12
 r,c=plant.module.shape
 pts=np.stack([st.cell_points(o,r,c) for o in panels])
 cache=TileCache(farm,tile_m=4,radius_m=7)
 data=json.loads(Path('data/v8dust/synced/settled.json').read_text());maps=[]
 for p in panels:
  b=data['bins'].get(p['id']);a=np.ones((32,16))
  if b:a=np.exp(-np.array(b['area']).reshape(32,16)*512/np.prod(p['size'][:2]))[::-1]
  q=remap(32,r)@a@remap(16,c).T
  assert abs(q.mean()-data['metrics']['panels'][p['id']]['tr'])<1e-10
  maps.append(q.clip(0,1))
 tau=np.stack(maps)
 report=[]
 # Electrical geometry always uses the full catalogue. No dependence on draw distance.
 skip={p['id'] for p in panels}
 casters=[o for o in farm.catalogue if o['id'] not in skip]
 for p in farm.catalogue:
  for foot in p.get('supports',[]):
   h=foot['length']
   casters.append(dict(center=[*foot['xy'],foot['ground_z']+h/2],size=[.07,.07,h]))
 for elev in [7,51.2442]:
  sun=st.sun_vector(180,elev)
  hour=st.Hour(None,250 if elev<10 else 750,120,29,2,180,elev,abs(65-elev))
  obs=[]
  for x in [1,17,1]:
   cache.update(x,3)
   tb=1.-st.beam_blocked(pts,casters,sun)
   clean=plant.evaluate(hour,tb,np.ones_like(tau))
   dirty=plant.evaluate(hour,tb,tau)
   washed=plant.evaluate(hour,tb,np.ones_like(tau))
   assert washed['dc']==clean['dc']
   obs.append([x,'r001_p000' in cache.objects,clean['dc'],dirty['dc'],washed['dc'],int((tb==0).sum())])
  assert [i[1] for i in obs]==[True,False,True] and obs[0][2:]==obs[1][2:]==obs[2][2:]
  report.append(dict(elevation=elev,states=obs))
 return dict(seed=seed,layout=farm.digest,deposit_seed=100,area_mean=tau.mean(),cases=report)
if __name__=='__main__':
 plant=st.Plant(el.cec_module())
 results=dict(sam=check_sam(plant.module,plant.sm),coupled=[run(i,plant) for i in [100,101]])
 print(results['coupled'][0])
 (D/'energy.json').write_text(json.dumps(results,indent=2))
