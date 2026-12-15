"""Dev protocol runner. Raw generation precedes inference from sealed MCAP chunks."""
from functools import lru_cache
from .run import *
from .bridge import topic
from .battery import capacity_wh
from .models import Plugin,bag_observation
from .inspect_run import groups
from .metrics import trajectory,interval,retrieval
import itertools,re
PITCH=[5,6,7,8,10]
GEOMETRY={'landscape':(2.278,1.134),'portrait':(1.134,2.278),'double':(1.134,4.576)}
_IR_Y,_IR_X=np.ogrid[:512,:640]
_IR_FOCAL=math.hypot(640,512)/2/math.tan(math.radians(61/2))
_IR_COS_UAV=math.cos(math.radians(25))
_PANEL_RE=re.compile(r'/r(\d+)_p(\d+)/')

@lru_cache(maxsize=16)
def _ir_masks(view,altitude):
    uav=view=='uav'
    dist=(altitude-1.08) if uav else 3.1
    scale=_IR_FOCAL/dist;cos=_IR_COS_UAV if uav else .32
    xx=(_IR_X-320)/scale;yy=(_IR_Y-256)/(scale*cos)
    mask=(np.abs(xx)<.567)&(np.abs(yy)<1.139)
    spot=((xx-.05)**2+(yy+.04)**2)<.05**2
    return mask,spot

@lru_cache(maxsize=8)
def _rtx_axial_denom(H,W):
    v,u=np.ogrid[:H,:W]
    return np.sqrt(1+((v+.5-H/2)**2+(u+.5-W/2)**2)/(W/2)**2)

def cases(exp,seed,profile):
    if exp=='e1a':
        for j in range(12):
            p=ROOT/'data/v5/rtx'/profile/f'{seed}-{j:02}'
            if not (p/'render.json').exists():raise FileNotFoundError(p)
            yield dict(index=j,**json.loads((p/'snapshot.json').read_text())['case'],reference=j==0)
    if exp=='e1b':
        for p,g,n in itertools.product(PITCH,GEOMETRY,[0,.01,.02,.05]):
            yield dict(pitch=p,geometry=g,noise=n,reference=(p,g,n)==(6,'portrait',.02))
    if exp=='e2':
        for p,b in itertools.product(PITCH,[False,True]):yield dict(pitch=p,landmarks=b)
    if exp=='e3':
        for view,h in [('uav',v) for v in [10,20,30,40]]+[('ugv',.6)]:
            for poa in [400,600,800,1000]:yield dict(view=view,altitude=h,poa=poa)
def layout_for(c):
    w=c['width'];length=c['length'];pitch=c['pitch'];n=c['columns']
    return dict(span=n*(w+.02)-.02,panels=[dict(x=w/2+j*(w+.02),y=i*pitch,z=.6+length*math.sin(math.radians(25))/2) for i in range(c['rows']) for j in range(n)])
def poses(exp,c,l,case,seed):
    if exp=='e1a':
        p=ROOT/'data/v5/rtx'/case['profile']/("%d-%02d"%(seed,case['index']))
        for j,(x,y,h,r,t) in enumerate(json.loads((p/'snapshot.json').read_text())['poses']):
            yield x,y,math.radians(h),r,t,dict(rtx=str(p/f'{j:04}'))
    if exp=='e1b':
        for j in range(40):
            x=1+j*.25
            yield x,c['pitch']/2,0.,0,j*.625,{}
    if exp=='e2':
        t=0.
        for query in [False,True]:
            for k in range(c['rows']-1):
                for x in np.arange(0,l['span'],.5):
                    yield float(x),(k+.5)*c['pitch']+.25*query,0.,k,t,dict(database=not query)
                    t+=1.25
    if exp=='e3':
        for j,dt in enumerate([0,2,5,10,20,40]):
            yield 2.,3.,0.,0,j/30.,dict(delta=dt)
def ir(case,temp,delta,seed):
    """Prescribed contrast. Paired negative and hotspot at identical geometry."""
    mask,spot=_ir_masks(case['view'],case['altitude'])
    rng=np.random.default_rng(seed)
    a=np.where(mask,temp,25.).astype('f')
    if delta:a[spot]+=delta
    a=cv2.GaussianBlur(a,(7,7),1.1)+rng.normal(0,.05,a.shape)
    return np.rint(100*(273.15+a)).astype('<u2')
def rtx(images,stem):
    images['rgb']=cv2.imread(stem+'.png')[:,:,::-1].copy()
    depth=np.load(stem+'.depth.npy');H,W=depth.shape
    axial=depth/_rtx_axial_denom(H,W)
    images['depth']=np.where((axial>0)&(axial<13),5000*axial,0).astype('<u2')
    mask=np.load(stem+'.mask.npy')
    ids=json.loads(Path(stem+'.json').read_text())['ids']
    if mask.size and int(mask.min())>=0 and int(mask.max())<65536:
        lut=np.zeros(int(mask.max())+1,'<u2')
        for k,path in ids.items():
            m=_PANEL_RE.search(str(path))
            if m:
                ki=int(k)
                if 0<=ki<len(lut):lut[ki]=int(m[1])*12+int(m[2])+1
        instance=lut[mask]
    else:
        instance=np.zeros(mask.shape,'<u2')
        for k,path in ids.items():
            m=_PANEL_RE.search(str(path))
            if m:instance[mask==int(k)]=int(m[1])*12+int(m[2])+1
    images['instance']=instance;images['semantic']=((instance>0)*2).astype('u1')
