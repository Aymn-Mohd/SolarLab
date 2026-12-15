import os,sys,subprocess,pickle,json,time,select,signal,math,re,tempfile
import numpy as np
from pathlib import Path
from .bridge import Stage,SENSOR,String,topic,rclpy,Image,Electrical,PointCloud2,Imu,NavSatFix,Odometry
from .run import chunks,check,ROOT
from .inspect_run import groups
ALLOWED={'rgb':Image,'depth':Image,'thermal':Image,'lidar':PointCloud2,'imu':Imu,'gnss':NavSatFix,'wheel':Odometry,'electrical':Electrical}
_EVAL_TOPICS={topic(k) for k in ALLOWED}|{topic('environment')}
def observation(m,ns,keys=None):
    o={'sim_ns':ns}
    want=ALLOWED if keys is None else keys
    for k in want:
        if k not in m:continue
        if k=='rgb':
            a=m[k];o[k]=np.frombuffer(a.data,dtype='u1').reshape(a.height,a.width,3)
        elif k in ('depth','thermal'):
            a=m[k];o[k]=np.frombuffer(a.data,dtype='<u2').reshape(a.height,a.width)
        elif k=='lidar':
            o['lidar']=np.frombuffer(m['lidar'].data,'<f4').reshape(-1,4)
        elif k=='imu':
            a=m['imu'];la=a.linear_acceleration;av=a.angular_velocity
            o['imu']=[la.x,la.y,la.z,av.x,av.y,av.z]
        elif k=='gnss':
            g=m['gnss'];o['gnss']=None if g.status.status<0 else [g.latitude,g.longitude,g.altitude]
        elif k=='wheel':
            p=m['wheel'].pose.pose;o['wheel']=[p.position.x,p.position.y,p.position.z,2*math.atan2(p.orientation.z,p.orientation.w)]
        elif k=='electrical':
            e=m['electrical'];o['electrical']=list(zip(e.channel,e.volts,e.amps,e.watts,e.irradiance_wm2,e.temperature_c))
    return o
def bag_observation(group,ns,keys=None):
    want=ALLOWED if keys is None else keys
    return observation({k:group[topic(k)][0] for k in want if topic(k) in group},ns,keys=want)
