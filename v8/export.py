"""Export sealed analytic frames to Humble using the same arrays as the offline observations."""
import argparse,json,sys,time,math,os
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from twin.run import dirs,FrameWriter,save_frame,write,manifest
from twin.bridge import Writer,make,tf,Image
from twin.models import observation
from twin.battery import capacity_wh
def transfer(src,out,*,compact_recording=False,export_loose=None,large_mcap=False,no_cdr_hashes=False):
 out.mkdir(parents=True,exist_ok=False);dirs(out)
 info=json.loads((src/'run.json').read_text());plant=json.loads((src/'plant.json').read_text())
 capacity=capacity_wh(info['config']);info['battery_wh']=capacity
 n=json.loads((src/'complete.json').read_text())['n']
 loose=not compact_recording if export_loose is None else export_loose
 if compact_recording or large_mcap or no_cdr_hashes or not loose:
  info['recording']=dict(static_once=compact_recording,loose=loose,large=large_mcap,hashes=not no_cdr_hashes)
 writer=Writer(out/'bag',large_mcap,not no_cdr_hashes);last=0
 angles=np.zeros(4)
 with FrameWriter(out) as fw:
  for i in range(n):
   if Path('runs/usage-hold/PAUSED').exists():raise SystemExit(75)
   with np.load(src/f'{i:05d}.npz') as data:
    r=json.loads(str(data['meta']));ns=r['ns'];assert ns>last
    dt=(ns-last)*1e-9 if last else 0;last=ns
    p=plant[i];assert abs((ns-1802678400000000000)/1e9-p['t'])<1e-6
    gt=r['world']['base'];roll,pitch,yaw=Rotation.from_quat(gt[3:]).as_euler('xyz')
    x,y,z=gt[:3];corr=int(y//6) if 0<=x<=13.828 and min(abs(y-3),abs(y-9))<.6 else -1
    rover=dict(x=x,y=y,z=z,yaw=float(yaw),pitch=float(-pitch),roll=float(roll),remaining=capacity-r['wh'],wh=r['wh'],traveled=r['meters'],corridor=corr)
    s=dict(rover=rover,sun=p['sun'],rows=[dict(sr=v) for v in p['sr']],cloud=0.,wh=sum(p['wh']),ac=sum(p['watts']))
    obs=r['obs'];obs['channels']=[[f'string{j:03}',456.,w/456.,w,p['poa'],p['temp']] for j,w in enumerate(obs.pop('dc'))]
    label=dict(row=corr+1 if corr>=0 else -1,corridor=corr,along=x)
    imgs={k:data['inspection_'+k] for k in ('rgb','depth','instance','semantic','thermal')}
    points=data['lidar'];msgs=make(ns,s,imgs,points,data['scan'],obs,label)
    msgs['scan'].range_max=6.
    angles+=np.array(obs['rad_s'])*dt;msgs['joint_states'].position=angles.tolist();msgs['joint_states'].velocity=obs['rad_s']
    for k in ('rgb','depth','instance','semantic','camera_info'):msgs[k].header.frame_id='inspection_optical'
    for k in ('thermal','thermal_info'):msgs[k].header.frame_id='thermal_optical'
    stamp=msgs['rgb'].header.stamp
    for name,v in r['extrinsics'].items():
     tr=tf(stamp,'base_link',name+'_optical',*v[:3])
     q=tr.transform.rotation;q.x,q.y,q.z,q.w=v[3:]
     msgs['/tf'].transforms.append(tr)
    for name in ['nav','side']:
     arr=data[name+'_rgb']
     msg=Image(height=arr.shape[0],width=arr.shape[1],encoding='rgb8',step=arr.shape[1]*3)
     msg.header.stamp=stamp;msg.header.frame_id=name+'_optical';msg.data=arr.tobytes()
     msgs[name+'_rgb']=msg
    safe=observation(msgs,ns)
    assert not set(safe)&{'gt','sr','environment','instance','semantic','labels'}
    for k in ['rgb','thermal','depth','lidar']:assert np.array_equal(safe[k],points if k=='lidar' else imgs[k])
    if compact_recording and i:msgs.pop("/tf_static",None)
    hashes=writer.write(msgs,ns)
    save_frame(out,i,ns,time.time_ns(),s,imgs,points,obs,label,hashes,[],handles=fw,loose=loose)
 writer.close()
 write(out/'config.json',info)
 manifest(out,dict(**({'recording':info['recording']} if 'recording' in info else {}),frames=n,seed=info['seed'],schema='0.8-dev',streams=info['source'],commit=info['commit']))
 print('exported',n,out)
if __name__=='__main__':
 p=argparse.ArgumentParser()
 for arg in ['src','out']:p.add_argument(arg,type=Path)
 for opt in ['compact-recording','large-mcap','no-cdr-hashes']:p.add_argument('--'+opt,action='store_true')
 p.add_argument('--export-loose',action=argparse.BooleanOptionalAction,default=None)
 transfer(**vars(p.parse_args()))
