"""Session-only USD dust points. Never alter the captured stage or source material."""
import subprocess,json,os,atexit
from pathlib import Path
from pxr import UsdGeom,Gf,Vt
import numpy as np
class Native:
    def __init__(self,stage,key,site,args):
        self.site=site;self.key=key;self.stage=stage;self.frame=-1
        mode=args.weather or ('dust' if args.out else 'live')
        self.live=mode=='live'
        if args.out and self.live:raise ValueError('Use a frozen dust, wash or clean state for capture')
        cmd=['/usr/bin/node','maps/runtime.mjs',args.inputs,key,mode,str(args.out or '-'),args.hour,args.cloud,args.wind,args.aod,args.rain]
        self.proc=subprocess.Popen(list(map(str,cmd)),env={'PATH':'/usr/bin:/bin'},stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
        atexit.register(self.close)
        self.cloud=UsdGeom.Points.Define(stage,'/World/Parcels')
        self.cloud.CreateDisplayColorAttr([(.65,.43,.19)])
        self.root='/World/'+key
        clean=stage.GetPrimAtPath(self.root+'/Coating_clean/map')
        if clean:
            value=clean.GetAttribute('inputs:file').Get()
            for obj in stage.GetPrimAtPath(self.root).GetChildren():
                if obj.GetName().startswith('Coating_'):
                    obj.GetChild('map').GetAttribute('inputs:file').Set(value)
        self.hour = int(args.hour)
        self.update(0)
    def close(self):
        if self.proc.poll() is None:
            self.proc.stdin.close();self.proc.wait(timeout=10)
    def update(self,t):
        frame=int(t*10)*3 if self.live else 0
        if frame==self.frame or self.frame>960:return
        self.frame=frame
        print(frame,file=self.proc.stdin,flush=True)
        d=json.loads(self.proc.stdout.readline());assert d['hash']==self.site.hash
        a=np.asarray(d.pop('dots'),dtype='f').reshape(-1,4)
        self.cloud.CreatePointsAttr().Set(Vt.Vec3fArray.FromNumpy(a[:,:3].copy()))
        self.cloud.CreateWidthsAttr().Set(Vt.FloatArray.FromNumpy(a[:,3].copy()))
        if frame==0:
            sun=self.stage.GetPrimAtPath(self.root+'/Sun')
            sun.GetAttribute('inputs:intensity').Set(2200*d['beam'])
            sun.GetAttribute('xformOp:rotateXYZ').Set(Gf.Vec3f(90-d['el'],0,180-d['az']))
            sky=self.stage.GetPrimAtPath(self.root+'/Sky')
            if self.key=='agri' and sky:
                hdri='sunset_meadow_path_4k.exr' if (self.hour<=7 or self.hour>=17) else 'farm_field_4k.exr'
                p=Path('data/maps/assets/agri_v2')/hdri
                if p.exists():
                    sky.GetAttribute('inputs:texture:file').Set(str(p.resolve()))
                    sky.GetAttribute('inputs:intensity').Set(900.0 if (self.hour<=7 or self.hour>=17) else 1000.0)
            if d['el']<=0 and sky:sky.GetAttribute('inputs:intensity').Set(0.)
        if frame%30==0:print('METERS',self.key,frame,len(a),json.dumps({k:v for k,v in d.items() if k!='rows'}),flush=True)