class Plugin:
    def __init__(self,a):
        self.p=None;self.error=None;self.timeout=a.timeout
        self.name=re.sub('[^A-Za-z0-9_]','_',a.model.split(':')[-1])
        config=dict(device=a.device,weights=str(getattr(a,'weights','') or ''))
        interpreter=os.environ.get('SOLARLAB_MODEL_PYTHON',sys.executable)
        if a.model=='twin.examples:Kiss' or a.model=='twin.examples:Onnx':interpreter=str(ROOT/'.local/model5/bin/python')
        if a.model=='twin.examples:Torch':interpreter=str(ROOT/'.train/bin/python')
        if a.device.startswith('cuda') and a.model in ('twin.examples:Torch','twin.examples:Onnx'):interpreter=str(ROOT/'.local/v6/cuda/bin/python')
        env=dict(os.environ,PYTHONPATH=str(ROOT)+':'+str(Path.cwd())+':'+os.environ.get('SOLARLAB_PLUGIN_PATH',''))
        if a.device=='cpu':env['CUDA_VISIBLE_DEVICES']=''
        self.p=subprocess.Popen([interpreter,'-u','-m','twin.plugin_worker',a.model,json.dumps(config)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,env=env,start_new_session=True)
        try:self.read(max(12,self.timeout))
        except Exception as e:self.disable(e)
    def disable(self,e):
        self.error=repr(e);self.close()
    def close(self):
        if self.p is not None:
            if self.p.poll() is None:os.killpg(self.p.pid,signal.SIGKILL)
            self.p.wait();self.p.stdin.close();self.p.stdout.close();self.p=None
    def read(self,timeout):
        if not select.select([self.p.stdout],[],[],timeout)[0]:raise TimeoutError('model exceeded deadline')
        line=self.p.stdout.readline(1<<20)
        if not line:raise RuntimeError('model process exited')
        return json.loads(line)
    def call(self,o):
        if self.error:return dict(error=self.error,latency_ms=0.)
        t=time.monotonic()
        try:
            pickle.dump(o,self.p.stdin,protocol=4);self.p.stdin.flush()
            resp=self.read(self.timeout)
            if o is not None and 'error' not in resp:
                pred=resp['output'];kind=pred['type']
                if kind not in ('pose','row','sr','boxes','ir'):raise ValueError('invalid prediction type')
                if kind=='pose' and (len(pred['xyz'])!=3 or not all(math.isfinite(v) for v in pred['xyz'])):raise ValueError('invalid pose')
                if kind=='sr' and not math.isfinite(pred['value']):raise ValueError('invalid SR')
        except Exception as e:
            self.disable(e);resp=dict(error=self.error)
        resp['latency_ms']=(time.monotonic()-t)*1000
        return resp
class Live:
    def __init__(self,a,bridge=None):
        self.plugin=Plugin(a);self.node=Stage('solarlab_model');self.cache={}
        self.topic='model/'+self.plugin.name+'/predictions'
        self.subs=[self.node.create_subscription(t,topic(k),lambda m,k=k:self.receive(k,m),SENSOR) for k,t in ALLOWED.items()]
        self.bridge=bridge
        if bridge:
            for k,t in ALLOWED.items():bridge.node.pubs[k]=bridge.node.create_publisher(t,topic(k),SENSOR)
            time.sleep(.4)
    def receive(self,k,m):
        stamp=m.header.stamp;ns=stamp.sec*10**9+stamp.nanosec
        self.cache.setdefault(ns,{})[k]=m
        while len(self.cache)>12:del self.cache[min(self.cache)]
    def emit(self,ns):
        resp=self.plugin.call(observation(self.cache.pop(ns),ns))
        msg=String(data=json.dumps(dict(sim_ns=ns,**resp)))
        self.node.send(self.topic,msg)
        return msg
    def predict(self,messages,ns,tmp):
        required=set(ALLOWED).intersection(messages)
        end=time.monotonic()+1.
        while time.monotonic()<end and not required.issubset(self.cache.get(ns,{})):rclpy.spin_once(self.node,timeout_sec=.02)
        if self.node.active() and required.issubset(self.cache.get(ns,{})):msg=self.emit(ns)
        else:
            self.bridge.model_drops+=1
            msg=String(data=json.dumps(dict(sim_ns=ns,error='paused or incomplete ROS sample')))
        messages[self.topic]=msg
        with (tmp/'predictions.jsonl').open('a') as f:print(msg.data,file=f)
    def close(self):self.plugin.close();self.node.destroy_node()
def evaluate(a):
    meta=check(a.data);plugin=Plugin(a);count=failed=0;err=0.;latency=0.;scored=0
    target=Path(tempfile.mkdtemp(prefix='eval-',dir=a.data.parent))
    try:
        if 'exp' in meta and (a.data/'bag').is_dir():
            from .bench import score
            from .run import write,manifest,commit,sha
            result=score(a.data,plugin,meta['exp'],target,a.mono)
            write(target/'score.json',result)
            manifest(target,dict(model=a.model,commit=commit(),source=sha(a.data/'manifest.json')))
            print(json.dumps(dict(path=str(target),**result)))
            return
        with (target/'predictions.jsonl').open('w') as f:
            for ch in (chunks(a.data) or [a.data]):
                check(ch)
                for ns,m in groups(ch,topics=_EVAL_TOPICS):
                    if topic('environment') not in m:continue
                    resp=plugin.call(bag_observation(m,ns))
                    count+=1;failed+=int('error' in resp);latency+=resp['latency_ms']
                    print(json.dumps(dict(sim_ns=ns,**resp)),file=f)
                    if resp.get('output',{}).get('type')=='sr':
                        err+=abs(m[topic('environment')][0].sr[1]-resp['output']['value']);scored+=1
        if not count:raise ValueError('No timestamped environment observations in the recording')
        print(json.dumps(dict(path=str(target),frames=count,failed=failed,mean_ms=latency/count,mae_pp=100*err/scored if scored else None)))
    finally:plugin.close()
