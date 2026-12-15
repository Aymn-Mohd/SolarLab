from .run import *
from .bridge import topic,cls
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer

def groups(ch,topics=None):
    last=None;messages={}
    for key,m,ns,raw in readbag(ch/'bag',topics=topics):
        if ns!=last:
            if messages:yield last,messages
            last=ns;messages={}
        if key in messages:raise ValueError('duplicate topic')
        messages[key]=(m,raw)
    if messages:yield last,messages

def audit(a):
    dest=a.data
    expected=check(dest);first=expected.get('first',0);count=first;total=0;prev=-1;digest=hashlib.sha256()
    for ch in (chunks(dest) or [dest]):
        io=check(ch).get('recording',{})
        loose=io.get('loose',True)
        seen_static=False
        with (ch/'electrical.csv').open() as f, (ch/'frames.jsonl').open() as jf:
            electrical=csv.DictReader(f)
            records=map(json.loads,jf)
            for rec,(ns,messages) in zip(records,groups(ch),strict=True):
                assert ns==rec['sim_ns'] and ns>prev and rec.get('frame',count)==count
                prev=ns
                if io.get('static_once') and 'frame' in rec:
                    assert ('/tf_static' in messages)==(not seen_static)
                    seen_static=True
                assert set(messages)==set(rec['cdr'])
                for name,(m,raw) in messages.items():
                    assert (hashlib.sha256(raw).hexdigest() if io.get('hashes',True) else None)==rec['cdr'][name]
                    digest.update(raw);total+=1
                    if hasattr(m,'header'):stamp=m.header.stamp
                    elif name=='/clock':stamp=m.clock
                    else:stamp=m.transforms[0].header.stamp if hasattr(m,'transforms') else None
                    if stamp:assert stamp.sec*10**9+stamp.nanosec==ns
                    k=name.split('/')[-1]
                    if loose and k in ('rgb','depth','semantic','instance','thermal'):
                        v=cv2.imread(str(ch/k/(rec['tag']+'.png')),-1)
                        if k=='rgb':v=v[:,:,::-1]
                        assert v.tobytes()==bytes(m.data)
                    if loose and k=='lidar':assert bytes(m.data)==(ch/'velodyne'/('%08d.bin'%count)).read_bytes()
                    if k=='electrical':
                        for j,channel in enumerate(m.channel):
                            row=next(electrical)
                            assert int(row['frame'])==count and row['channel']==channel and int(row['sim_ns'])==ns
                            for col in ['volts','amps','watts','irradiance_wm2','temperature_c']:
                                assert np.float32(row[dict(irradiance_wm2='poa_wm2',temperature_c='cell_c').get(col,col)])==getattr(m,col)[j]
                    if name=='/solarlab/gt/odom':assert m.pose.pose.position.x==rec['gt']['x']
                if 'frame' in rec:count+=1
                else:
                    imu=messages['/solarlab/imu'][0]
                    assert rec['imu']==[getattr(v,k) for v in (imu.linear_acceleration,imu.angular_velocity) for k in 'xyz']
            assert next(electrical,None) is None
    count-=first
    assert count==(expected['frames'] if 'frames' in expected else expected['last']-first+1)
    print(json.dumps(dict(frames=count,messages=total,sha256=digest.hexdigest(),status='PASS')))
def replay(a):
    if a.speed<=0:raise ValueError('speed')
    rclpy.init();node=Stage('solarlab_replay')
    start=None;n=0;digest=hashlib.sha256()
    try:
        for path in ([ch/'bag' for ch in chunks(a.bag)] or [a.bag/'bag' if (a.bag/'bag').is_dir() else a.bag]):
            for topic_,m,ns,raw in readbag(path):
                if start is None:
                    start=ns
                    from rosidl_runtime_py.utilities import get_message
                    import rosbag2_py as bag
                    from .bridge import STATIC,SENSORS,SENSOR
                    b=bag.SequentialReader();b.open(bag.StorageOptions(uri=str(path),storage_id='mcap'),bag.ConverterOptions('cdr','cdr'))
                    for info in b.get_all_topics_and_types():
                        k=info.name
                        node.pubs[k]=node.create_publisher(get_message(info.type),k,STATIC if k=='/tf_static' else SENSOR if k.removeprefix('/solarlab/') in SENSORS else 10)
                    del b
                    if not a.fast_discovery or any(p.get_subscription_count() for p in node.pubs.values()):time.sleep(.75)
                    t0=time.monotonic()
                delay=(ns-start)/1e9/a.speed-(time.monotonic()-t0)
                if delay>0:time.sleep(delay)
                node.send(topic_,m);digest.update(raw);n+=1
                if topic_=='/clock':rclpy.spin_once(node,timeout_sec=0)
        time.sleep(.15);print(json.dumps(dict(messages=n,sha256=digest.hexdigest())))
    finally:node.destroy_node();rclpy.shutdown()
def monitor(a):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path=='/':file=ROOT/'studio/dist/Twin.html';content='text/html'
            elif self.path=='/latest.json':file=a.data/'latest.json';content='application/json'
            else:return self.send_error(404)
            if not file.exists():return self.send_error(503)
            buf=file.read_bytes();self.send_response(200);self.send_header('Content-Type',content);self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(buf)
        def log_message(self,*args):pass
    ThreadingHTTPServer(('127.0.0.1',8765),Handler).serve_forever()
