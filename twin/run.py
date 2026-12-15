from contextlib import nullcontext
import os,json,csv,math,time,shutil,hashlib,subprocess,resource,signal,uuid,fcntl,base64
from pathlib import Path
import numpy as np
import cv2,rclpy
from .bridge import Bridge,Writer,make,readbag,Stage
from .sensors import sense
ROOT=Path(__file__).resolve().parents[1]
def write(p,x):
    tmp=p.with_suffix('.part')
    tmp.write_text(json.dumps(x,sort_keys=True,allow_nan=False))
    tmp.replace(p)
def sha(p):
    with p.open('rb') as f:
        d=hashlib.sha256()
        for block in iter(lambda:f.read(2**20),b''):d.update(block)
    return d.hexdigest()
def commit():
    archive=ROOT/'SOURCE_COMMIT'
    if archive.is_file():return archive.read_text().strip()
    return subprocess.check_output(['git','rev-parse','HEAD'],text=True,cwd=ROOT).strip()
def manifest(folder,metadata):
    files={str(p.relative_to(folder)):sha(p) for p in sorted(folder.rglob('*')) if p.is_file() and p!=folder/'manifest.json'}
    write(folder/'manifest.json',dict(metadata,files=files))
def check(folder):
    m=json.loads((folder/'manifest.json').read_text())
    for path,v in m['files'].items():
        if sha(folder/path)!=v:raise ValueError('checksum '+path)
    return m
def config(a):
    if not all(map(math.isfinite,[a.hours,a.speed,a.period,a.reserve_gb])) or a.reserve_gb<0 or a.seed not in range(100,110) or not math.isfinite(a.hours) or a.hours<=0 or a.period<=0 or a.speed<=0 or a.chunk<=0:raise ValueError('Only dev 100–109, positive durations/rates')
    opts={'seed':a.seed,'schema':'0.5.0','duration':a.hours*3600,'period':a.period,'chunk':a.chunk,'site':a.site,'studio':{},'events':[],'model':a.model,'backend':'analytic'}
    if a.sensor_rate:
        n=a.sensor_rate
        if any(abs(x*n-round(x*n))>1e-6 for x in (a.period,opts['duration'])):raise ValueError('period and duration must be whole sensor ticks')
        opts.update(schema='0.6-dev',sensor_rate=n,stamp_unit='integer_ms')
    if a.rtx_route:
        from .route import preset as route_preset
        route_preset(ROOT,a,opts,sha)
    elif a.render=='isaac':
        preset=ROOT/'data/v6/paired/preset.json'
        expected=json.loads(preset.read_text())
        if a.config or a.calibration or a.weather or any(opts.get(k)!=expected[k] for k in ['seed','period','sensor_rate']) or opts['duration']>expected['duration']:
            raise ValueError('Isaac replay requires the baked 20 Hz seed 100 preset, period 10 and <=5 s')
        opts.update(studio=expected['studio'],backend='isaac-replay',render_hash=sha(preset.with_name('live')/'snapshot.json'))
    if a.config:
        cfg=json.loads(a.config.read_text());opts['studio']=cfg.get('config',{});opts['events']=cfg.get('events',[])
        if opts['studio'].get('seed',a.seed)!=a.seed:raise ValueError('seed mismatch')
    if a.calibration:
        import yaml
        r=yaml.safe_load(a.calibration.read_text())['rover']
        opts['studio'].update({k:r[v] for k,v in zip(['speed','battery','drive','idle','payload'],['speed_mps','battery_wh','P_drive_w','P_idle_w','P_payload_w'])})
        opts['calibration']=sha(a.calibration)
    if a.weather:
        with a.weather.open() as f:
            for row in csv.DictReader(f):
                ev={'t':int(row['t_s']),'patch':{k:float(row[k]) for k in ['wind','air','cover','rain','tau'] if row.get(k)}}
                if row.get('poa_wm2'):
                    ev['poa']=float(row['poa_wm2'])
                    if not 0<=ev['poa']<=2000:raise ValueError('POA out of bounds')
                opts['events'].append(ev)
    opts['events'].sort(key=lambda e:e['t'])
    for e in opts['events']:
        if e['t']<0 or not isinstance(e['t'],int):raise ValueError('event time')
    compact=getattr(a,'compact_recording',False)
    loose=getattr(a,'export_loose',None)
    if compact or loose is False or any(getattr(a,k,False) for k in ('large_mcap','no_cdr_hashes','headless','fast_discovery')):
        opts['recording']=dict(loose=not compact if loose is None else loose,static_once=compact,
            hashes=not a.no_cdr_hashes,large=a.large_mcap,headless=a.headless,fast=a.fast_discovery)
    return opts
