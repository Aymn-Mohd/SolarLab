"""ROS 2 Humble offline export and serialized replay equivalence."""
import json,sys,math,hashlib,datetime
from pathlib import Path
import numpy as np,rosbag2_py as bag
from PIL import Image as PNG
from geometry_msgs.msg import PoseStamped
from sensor_msgs.msg import Image
from std_msgs.msg import String
from rclpy.serialization import serialize_message,deserialize_message
from builtin_interfaces.msg import Time
folder=Path(sys.argv[1]);uri=sys.argv[2];limit=int(sys.argv[3])
settings=bag.StorageOptions(uri=uri,storage_id='sqlite3')
conv=bag.ConverterOptions('cdr','cdr')
types={'rgb':(Image,'sensor_msgs/msg/Image'),'depth':(Image,'sensor_msgs/msg/Image'),'instance':(Image,'sensor_msgs/msg/Image'),'gt/pose':(PoseStamped,'geometry_msgs/msg/PoseStamped'),'pv':(String,'std_msgs/msg/String')}
a=json.loads((folder/'snapshot.json').read_text())
base=int(datetime.datetime.fromisoformat(a['time']).timestamp())*10**9
def make():
    w=bag.SequentialWriter();w.open(settings,conv)
    for topic,(_,typ) in types.items():w.create_topic(bag.TopicMetadata(name='/solarlab/'+topic,type=typ,serialization_format='cdr'))
    expected=[]
    for meta in sorted(folder.glob('[0-9]*.json'))[:limit]:
        frame=json.loads(meta.read_text());x,y,yaw,corr,t=frame['pose']
        ns=base+round(t*10**9);stamp=Time(sec=ns//10**9,nanosec=ns%10**9)
        p=PoseStamped();p.header.stamp=stamp;p.header.frame_id='map';p.pose.position.x=float(x);p.pose.position.y=float(y)
        p.pose.orientation.z=math.sin(math.radians(yaw)/2);p.pose.orientation.w=math.cos(math.radians(yaw)/2)
        obs=[dict(row=s['row'],meter_w=s['p_meas_w'],poa=s['poa_wm2']) for s in a['states']]
        messages={'gt/pose':p,'pv':String(data=json.dumps(dict(solar_time=a['time'],stamp_ns=ns,rows=obs)))}
        for name,enc,img in [('rgb','rgb8',np.asarray(PNG.open(meta.with_suffix('.png')))),('depth','32FC1',np.load(meta.with_suffix('.depth.npy')).astype('<f4')),('instance','32SC1',np.load(meta.with_suffix('.mask.npy')).astype('<i4'))]:
            m=Image();m.header.frame_id='camera_optical';m.header.stamp=stamp;m.height,m.width=img.shape[:2];m.encoding=enc;m.step=img.nbytes//m.height;m.data=img.tobytes();messages[name]=m
        for name,msg in messages.items():
            raw=serialize_message(msg);w.write('/solarlab/'+name,raw,ns)
            expected.append((name,ns,hashlib.sha256(raw).hexdigest()))
    return expected
expected=make()
r=bag.SequentialReader();r.open(settings,conv);actual=[]
while r.has_next():
    topic,raw,ns=r.read_next();name=topic.removeprefix('/solarlab/')
    msg=deserialize_message(raw,types[name][0])
    if name!='pv':assert msg.header.stamp.sec*10**9+msg.header.stamp.nanosec==ns
    actual.append((name,ns,hashlib.sha256(raw).hexdigest()))
assert expected and actual==expected
print('CDR replay equivalent',len(actual),'messages',len(actual)//5,'poses')
