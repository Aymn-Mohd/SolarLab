import numpy as np
class Base:
    def load(self,config):self.config=config;self.reset()
    def reset(self):pass
class Identity(Base):
    def predict(self,o):return dict(type='pose',xyz=[0.,0.,0.])
class Wheel(Base):
    def predict(self,o):return dict(type='pose',xyz=o['wheel'][:3],yaw=o['wheel'][3])
class Constant(Base):
    def predict(self,o):return dict(type='sr',value=.95)
class Ratio(Base):
    def predict(self,o):
        a=[r for r in o['electrical'] if r[0].startswith('string')]
        return dict(type='sr',value=min(1.,a[1][3]/a[0][3]) if a[0][3]>0 else 1.)
class Crash(Base):
    def predict(self,o):
        import os
        os._exit(7)
class Slow(Base):
    def predict(self,o):
        import time
        time.sleep(20)
class Hotspot(Base):
    def predict(self,o):
        a=o['thermal'].astype(float)/100
        return dict(type='ir',value=bool(a.max()-np.median(a[248:264,312:328])>1.0),contrast=float(a.max()-np.median(a[248:264,312:328])))
class Nearest(Base):
    def reset(self):self.gallery=[]
    def predict(self,o):
        # Database pose metadata is never exposed to query inference.
        import cv2
        x=cv2.resize(o['rgb'],(24,16),interpolation=cv2.INTER_AREA).astype(np.float32).ravel()
        if o.get('database'):
            self.gallery.append(x);return dict(type='row',index=len(self.gallery)-1)
        return dict(type='row',index=int(np.argmin(np.sum((np.asarray(self.gallery)-x)**2,axis=1))))
class Flow(Base):
    """Smoke baseline. Fixed north optic axis, RGB-D median translational flow."""
    def reset(self):self.prev=None;self.xy=np.zeros(2)
    def predict(self,o):
        import cv2
        cv2.setNumThreads(1)
        img=cv2.cvtColor(o['rgb'],cv2.COLOR_RGB2GRAY);depth=o['depth']
        if self.prev is not None:
            old,d=self.prev
            pts=cv2.goodFeaturesToTrack(old,300,.005,5,mask=((d>0)&(d<50000)).astype('u1'))
            if pts is not None:
                cur,st,err=cv2.calcOpticalFlowPyrLK(old,img,pts,None,winSize=(31,31),maxLevel=4)
                ok=st.ravel().astype(bool)
                def lift(x,dep):
                    x=x[ok,0];i,j=np.rint(x).astype(int).T
                    z=dep[j.clip(0,len(img)-1),i.clip(0,img.shape[1]-1)]/5000
                    return np.stack([(x[:,0]-img.shape[1]/2)*z/(img.shape[1]/2),z],1)
                a,b=lift(pts,d),lift(cur,depth)
                good=(a[:,1]>0)&(b[:,1]>0)&(np.abs(a[:,1]-b[:,1])<1.5)
                if good.any():self.xy+=np.median(a[good]-b[good],axis=0)
        self.prev=img,depth
        return dict(type='pose',xyz=[*self.xy.tolist(),0.])
class Kiss(Base):
    def reset(self):
        from kiss_icp.kiss_icp import KissICP
        from kiss_icp.config import KISSConfig
        cfg=KISSConfig();cfg.data.deskew=False;cfg.data.max_range=35.;cfg.mapping.voxel_size=.2
        cfg.registration.max_num_threads=1
        self.k=KissICP(cfg)
    def predict(self,o):
        pts=o['lidar'][:,:3].astype('f8')
        self.k.register_frame(pts,np.zeros(len(pts)))
        m=self.k.last_pose
        return dict(type='pose',xyz=m[:3,3].tolist(),yaw=float(np.arctan2(m[1,0],m[0,0])))
class Torch(Base):
    def load(self,c):
        import torch
        self.t=torch;self.device=c['device'];self.net=torch.jit.load(c['weights'],map_location=self.device).eval()
    def predict(self,o):
        with self.t.inference_mode():
            x=self.t.from_numpy(o['rgb'].copy()).float().permute(2,0,1)[None].to(self.device)/255
            return dict(type='sr',value=float(self.net(x).flatten()[0]))
class Onnx(Base):
    def load(self,c):
        import onnxruntime as ort
        p='CUDAExecutionProvider' if c['device'].startswith('cuda') else 'CPUExecutionProvider'
        if p not in ort.get_available_providers():raise RuntimeError('provider unavailable')
        self.net=ort.InferenceSession(c['weights'],providers=[p])
    def predict(self,o):
        x=o['rgb'].transpose(2,0,1)[None].astype('f4')/255
        return dict(type='sr',value=float(self.net.run(None,{self.net.get_inputs()[0].name:x})[0].flat[0]))