class FrameWriter:
    """Keep chunk text logs open across frames instead of reopening five files per frame."""
    def __init__(self,path):
        self.gt=(path/'groundtruth.txt').open('a')
        self.rgb=(path/'rgb.txt').open('a')
        self.depth=(path/'depth.txt').open('a')
        self.elec_f=(path/'electrical.csv').open('a')
        self.elec=csv.writer(self.elec_f)
        if not self.elec_f.tell():self.elec.writerow(['frame','sim_ns','wall_ns','channel','volts','amps','watts','poa_wm2','cell_c'])
        self.frames=(path/'frames.jsonl').open('a')
    def close(self):
        for f in (self.gt,self.rgb,self.depth,self.elec_f,self.frames):f.close()
    def __enter__(self):return self
    def __exit__(self,*exc):self.close()
def save_frame(path,i,ns,wall,s,images,points,obs,label,hashes,events,handles=None,loose=True):
    tag=str(ns//10**9)+'.%09d'%(ns%10**9)
    for k,img in (images.items() if loose else ()):
        if k=='rgb':img=cv2.cvtColor(img,cv2.COLOR_RGB2BGR)
        if not cv2.imwrite(str(path/k/(tag+'.png')),img):raise OSError('image write failed')
    if loose:points.tofile(path/'velodyne'/('%08d.bin'%i))
    r=s['rover']
    extra={k:v for k,v in obs.items() if k!='channels'}
    record=dict(frame=i,sim_ns=ns,wall_ns=wall,tag=tag,observations=extra,gt=r,label=label,sun=s['sun'],sr=[row['sr'] for row in s['rows']],cloud=s['cloud'],ac_w=s['ac'],wh=s['wh'],events=events,cdr=hashes)
    if 'surface' in s:record['surface']=s['surface']
    if 'plant_t' in s:record['plant_t']=s['plant_t']
    from .terrain import quat
    with (nullcontext(handles) if handles is not None else FrameWriter(path)) as logs:
        print(tag,r['x'],r['y'],r.get('z',0),*(quat(r) if 'pitch' in r else [0,0,math.sin(r['yaw']/2),math.cos(r['yaw']/2)]),file=logs.gt)
        if loose:print(tag,'rgb/'+tag+'.png',file=logs.rgb)
        if loose:print(tag,'depth/'+tag+'.png',file=logs.depth)
        logs.elec.writerows([i,ns,wall,*row] for row in obs['channels'])
        print(json.dumps(record,allow_nan=False),file=logs.frames)
def dirs(path):
    for name in ['rgb','depth','semantic','instance','thermal','velodyne']:(path/name).mkdir(parents=True)
def chunks(dest):return sorted(p for p in dest.glob('chunk-*') if p.is_dir())
def checkpoint(dest):
    done=chunks(dest)
    if not done:return None
    last=done[-1];check(last);return last/'checkpoint.json'
def run(a):
    while True:
        target=segment(a)
        if not target:return
        a.out=target;a.resume=False
        print('reset to',target,flush=True)
def segment(a):
    dest=a.out.resolve();dest.mkdir(exist_ok=True,parents=True)
    lock=(dest/'.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    cfg=config(a);fp=dest/'config.json'
    if fp.exists():
        if not a.resume or cfg!=json.loads(fp.read_text()):raise ValueError('existing run: match configuration and --resume or change --out')
    else:write(fp,cfg)
    for p in dest.glob('.pending-*'):p.rename(dest/('.interrupted-'+uuid.uuid4().hex))
    ck=checkpoint(dest)
    if (dest/'complete.json').exists():print('already complete');return
    meta=dict(seed=a.seed,config_hash=sha(fp),commit=commit(),schema=cfg['schema'])
    io=cfg.get('recording',{})
    if io:meta['recording']=io
    if ck and check(ck.parent)['config_hash']!=meta['config_hash']:raise ValueError('changed config')
    from .rates import contract,interleave
    rate=a.sensor_rate
    meta['streams']=contract(rate,a.period) if rate else {k:dict(hz=1/a.period,source='analytic') for k in contract(20,a.period)}
    route=None
    if a.rtx_route:
        from .route import Route,folder
        route=Route(folder(ROOT,a))
        meta['lighting']='fixed E1a reference, nominal flat POA, analytic auxiliary sensors'
        for k in ['rgb','depth','semantic','instance','camera_info']:meta['streams'][k]['source']='Isaac RTX replay'
    elif a.render=='isaac':
        rendered=ROOT/'data/v6/paired/live'
        assert (rendered/'render.json').exists()
        for k in ['rgb','depth','semantic','instance','camera_info']:meta['streams'][k]['source']='Isaac RTX replay'
    clock=['node',str(ROOT/'twin/clock.mjs'),str(fp)]+([str(ck)] if ck else [])
    start=time.monotonic();start_t=None;last_t=0;count=0;tmp=None;w=None;fw=None;model=None
    if io.get('static_once'):meta['streams']['/tf_static']=dict(cadence='first frame per chunk',source='analytic')
    rclpy.init();bridge=Bridge(.01 if rate else a.period)
    bridge.fast_discovery=io.get('fast',False)
    if a.model:
        from .models import Live
        model=Live(a,bridge)
    proc=subprocess.Popen(clock,stdout=subprocess.PIPE,text=True)
    try:
        for line in proc.stdout:
            blob=json.loads(line);s=blob['s'];state=blob['checkpoint'];c=state['state']['c'];i=state['next']-1
            meta['soiling_law']=state['state']['law']
            if 'layout' in blob:
                layout=blob['layout']
                if 'terrain' in layout:
                    from .terrain import collision
                    mesh=dest/'terrain.obj'
                    if not mesh.exists():collision(mesh,c,layout)
                    meta['terrain_sha256']=sha(mesh)
                if not (dest/'layout.json').exists():write(dest/'layout.json',layout)
            if start_t is None:start_t=s['t'];origin=time.monotonic()
            if tmp is None:
                if shutil.disk_usage(dest).free<a.reserve_gb*1024**3:raise SystemExit('disk reserve reached before next chunk')
                tmp=dest/('.pending-%09d'%i);dirs(tmp);w=Writer(tmp/'bag',io.get('large',False),io.get('hashes',True));fw=FrameWriter(tmp);first=i
            delay=(s['t']-start_t)/a.speed-(time.monotonic()-origin)
            bridge.wait(time.monotonic()+delay)
            ns=int(s['ms'])*1000000 if rate else round(s['ms']*1e6);wall=time.time_ns();tic=time.monotonic()
            if route:route.apply(s,c,i,ns)
            images,points,scan,obs=sense(s,c,layout,i,{})
            r=s['rover'];label=dict(row=r['corridor']+1 if r['corridor']>=0 else -1,corridor=r['corridor'],along=r['x'])
            if route:route.images(images,i)
            elif a.render=='isaac':
                from .bench import rtx
                stem=str(rendered/f'{i:04}')
                pose=json.loads(Path(stem+'.json').read_text())['pose']
                if not np.allclose(pose,[r['x'],r['y'],math.degrees(r['yaw']),r['corridor'],s['t']],atol=1e-8,rtol=0):raise ValueError('RTX capture pose mismatch')
                rtx(images,stem)
            messages=make(ns,s,images,points,scan,obs,label)
            if rate:
                interleave(i,rate,ns,a.seed,w,bridge,fw,r)
                if i%(rate//10):
                    del messages['wheel'],messages['joint_states']
                if i%rate:del messages['gnss']
                if i%round(rate*a.period):
                    del messages['electrical']
                    obs['channels']=[]
            if io.get('static_once') and i!=first:messages.pop('/tf_static',None)
            bridge.publish(messages)
            if model:model.predict(messages,ns,tmp)
            hashes=w.write(messages,ns)
            save_frame(tmp,i,ns,wall,s,images,points,obs,label,hashes,blob['log'],handles=fw,loose=io.get('loose',True))
            bridge.latency=(time.monotonic()-tic)*1000
            count+=1;last_t=s['t']
            if not io.get('headless') and (time.monotonic()-getattr(bridge,'preview',0)>.5 or last_t>=cfg['duration']):
                write(dest/'latest.json',dict(frame=i,streams=meta["streams"],state=s,clock=state['state'],images={k:base64.b64encode(cv2.imencode('.png',v[:,:,::-1] if k=='rgb' else cv2.convertScaleAbs(v,alpha=.01))[1]).decode() for k,v in images.items() if k in ['rgb','depth','thermal']}))
                bridge.preview=time.monotonic()
            if bridge.reset or i-first+1>=a.chunk or last_t>=cfg['duration'] or shutil.disk_usage(dest).free<a.reserve_gb*1024**3:
                w.close();w=None;fw.close();fw=None;write(tmp/'checkpoint.json',state)
                manifest(tmp,dict(meta,first=first,last=i))
                target=dest/('chunk-%09d'%first);tmp.rename(target);tmp=None
                write(dest/'progress.json',dict(next=i+1,t=last_t,checkpoint=str(target/'checkpoint.json')))
                print('commit',i,last_t,resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,flush=True)
            if bridge.reset:
                target=dest.with_name(dest.name+'-reset-'+uuid.uuid4().hex[:8])
                write(dest/'reset.json',dict(next_run=str(target),last=i))
                return target
        if proc.wait()!=0:raise RuntimeError('clock failed')
        duration=time.monotonic()-start
        result=dict(meta,seconds=cfg['duration'],frames=round(cfg['duration']*rate)+1 if rate else math.ceil(cfg['duration']/a.period)+1,session_frames=count,wall_s=duration,effective_speed=(last_t-(start_t or 0))/duration,peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,child_peak_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)
        result['bytes']=sum(p.stat().st_size for p in dest.rglob('*') if p.is_file())
        write(dest/'manifest.json',dict(result,files={str(p.relative_to(dest)):sha(p) for p in [fp,dest/'layout.json',*dest.glob('terrain.obj'),*[ch/'manifest.json' for ch in chunks(dest)]]}))
        write(dest/'complete.json',result);print(result)
    finally:
        if proc.poll() is None:proc.terminate();proc.wait()
        if w:w.close()
        if fw:fw.close()
        if model:model.close()
        bridge.close()
        if rclpy.ok():rclpy.shutdown()
