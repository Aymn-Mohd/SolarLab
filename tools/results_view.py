"""Build a standalone evidence viewer from immutable synthetic dev runs, no simulator required."""
import base64, csv, hashlib, json
from pathlib import Path
import cv2
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'releases/results-05'
DATA=ROOT/'data/v5'
def read(p):return json.loads(p.read_text())
def records(p):
    with p.open() as f:
        for line in f:yield json.loads(line)
def verify(p):
    for rel,h in read(p/'manifest.json')['files'].items():
        assert hashlib.sha256((p/rel).read_bytes()).hexdigest()==h,rel
def seq(name,i,seed=100):
    folder=DATA/'bench'/name
    key=f'{seed}-{i:03}'
    raw=folder/'raw-0'/key
    run=next(folder.glob('twin*-n0'))/key
    score=read(run/'score.json')
    assert score['raw_manifest']==hashlib.sha256((raw/'manifest.json').read_bytes()).hexdigest()
    verify(raw)
    frames=list(records(raw/'frames.jsonl'))
    pred=read(run/'outputs.json')
    assert all(a['sim_ns']==b['sim_ns'] for a,b in zip(frames,pred,strict=True))
    return raw,frames,[v['output'] for v in pred],score,run
def pic(a,w=None,q=87):
    if w:a=cv2.resize(a,(w,round(a.shape[0]*w/a.shape[1])),interpolation=cv2.INTER_AREA)
    ok,buf=cv2.imencode('.jpg',a,[cv2.IMWRITE_JPEG_QUALITY,q])
    assert ok
    return 'data:image/jpeg;base64,'+base64.b64encode(buf).decode()
def field(p,f,key):return cv2.imread(str(p/key/(f['tag']+'.png')),-1)
def track(name,i):
    p,frames,pred,score,run=seq(name,i)
    t=np.loadtxt(p/'groundtruth.txt');v=np.loadtxt(run/'estimated.tum')
    assert np.allclose(t[:,0],v[:,0],rtol=0,atol=1e-6)
    assert np.allclose(v[:,1:4],[f['xyz'] for f in pred],atol=1e-8)
    a=t[:,1:4];b=v[:,1:4]
    # Match the SE(3) alignment in twin.metrics, including its determinant correction.
    A=a-a.mean(0);B=b-b.mean(0)
    u,_,vh=np.linalg.svd(B.T@A)
    aligned=B@(u*[1,1,np.sign(np.linalg.det(u@vh))])@vh*1.+a.mean(0)
    e=np.linalg.norm(aligned-a,axis=1)
    assert abs(np.sqrt(np.mean(e**2))-score['ate_m'])<1e-6
    out=dict(gt=a[:,:2].round(5).tolist(),est=aligned[:,:2].round(5).tolist(),err=e.round(5).tolist(),
             time=(t[:,0]-t[0,0]).round(3).tolist(),ate=score['ate_m'],rpe=score['rpe_per_m'],
             displacement=float(np.linalg.norm(b[-1]-b[0])),rgb=[],depth=[],mask=[],scan=[])
    for f in frames:
        if name.startswith('e1a'):
            out['rgb'].append(pic(field(p,f,'rgb'),480))
            d=field(p,f,'depth')/5000
            depth=cv2.applyColorMap(np.clip((1-d/13)*255,0,255).astype('uint8'),cv2.COLORMAP_TURBO)
            depth[d==0]=0
            out['depth'].append(pic(depth,320))
            m=field(p,f,'instance')
            mask=cv2.applyColorMap(((m*83)%256).astype('uint8'),cv2.COLORMAP_TURBO);mask[m==0]=0
            out['mask'].append(pic(mask,320))
        else:
            pts=np.fromfile(p/'velodyne'/('%08d.bin'%f['frame']),'<f4').reshape(-1,4)
            out['scan'].append(pts[:,:3].round(3).astype(float).round(3).tolist())
    return out

