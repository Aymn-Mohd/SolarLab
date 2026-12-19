from pathlib import Path
import math,os,time,hashlib,shutil,subprocess
import numpy as np
from maps.ros2_schema import canonical_topic as _canonical_topic, TOPIC_SPECS as _TOPIC_SPECS
import rclpy,rosbag2_py as bag
from rclpy.serialization import serialize_message,deserialize_message
from rclpy.lifecycle import LifecycleNode
from rclpy.parameter import Parameter
from rclpy.qos import qos_profile_sensor_data as SENSOR, QoSProfile, DurabilityPolicy
from sensor_msgs.msg import Image,CameraInfo,PointCloud2,PointField,LaserScan,Imu,NavSatFix,JointState
from nav_msgs.msg import Odometry
from geometry_msgs.msg import TransformStamped
from tf2_msgs.msg import TFMessage
from rosgraph_msgs.msg import Clock
from builtin_interfaces.msg import Time
from std_msgs.msg import Header,String
from solarlab_msgs.msg import Environment,Electrical
import diagnostic_updater
from std_srvs.srv import Trigger
from .sensors import F,W,H

HERE=Path(__file__).parent
STATIC=QoSProfile(depth=1,durability=DurabilityPolicy.TRANSIENT_LOCAL)
SENSORS={'rgb','depth','semantic','instance','thermal','camera_info','thermal_info','lidar','scan','imu','gnss','wheel','joint_states','electrical'}
MOUNTS={'camera_link':(.0,0.,.6),'lidar_link':(0.,0.,.65),'imu_link':(.0,0.,.2),'thermal_link':(.0,0.,.6),'gnss_link':(.0,0.,.65)}
_ENC={'rgb':'rgb8','semantic':'mono8'}
_WHEEL_NAMES=['wheel_0','wheel_1','wheel_2','wheel_3']
_CAM_R=[1.,0.,0.,0.,1.,0.,0.,0.,1.]
_CAM_D=[0.,0.,0.,0.,0.]
_NAN3=[float('nan'),float('nan'),float('nan')]
_POINT_FIELDS=[PointField(name=k,offset=i*4,datatype=7,count=1) for i,k in enumerate(['x','y','z','intensity'])]
_TAN_30_5=math.tan(math.radians(30.5))
_ANGLE_MAX=math.radians(359)
_ANGLE_INC=math.pi/180
_USE_CANONICAL_ROS = os.environ.get('SOLARLAB_ROS_SCHEMA', 'canonical').lower() == 'canonical'
_TWIN_KEY_MAP = {'wheel': 'wheel_odom', 'gt/odom': 'gt_odom'}
def topic(k):
    if k.startswith('/'):return k
    if _USE_CANONICAL_ROS:
        mapped=_TWIN_KEY_MAP.get(k,k)
        if mapped in _TOPIC_SPECS:return _canonical_topic(mapped,legacy=False)
    return '/solarlab/'+k
def cls(m):return type(m).__module__.split('.')[0]+'/msg/'+type(m).__name__
def rot(q,yaw):q.z=math.sin(yaw/2);q.w=math.cos(yaw/2)
def tf(stamp,parent,child,x=0.,y=0.,z=0.,yaw=0.):
    t=TransformStamped(header=Header(stamp=stamp,frame_id=parent),child_frame_id=child)
    v=t.transform.translation;v.x=float(x);v.y=float(y);v.z=float(z)
    rot(t.transform.rotation,yaw)
    return t
