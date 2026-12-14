"""Shared timed analytic scans. One MCAP recording per dev condition. No estimator can read the truth through ROS."""
import sys,time,json,hashlib,os
from pathlib import Path
import numpy as np,rclpy
from twin.bridge import Imu,Header,PointCloud2,PointField,Odometry,Writer,readbag
from v6.lio import motion,stamp
from twin.bench import GEOMETRY
from twin.metrics import trajectory
seed,pitch,name,noise,terrain=sys.argv[1:6]
folder=Path('data/v7/lidar')/('-'.join(sys.argv[1:6]))
seed=int(seed);pitch=float(pitch);noise=float(noise)
assert seed in [100,101] and terrain in ['flat','rolling']
width,length=GEOMETRY[name]
poles=(np.arange(12)+.5)*(width+.02)+np.random.default_rng(seed).uniform(-.01,.01,(6,12))
rng=np.random.default_rng([seed,762])
def ground(x):return .16*np.sin(.9*x+seed*.73)+.025*np.cos(2*x) if terrain=='rolling' else np.zeros_like(x)
def body(t,h):
 x=motion(t)
 a=np.arctan((ground(x+.22)-ground(x-.22))/.44)
 return x-h*np.sin(a),(ground(x+.22)+ground(x-.22))*.5+h*np.cos(a),a
def truth(t):
 x,z,a=body(t,.2)
 return [t,x,pitch/2,z,0.,-np.sin(a/2),0.,np.cos(a/2)]
def imu(t):
 m=Imu(header=Header(stamp=stamp(t),frame_id='imu_link'))
 x,z,a=body(t,.2)
 h=.0025
 left=body(t-h,.2);right=body(t+h,.2)
 ax=(left[0]+right[0]-2*x)/h**2
 az=(left[1]+right[1]-2*z)/h**2+9.81
 v=rng.normal(0,.001,6)
 v[0]+=ax*np.cos(a)+az*np.sin(a)
 v[2]+=az*np.cos(a)-ax*np.sin(a)
 v[4]-=(right[2]-left[2])/(2*h)
 m.linear_acceleration.x,m.linear_acceleration.y,m.linear_acceleration.z,m.angular_velocity.x,m.angular_velocity.y,m.angular_velocity.z=v.tolist()
 return m
def cloud(t):
 a=np.arange(360)*np.pi/180;dt=np.arange(360)/3600.
 x,z,b=body(t+dt,.65)
 X,Y=np.cos(a),np.sin(a);Z=np.tan(np.linspace(-.21,.55,12))[:,None]
 dx=X*np.cos(b)-Z*np.sin(b);dy=Y;dz=X*np.sin(b)+Z*np.cos(b)
 if terrain=='flat':D=np.broadcast_to(np.where(Z<0,-.65/Z,50.),dx.shape).copy()
 else:
  D=np.full(dx.shape,50.)
  for end in np.arange(.25,35.01,.25):
   m=(D==50)&(z+dz*end<=ground(x+dx*end))
   D[m]=end
  lo=D-.25;hi=D.copy()
  for _ in range(10):
   mid=(hi+lo)*.5;m=z+dz*mid<=ground(x+dx*mid)
   hi=np.where(m,mid,hi);lo=np.where(m,lo,mid)
  D=hi
 tilt=np.deg2rad(25);top=.6+.5*length*np.sin(tilt)
 for j in range(6):
  y=(j-.5)*pitch
  p=(top-z-y*np.tan(tilt))/(dz-dy*np.tan(tilt)+1e-12)
  valid=(p>.1)&(np.abs(dy*p-y)<length*.5*np.cos(tilt))&(x+dx*p>=0)&(x+dx*p<=12*(width+.02)-.02)
  D=np.minimum(D,np.where(valid,p,50.))
  near=y/(dy+1e-12);r=.05/np.abs(dy+1e-12)
  for q in poles[j]:
   center=(q-x)/(dx+1e-12);w=.05/np.abs(dx+1e-12)
   entry=np.maximum(center-w,near-r)
   valid=(entry>.1)&(entry<=np.minimum(center+w,near+r))&(z+dz*entry<=top)&(z+dz*entry>=ground(q))
   D=np.minimum(D,np.where(valid,entry,50.))
 ring,col=np.where((D*np.sqrt(1+Z*Z)<35).T)[::-1]
 d=D[ring,col]+rng.normal(0,noise,len(col))
 pts=np.zeros(len(d),dtype=[('x','<f4'),('y','<f4'),('z','<f4'),('intensity','<f4'),('time','<f4'),('ring','<u2'),('pad','<u2')])
 pts['x']=X[col]*d;pts['y']=Y[col]*d;pts['z']=Z[ring,0]*d;pts['intensity']=1;pts['time']=dt[col];pts['ring']=ring
 fields=[PointField(name=k,offset=i*4,datatype=4 if k=='ring' else 7,count=1) for i,k in enumerate(pts.dtype.names[:-1])]
 msg=PointCloud2(header=Header(stamp=stamp(t),frame_id='lidar_link'),fields=fields,height=1,width=len(d),point_step=24,row_step=pts.nbytes,is_dense=True)
 msg.data=pts.tobytes()
 return msg