def thermal():
    views=[];hits=np.zeros((5,6),int);counts=np.zeros_like(hits)
    for seed in (100,101):
        for i in range(20):
            p,frames,pred,s,_=seq('e3/prescribed',i,seed)
            c=s['case'];items=[]
            for j,(f,k) in enumerate(zip(frames,pred)):
                a=field(p,f,'thermal').astype(float)/100
                base=np.median(a[248:264,312:328])
                assert abs(a.max()-base-k['contrast'])<1e-8
                assert k['value']==(k['contrast']>1)
                hits[i//4,j]+=int(k['value']);counts[i//4,j]+=1
                if seed!=100:continue
                crop=a[160:352,224:416]
                # Contrast map in K relative to detector reference, consistent limits within a sweep.
                z=np.clip((crop-base+1)/8*255,0,255).astype('uint8')
                im=cv2.applyColorMap(z,cv2.COLORMAP_INFERNO)
                items.append(dict(delta=f['label']['delta'],peak=round(a.max()-273.15,2),base=round(base-273.15,2),
                                  contrast=round(k['contrast'],3),hit=k['value'],img=pic(im,q=95)))
            if items:views.append(dict(case=c,items=items))
    assert counts.min()==counts.max()==8
    return dict(views=views,hits=hits.tolist())

def retrieval():
    scenes=[];summary=np.zeros((2,3),int)
    for seed in (100,101):
        for i in range(10):
            p,frames,pred,score,_=seq('e2/analytic',i,seed)
            db=[f for f in frames if f['label']['database']]
            pairs=[]
            for f,o in zip(frames,pred):
                if f['label']['database']:continue
                g=db[o['index']]
                def pos(r):return [r['label']['corridor'],r['gt']['x'],r['gt']['y']]
                a,b=pos(f),pos(g)
                dist=float(np.linalg.norm(np.subtract(a[1:],b[1:])))
                kind=2 if a[0]!=b[0] else int(dist>2)
                summary[i%2,kind]+=1
                if seed==100:pairs.append([f['frame'],g['frame'],a,b,round(dist,2),kind])
            if seed==100:
                assert [sum(x[-1]==j for x in pairs) for j in range(3)]==[score[k] for k in ('correct','right_row_wrong_position','wrong_row')]
                scenes.append(dict(pairs=pairs,imgs=[pic(field(p,f,'rgb'),q=82) for f in frames]))
    return dict(scenes=scenes,summary=summary.tolist())

def mission():
    root=ROOT/'runs/v5/nav3'
    nav=read(root/'nav.json')
    for k in ('gt','ekf','wheel'):
        a=np.loadtxt(root/(k+'.tum'))
        nav[k]=np.column_stack([a[:,0]-1802678400,a[:,1:3]]).round(5).tolist()
    return nav
def power():
    day=DATA/'day';verify(day)
    out=[]
    for ch in sorted(day.glob('chunk-*')):
        verify(ch)
        with (ch/'electrical.csv').open() as src:
            strings=[float(r['watts']) for r in csv.DictReader(src) if r['channel']=='string001']
        for f,w in zip(records(ch/'frames.jsonl'),strings,strict=True):
            out.append([round(f['ac_w']/1000,4),round(f['wh']/1000,5),round(f['sr'][1]*100,3),round(f['cloud']*100,2),round(w,2),round(f['sun']['elevation'],3)])
    assert len(out)==8641
    return out
def dump(p,d):p.write_text(json.dumps(d,separators=(',',':'),allow_nan=False))
if __name__=='__main__':
    OUT.mkdir(exist_ok=True,parents=True)
    result=dict(vision=track('e1a/isaac-native',0),lidar=track('e1b/gazebo',18),ir=thermal(),vpr=retrieval(),nav=mission(),power=power())
    dump(ROOT/'runs/v5/results/view.json',result)
    print('Verified input joins',len(result['power']),result['ir']['hits'],result['vpr']['summary'])
