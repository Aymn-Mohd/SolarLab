"""Baked 20 Hz E1a replay. Lighting and electrical state held at the selected benchmark condition."""
import json,math
from pathlib import Path
import numpy as np
import cv2

def folder(root,a):
    return root/'data/v7/dense'/a.rtx_route/f'{a.seed}-00'

def preset(root,a,opts,sha):
    if a.render!='isaac' or a.seed not in (100,101) or a.sensor_rate!=20 or a.weather or a.config or a.calibration:
        raise ValueError('RTX route requires --render isaac --sensor-rate 20 --seed 100 or 101 and no external state overrides')
    d=folder(root,a)
    n=json.loads((d/'done.json').read_text())['n']
    if n!=5506 or round(opts['duration']*20)>=n:raise ValueError('baked route ends at 275.25 s')
    opts.update(backend='isaac-route',schema='0.7-dev',profile=a.rtx_route,route_hash=sha(d/'frames.jsonl'),render_hash=sha(d/'config.json'),studio=dict(cover=0,dust=0,rate=0))

class Route:
    def __init__(self,d):
        self.d=d
        self.frames=[json.loads(r) for r in (d/'frames.jsonl').read_text().splitlines()]
        self.tags=[r.split()[0] for r in (d/'rgb.txt').read_text().splitlines()]
        assert len(self.frames)==len(self.tags)==5506
        self.cfg=json.loads((d/'config.json').read_text())
        self.distance=np.r_[0.,np.cumsum(np.hypot(np.diff([r['x'] for r in self.frames]),np.diff([r['y'] for r in self.frames])))]
    def apply(self,s,c,i,ns):
        f=self.frames[i]
        if f['frame']!=i or f['sim_ns']!=ns or abs(float(self.tags[i])-ns/1e9)>1e-6:raise ValueError('baked pose time mismatch')
        r=s['rover'];wh=s['t']*(c['drive']+c['idle']+c['payload'])/3600
        r.update(duration=275.25,need=275.25*(c["drive"]+c["idle"]+c["payload"])/3600,x=f['x'],y=f['y'],yaw=math.radians(f['yaw']),corridor=f['corridor_id'],traveled=float(self.distance[i]),wh=wh,remaining=c['battery']-wh,state='Complete' if i==5505 else 'Inspecting')
        el=self.cfg['elevation'];az=self.cfg['azimuth']
        a,b,t=map(math.radians,(el,az,c['tilt']))
        u=math.sin(a);n=math.cos(a)*math.cos(b)
        s['sun'].update(elevation=el,azimuth=az,east=math.cos(a)*math.sin(b),north=n,up=u,dni=800.,dhi=140.)
        poa=800*max(0,u*math.cos(t)-n*math.sin(t))+140*(1+math.cos(t))/2
        temp=c['air']+poa*(math.exp(-3.47-.0594*c['wind'])+.003)
        dc=c['rating']*poa/1000*(1-.0029*(temp-25))
        z=dc/c['rating'];ac=max(0,min(.96,.96/.9637*(-.0162*z*z+.9858*z-.0059)))*c['rating']
        for p in s['panels']:p.update(sr=1.,poa=poa,temp=temp,cloud=0.,trans=1.,dni=800.,dhi=140.,clean=dc,dc=dc)
        for row in s['rows']:row.update(sr=1.,poa=poa,cloud=0.,clean=dc*c['columns'],dc=dc*c['columns'],ac=ac*c['columns'],cleanAC=ac*c['columns'],clearAC=ac*c['columns'],wh=ac*c['columns']*s['t']/3600)
        w=ac*len(s['panels']);e=w*s['t']/3600
        s.update(poa=poa,cloud=0.,ac=w,cleanAC=w,clearAC=w,dc=dc*len(s['panels']),wh=e,cleanWh=e,clearWh=e)
    def images(self,images,i):
        for key in ['rgb','depth','instance']:
            v=cv2.imread(str(self.d/key/(self.tags[i]+'.png')),-1)
            if v is None:raise ValueError('missing baked '+key)
            images[key]=v[:,:,::-1].copy() if key=='rgb' else v.astype('<u2',copy=False)
        images['semantic']=((images['instance']>0)*2).astype('u1')