def capture():
 folder.mkdir(exist_ok=True,parents=True)
 if (folder/'source.json').exists():return
 tmp=folder/f'pending-{os.getpid()}'
 w=Writer(tmp)
 for i in range(6001):
  ns=1802678400000000000+i*5000000
  msgs={'/imu/data':imu(i/200)}
  if i%20==0 and i<6000:msgs['/velodyne_points']=cloud(i/200)
  w.write(msgs,ns)
 w.close();tmp.rename(folder/'bag')
 np.savetxt(folder/'reference.tum',[truth(t/10) for t in range(301)])
 (folder/'source.json').write_text(json.dumps(dict(seed=seed,pitch=pitch,width=pitch-length*np.cos(np.deg2rad(25)),geometry=name,noise=noise,terrain=terrain,source='analytic spinning',lidar_hz=10,imu_hz=200,sha256=hashlib.sha256(next((folder/'bag').glob('*.mcap')).read_bytes()).hexdigest())))
def play():
 rclpy.init();node=rclpy.create_node('sl7_replay')
 pub=node.create_publisher(PointCloud2,'/velodyne_points',20);ins=node.create_publisher(Imu,'/imu/data',100)
 est=[];n=0
 def od(m):
  t=m.header.stamp;p=m.pose.pose.position;q=m.pose.pose.orientation
  est.append([t.sec-1802678400+t.nanosec/1e9,p.x,p.y,p.z,q.x,q.y,q.z,q.w])
 node.create_subscription(Odometry,'/Odometry',od,50)
 start=time.monotonic()
 while not (pub.get_subscription_count() and ins.get_subscription_count()):
  assert time.monotonic()-start<15
  rclpy.spin_once(node,timeout_sec=.1)
 t0=time.monotonic()
 with (folder/'clouds.bin').open('wb') as f:
  for key,m,ns,_ in readbag(folder/'bag'):
   t=(ns-1802678400000000000)/1e9
   time.sleep(max(0.,t0+t/3.-time.monotonic()))
   if key=='/imu/data':ins.publish(m)
   else:
    pub.publish(m);n+=1
    f.write(m.width.to_bytes(4,'little'));f.write(bytes(m.data))
   rclpy.spin_once(node,timeout_sec=0.)
 assert n==300
 for _ in range(60):rclpy.spin_once(node,timeout_sec=.01)
 np.savetxt(folder/'fast.tum',est)
 node.destroy_node();rclpy.shutdown()
 print(folder,'FAST',len(est),flush=True)
if __name__=='__main__':capture();play()