def generate(path,exp,case,seed,noise_seed,backend):
    if (path/'manifest.json').exists():
        m=check(path)
        if m['case']!=case:raise ValueError('stale data')
        return
    if shutil.disk_usage(path.parent).free<10*1024**3:raise OSError('disk reserve')
    tmp=path.with_name('.'+path.name+'-'+uuid.uuid4().hex);dirs(tmp)
    w,L=GEOMETRY[case.get('geometry','portrait')]
    c=dict(seed=seed,width=w,length=L,columns=12,rows=6,pitch=case.get('pitch',6),tilt=25,air=25)
    l=layout_for(c)
    if exp=='e1a':
        snap=json.loads(Path(next(poses(exp,c,l,case,seed))[-1]['rtx']).with_name('snapshot.json').read_text())
        l['panels']=[dict(x=x,y=y,z=z) for x,y,z,_,_ in snap['panels'].values()]
    cfg=dict(exp=exp,seed=seed,case=case,geometry=c,noise_seed=noise_seed,backend=backend)
    capacity=cfg['battery_wh']=capacity_wh(case)
    write(tmp/'config.json',cfg);write(tmp/'layout.json',l)
    sr=case.get('sr',1.);el=case.get('elevation',55)
    angle=math.radians(el);tilt=math.radians(25)
    poa=case.get('poa',800*(math.sin(angle)*math.cos(tilt)+math.cos(angle)*math.sin(tilt)*int(case.get('aligned',False)))+140*(1+math.cos(tilt))/2)
    temp=25+poa*(math.exp(-3.47-.0594*2)+.003)
    power=570*poa/1000*(1-.0029*(temp-25))*sr
    ac_val=max(0.,min(.96*6840,.96/.9637*(-.0162*(power/570)**2+.9858*power/570-.0059)*6840))*6
    panels=[dict(id=f'r{i//12:03}_p{i%12:03}',sr=sr,temp=temp,poa=poa,dc=power,trans=1.) for i in range(72)]
    s=dict(panels=panels,rows=[dict(row=j,sr=sr,poa=poa) for j in range(6)],sun=dict(elevation=el,azimuth=180 if case.get('aligned') else 270),cloud=0.,ac=ac_val,wh=0.)
    sense_case=dict(case,noise_seed=noise_seed)
    from .sensors import sense
    series=np.load(ROOT/'data/v5/gazebo-sync'/f"{seed}-{c['pitch']}-{case['geometry']}.npz") if exp=='e1b' and backend=='gazebo' else None
    from contextlib import ExitStack
    with ExitStack() as resources:
        if series is not None:resources.callback(series.close)
        writer=Writer(tmp/'bag')
        resources.callback(writer.close)
        fw=resources.enter_context(FrameWriter(tmp))
        for i,(x,y,yaw,corr,sec,extra) in enumerate(poses(exp,c,l,case,seed)):
            ns=1802678400000000000+round(sec*1e9)
            s['rover']=dict(x=x,y=y,yaw=yaw,corridor=corr,remaining=capacity-sec*85/3600,traveled=sec*.4)
            s['ac']=ac_val
            s['wh']=ac_val*sec/3600
            label=dict(row=corr+1 if corr>=0 else -1,corridor=corr,along=x,**extra)
            images,points,scan,obs=sense(s,c,l,i,sense_case)
            if exp=='e1a':rtx(images,extra['rtx'])
            if series is not None:
                points=series[str(i)].astype('<f4')
                rng=np.random.default_rng([seed,noise_seed,i])
                points[:,:3]*=1+rng.normal(0,case['noise'],(len(points),1))/np.maximum(.01,np.linalg.norm(points[:,:3],axis=1)[:,None])
            if exp=='e3':images['thermal']=ir(case,temp,extra['delta'],seed)
            msgs=make(ns,s,images,points,scan,obs,label)
            hashes=writer.write(msgs,ns)
            save_frame(tmp,i,ns,time.time_ns(),s,images,points,obs,label,hashes,[],handles=fw)
    manifest(tmp,dict(cfg,commit=commit(),config_hash=sha(tmp/'config.json'),schema='0.5.0',frames=i+1))
    tmp.rename(path)