def make(ns,s,images,points,scan,obs,label):
    stamp=Time(sec=ns//10**9,nanosec=ns%10**9)
    head=lambda f:Header(stamp=stamp,frame_id=f)
    r=s['rover'];od=obs['odom']
    out={'/clock':Clock(clock=stamp)}
    out['/tf']=TFMessage(transforms=[tf(stamp,'map','odom'),tf(stamp,'odom','base_link',od[0],od[1],0,od[2]),tf(stamp,'map','gt_base',r['x'],r['y'],0,r['yaw'])])
    out['/tf_static']=TFMessage(transforms=[tf(stamp,'base_link',name,*xyz) for name,xyz in MOUNTS.items()])
    for k,frame,v in [('wheel','odom',od),('gt/odom','map',[r['x'],r['y'],r['yaw']])]:
        o=Odometry(header=head(frame),child_frame_id='base_link' if k=='wheel' else 'gt_base')
        o.pose.pose.position.x=float(v[0]);o.pose.pose.position.y=float(v[1]);rot(o.pose.pose.orientation,v[2])
        o.pose.covariance[0]=o.pose.covariance[7]=.0025;o.pose.covariance[35]=.0001
        out[k]=o
    if 'pitch' in r:
        from .terrain import quat
        q=quat(r)
        t=out['/tf'].transforms[2].transform;pose=out['gt/odom'].pose.pose
        t.translation.z=pose.position.z=r['z']
        for rot3 in [t.rotation,pose.orientation]:
            rot3.x,rot3.y,rot3.z,rot3.w=q
    j=JointState(header=head('base_link'),name=_WHEEL_NAMES,position=[r['traveled']/.13]*4)
    out['joint_states']=j
    for k,a in images.items():
        h,w=a.shape[:2]
        enc=_ENC.get(k,'16UC1')
        msg=Image(header=head('thermal_link' if k=='thermal' else 'camera_link'),height=h,width=w,encoding=enc,step=a.nbytes//h)
        msg.data=a.tobytes();out[k]=msg
    for k,frame in [('camera_info','camera_link'),('thermal_info','thermal_link')]:
        img=images['rgb' if k=='camera_info' else 'thermal'];h,w=img.shape[:2]
        f=math.hypot(w,h)/2/_TAN_30_5 if k=='thermal_info' and w==640 else w/2
        m=CameraInfo(header=head(frame),height=h,width=w,distortion_model='plumb_bob')
        m.k=[f,0.,w/2,0.,f,h/2,0.,0.,1.];m.p=[f,0.,w/2,0.,0.,f,h/2,0.,0.,0.,1.,0.]
        m.r=_CAM_R;m.d=_CAM_D;out[k]=m
    m=PointCloud2(header=head('lidar_link'),height=1,width=len(points),fields=_POINT_FIELDS,point_step=16,row_step=points.nbytes,is_dense=True)
    m.data=points.tobytes();out['lidar']=m
    ls=LaserScan(header=head('lidar_link'),angle_min=0.,angle_max=_ANGLE_MAX,angle_increment=_ANGLE_INC,range_min=.05,range_max=35.)
    ls.ranges=scan.tolist();out['scan']=ls
    imu=Imu(header=head('imu_link'));imu.orientation_covariance[0]=-1.
    imu.linear_acceleration.x,imu.linear_acceleration.y,imu.linear_acceleration.z,imu.angular_velocity.x,imu.angular_velocity.y,imu.angular_velocity.z=obs['imu']
    imu.angular_velocity_covariance[8]=.000016;out['imu']=imu
    gps=NavSatFix(header=head('gnss_link'));gps.status.status=0 if obs['gnss'] else -1
    gps.latitude,gps.longitude,gps.altitude=obs['gnss'] or _NAN3
    gps.position_covariance[0]=gps.position_covariance[4]=.09;gps.position_covariance[8]=1.;gps.position_covariance_type=2
    out['gnss']=gps
    m=Electrical(header=head('map'),schema=1)
    for k,col in zip(['channel','volts','amps','watts','irradiance_wm2','temperature_c'],zip(*obs['channels'])):
        setattr(m,k,list(col) if k=='channel' else list(map(float,col)))
    out['electrical']=m
    out['environment']=Environment(header=head('map'),schema=1,elevation_deg=float(s['sun']['elevation']),azimuth_deg=float(s['sun']['azimuth']),cloud=float(s['cloud']),sr=[float(row['sr']) for row in s['rows']],row_id=label['row'],corridor_id=label['corridor'],along_m=float(label['along']),energy_wh=float(s['wh']),battery_wh=float(r['remaining']))
    return out

class Stage(LifecycleNode):
    def __init__(self,name):
        super().__init__(name,parameter_overrides=[Parameter('use_sim_time',value=True)])
        self.pubs={}
        self.trigger_configure();self.trigger_activate()
    def active(self):return self._state_machine.current_state[1]=='active'
    def send(self,k,m):
        if k not in self.pubs:
            q=STATIC if k=='/tf_static' else (10 if _USE_CANONICAL_ROS else (SENSOR if k in SENSORS else 10))
            self.pubs[k]=self.create_publisher(type(m),topic(k),q)
        self.pubs[k].publish(m)

class Bridge:
    def __init__(self,period):
        self.node=Stage('solarlab_twin');self.rec=Stage('solarlab_recorder')
        self.period=period;self.n=0;self.skips=0;self.latency=0;self.gpu='unavailable';self.last=0
        self.reset=False;self.previous_ns=None;self.hz=0.;self.model_drops=0
        self.node.create_service(Trigger,'~/reset',self.request_reset)
        self.diag=diagnostic_updater.Updater(self.node,period=1.0)
        self.diag.setHardwareID('synthetic');self.diag.add('twin',self.status)
    def request_reset(self,req,res):
        self.reset=True
        res.success=True;res.message='Checkpoint and restart in a new sibling directory'
        return res
    def status(self,stat):
        if time.monotonic()-self.last>10:
            self.last=time.monotonic()
            try:self.gpu=subprocess.check_output(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits'],timeout=1,text=True).strip()
            except Exception:pass
        stat.summary(bytes([0]),'sampling')
        for k,v in dict(frames=self.n,source_drops=self.skips,model_drops=self.model_drops,observed_sim_hz=self.hz,sim_hz=1/self.period,latency_ms=self.latency,gpu_mib=self.gpu,disk_bytes=shutil.disk_usage('.').free).items():stat.add(k,str(v))
        return stat
    def pump(self):
        for node in (self.node,self.rec):rclpy.spin_once(node,timeout_sec=0)
    def wait(self,deadline):
        while time.monotonic()<deadline or not (self.node.active() and self.rec.active()):
            self.pump()
            if self.reset:return
            time.sleep(max(.001,min(.05,deadline-time.monotonic())) if self.node.active() and self.rec.active() else .02)
    def publish(self,messages):
        stamp=messages['/clock'].clock
        ns=stamp.sec*10**9+stamp.nanosec
        if self.previous_ns is not None:
            dt=(ns-self.previous_ns)/1e9
            self.skips+=max(0,round(dt/self.period)-1);self.hz=1/dt
        self.previous_ns=ns
        if not self.n:
            for k,m in messages.items():
                if k not in self.node.pubs:
                    q=STATIC if k=='/tf_static' else (10 if _USE_CANONICAL_ROS else (SENSOR if k in SENSORS else 10))
                    self.node.pubs[k]=self.node.create_publisher(type(m),topic(k),q)
            if not getattr(self,"fast_discovery",False) or any(p.get_subscription_count() for p in self.node.pubs.values()):time.sleep(.5)
        for k,m in messages.items():self.node.send(k,m)
        self.pump();self.n+=1
    def close(self):
        self.node.destroy_node();self.rec.destroy_node()
class Writer:
    def __init__(self,path,large=False,hashes=True):
        self.hashes=hashes
        self.w=bag.SequentialWriter()
        self.w.open(bag.StorageOptions(uri=str(path),storage_id='mcap',storage_config_uri=str(HERE/('mcap_large.yaml' if large else 'mcap.yaml'))),bag.ConverterOptions('cdr','cdr'))
        self.names=set()
    def write(self,messages,ns):
        hashes={}
        for k,m in messages.items():
            name=topic(k)
            if name not in self.names:
                self.w.create_topic(bag.TopicMetadata(name=name,type=cls(m),serialization_format='cdr'))
                self.names.add(name)
            data=serialize_message(m)
            self.w.write(name,data,ns);hashes[name]=hashlib.sha256(data).hexdigest() if self.hashes else None
        return hashes
    def close(self):del self.w

def readbag(path,topics=None):
    from rosidl_runtime_py.utilities import get_message
    b=bag.SequentialReader()
    b.open(bag.StorageOptions(uri=str(path),storage_id='mcap'),bag.ConverterOptions('cdr','cdr'))
    want=set(topics) if topics is not None else None
    kinds={m.name:get_message(m.type) for m in b.get_all_topics_and_types() if want is None or m.name in want}
    if want is not None and hasattr(bag,'StorageFilter'):
        b.set_filter(bag.StorageFilter(topics=list(want)))
    for _ in iter(b.has_next,False):
        topic_,data,ns=b.read_next()
        if want is not None and topic_ not in want:continue
        yield topic_,deserialize_message(data,kinds[topic_]),ns,data
