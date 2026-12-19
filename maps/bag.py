"""ROS2 Humble, local-only. Unified ROS 2 topic/TF schema (maps/ros2_schema.py) with optional --legacy mode."""
import argparse,sys,json,hashlib
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from maps.ros2_schema import FRAMES, canonical_topic
from twin.bridge import Writer,readbag,tf,TFMessage,Time,Clock,Image,Header,String,PointCloud2,_POINT_FIELDS,Imu
from sensor_msgs.msg import CameraInfo
def record(src,dst,legacy=False):
    meta=json.loads((src/'summary.json').read_text())
    w=Writer(dst);expected={}
    lidar_frame='lidar' if legacy else FRAMES['lidar']
    cam_frame='inspection_optical' if legacy else FRAMES['camera_optical']
    def tname(k):
        if k=='meters':return '/solarlab/meters'
        return canonical_topic(k,legacy=legacy)
    for i,f in enumerate(meta['history']):
        ns=f['ns'];time=Time(sec=ns//10**9,nanosec=ns%10**9)
        def head(k):return Header(stamp=time,frame_id=k)
        def transform(a,b,t,q):
            msg=tf(time,a,b,*t)
            r=msg.transform.rotation;r.x,r.y,r.z,r.w=map(float,q)
            return msg
        pose=f['estimated_lidar_pose'];B=f['poses']['base'];C=f['poses']['inspection']
        R=Rotation.from_quat(B[3:]).inv()
        Q=R*Rotation.from_quat(C[3:])
        t=R.apply(np.subtract(C[:3],B[:3]))-[0,0,.65]
        transforms=[transform(FRAMES['map'],lidar_frame,pose[:3],pose[3:]),transform(lidar_frame,cam_frame,t,Q.as_quat())]
        with np.load(src/f'{i:03}.npz') as data:
            p=data['lidar'];imu=Imu(header=head(lidar_frame));imu.orientation_covariance[0]=-1.
            imu.linear_acceleration.x,imu.linear_acceleration.y,imu.linear_acceleration.z=map(float,data['imu'][:3])
            imu.angular_velocity.x,imu.angular_velocity.y,imu.angular_velocity.z=map(float,data['imu'][3:])
            msgs={'/clock':Clock(clock=time),'/tf':TFMessage(transforms=transforms),
              tname('lidar'):PointCloud2(header=head(lidar_frame),height=1,width=len(p),fields=_POINT_FIELDS,point_step=16,row_step=16*len(p),data=p.tobytes(),is_dense=True),
              tname('imu'):imu,tname('meters'):String(data=json.dumps(dict(ns=ns,layout=meta['layout'],snapshot=meta['case'],row_dc_w=dict(zip(meta['rows'],data['row_dc'].tolist())),gnss_enu_m=data['gnss_enu'].tolist(),wheel_rad=data['wheel_rad'].tolist()))),
              tname('camera_info'):CameraInfo(header=head(cam_frame),width=160,height=120,k=[80.,0.,79.5,0.,80.,59.5,0.,0.,1.])}
            for k,enc in [('rgb','rgb8'),('depth','16UC1'),('instance','16UC1'),('semantic','mono8'),('thermal','16UC1')]:
                a=data['inspection_'+k];assert a.dtype.itemsize==(2 if enc=='16UC1' else 1)
                msgs[tname(k)]=Image(header=head(cam_frame),height=120,width=160,encoding=enc,step=a.strides[0],data=a.tobytes())
            expected[ns]=w.write(msgs,ns)
    w.close()
    count=0
    for topic,m,ns,raw in readbag(dst):
        assert hashlib.sha256(raw).hexdigest()==expected[ns].pop(topic)
        count+=1
    assert not any(expected.values())
    print(src.name,count,'messages PASS','legacy' if legacy else 'canonical',flush=True)
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('src',type=Path);ap.add_argument('dst',type=Path)
    ap.add_argument('--legacy',action='store_true',help='Use legacy /solarlab/* topics and lidar/inspection_optical frames')
    a=ap.parse_args()
    a.dst.mkdir()
    for name in ['sand','europe','agri']:
        if Path('runs/usage-hold/PAUSED').exists():raise SystemExit(75)
        record(a.src/name,a.dst/name,legacy=a.legacy)