def score(folder,plugin,exp,target,mono=False):
    plugin.call(None);gt=[];est=[];db=[];queries=[];ir_hits=[];outputs=[];latencies=[];failures=0
    needed={'e2':('rgb',),'e1a':('rgb',) if mono else ('rgb','depth'),'e1b':('lidar','imu'),'e3':('thermal',)}[exp]
    want_topics={topic(k) for k in needed}
    with (folder/'frames.jsonl').open() as jf:
        records=map(json.loads,jf)
        for rec,(ns,m) in zip(records,groups(folder,topics=want_topics),strict=True):
            assert ns==rec['sim_ns']
            obs=bag_observation(m,ns,keys=needed)
            label=rec['label'];pose=rec['gt'];x,y=pose['x'],pose['y']
            if exp=='e2':obs['database']=label['database']
            response=plugin.call(obs);outputs.append(dict(sim_ns=ns,**response))
            if 'error' in response:failures+=1;continue
            latencies.append(response['latency_ms']);out=response['output']
            if exp in ['e1a','e1b']:
                if out['type']!='pose':raise ValueError('requires pose')
                yaw=out.get('yaw',0)
                est.append([ns/1e9,*out['xyz'],0,0,math.sin(yaw/2),math.cos(yaw/2)])
                gt.append([ns/1e9,x,y,0,0,0,math.sin(pose['yaw']/2),math.cos(pose['yaw']/2)])
            if exp=='e2':
                pos=[x,y,label['corridor']]
                if label['database']:db.append(pos)
                else:queries.append((pos,int(out['index'])))
            if exp=='e3':
                value=bool(out['boxes']) if out['type']=='boxes' else bool(out['value'])
                ir_hits.append((label['delta'],value))
    target.mkdir(parents=True,exist_ok=True);write(target/'outputs.json',outputs)
    info=dict(failed=failures,latency_ms=float(np.mean(latencies)) if latencies else None)
    if failures:return dict(info,status='model_error')
    if exp=='e2':return dict(info,**retrieval(db,queries,5))
    if exp=='e3':
        return dict(info,detect_rate=float(np.mean([p for dt,p in ir_hits if dt])),false_positive=int(ir_hits[0][1]),by_delta=dict(ir_hits))
    np.savetxt(target/'estimated.tum',est,fmt='%.9f')
    from .motion import drift
    return dict(info,**drift(gt,est),**trajectory(gt,est,mono))

def bench(a):
    seeds=[int(i) for i in a.seeds.split(',')]
    if not seeds or len(set(seeds))!=len(seeds) or not set(seeds)<=set(range(100,110)):raise ValueError('only unique dev seeds 100–109')
    exp=a.exp
    backend={'e1a':'isaac-'+a.profile,'e1b':a.backend,'e2':'analytic','e3':'prescribed'}[exp]
    dest=a.out.resolve()/exp/backend
    run=dest/(a.model.replace(':','-')+'-'+a.seeds+('-mono' if a.mono else '')+'-n'+str(a.noise_seed))
    raw=dest/('raw-'+str(a.noise_seed))
    raw.mkdir(parents=True,exist_ok=True)
    if (run/'manifest.json').exists():
        check(run);print('frozen',run);return
    plugin=Plugin(a)
    if plugin.error:raise RuntimeError(plugin.error)
    results=[]
    try:
        for seed in seeds:
            batch=[]
            for i,case in enumerate(cases(exp,seed,a.profile)):
                name=f'{seed}-{i:03}';folder=raw/name;target=run/name
                generate(folder,exp,case,seed,a.noise_seed,backend)
                if (target/'score.json').exists():result=json.loads((target/'score.json').read_text())
                else:
                    result=dict(seed=seed,case=case,raw_manifest=sha(folder/'manifest.json'),**score(folder,plugin,exp,target,a.mono))
                    write(target/'score.json',result)
                print(name,result,flush=True);batch.append(result)
                if result.get('failed'):raise RuntimeError('model errors: '+str(target))
            if exp in ('e1a','e1b'):
                ref=next(z for z in batch if z['case']['reference'])
                baseline=ref.get('ate_m') if ref.get('motion_valid',False) else None
                for z in batch:z['relative_ate']=z['ate_m']/baseline if baseline and z.get('motion_valid',False) and 'ate_m' in z else None
            results+=batch
    finally:plugin.close()
    field={'e1a':'relative_ate','e1b':'relative_ate','e2':'wrr','e3':'detect_rate'}[exp]
    means=[float(np.mean([z[field] for z in results if z['seed']==seed and z.get(field)!=None])) for seed in seeds if any(z['seed']==seed and z.get(field)!=None for z in results)]
    summary=dict(exp=exp,backend=backend,model=a.model,metric=field,conditions=len(results),dev_only=True,
                 note='Development pilot only. MAIN has only five seed clusters. These development clusters do not estimate MAIN.',
                 **(interval(means) if means else dict(mean=None,ci95=None,clusters=0)))
    write(run/'results.json',results);write(run/'summary.json',summary)
    (run/'numbers.tex').write_text('% Dev pilots only. MAIN has only five clusters.\n'+r'\newcommand{\SolarLabPilotMean}{'+(str(round(summary['mean'],6)) if means else 'NA')+'}\n')
    manifest(run,dict(summary,commit=commit(),schema='0.5.0',seeds=seeds))
    print(run,summary)
