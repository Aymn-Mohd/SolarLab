"""Shared timed analytic scans. One MCAP recording per dev condition. No estimator can read the truth through ROS."""
import sys,time,json,hashlib,os
from pathlib import Path
import numpy as np,rclpy
from twin.bridge import Imu,Header,PointCloud2,PointField,Odometry,Writer,readbag
from v6.lio import motion,stamp
from v8.farm import Farm
import ctypes as ct
seed=int(sys.argv[1]);terrain=sys.argv[2];noise=.02
assert seed in (100,101) and terrain in ('flat','rolling')
folder=Path(f'data/v85/lidar/{seed}-{terrain}')
farm=Farm(dict(seed=seed,rows=5,columns=12,terrain=terrain,features=dict(markers=True,combiners=True,inverters=True)))
src=Path(f'data/v8/stream-{seed}-5-{terrain}/catalogue.json')
assert json.loads(src.read_text())==json.loads(json.dumps(farm.catalogue))
boxes=[]
for p in farm.catalogue:
 assert p['yaw_deg']==0
 tilt=np.deg2rad(p['tilt_deg'])
 boxes.append([*p['center'],*(np.array(p['size'])/2),np.cos(tilt),np.sin(tilt)])
 for foot in p.get('supports',[]):
  h=foot['length']/2
  boxes.append([*foot['xy'],foot['ground_z']+h,.035,.035,h,1,0])
boxes=np.array(boxes,dtype='d')
grid=np.arange(-16,32.01,.125)
X,Y=np.meshgrid(grid,grid)
field=np.ascontiguousarray(np.broadcast_to(farm.height(X,Y),X.shape),dtype='d')
assert field.shape==(385,385)
fn=ct.CDLL(str(Path(os.environ.get('SPIN_SO','runs/v85/scan.so')).absolute())).scan
arr=np.ctypeslib.ndpointer(dtype='d',flags='C_CONTIGUOUS')
fn.argtypes=[arr,ct.c_int,arr,arr,ct.c_int,arr];fn.restype=None
rng=np.random.default_rng([seed,851])
pitch=6
def ground(x):return farm.height(x,np.asarray(x)*0+3)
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
 rays=np.stack(np.broadcast_arrays(x,3.+x*0,z,dx,dy,dz),axis=-1).copy()
 D=np.empty_like(dx)
 fn(boxes,len(boxes),field,rays,D.size,D)
 ring,col=np.where((D*np.sqrt(1+Z*Z)<15).T)[::-1]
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
  if i%200==0 and Path('runs/usage-hold/PAUSED').exists():raise SystemExit(75)
  ns=1802678400000000000+i*5000000
  msgs={'/imu/data':imu(i/200)}
  if i%20==0 and i<6000:msgs['/velodyne_points']=cloud(i/200)
  w.write(msgs,ns)
 w.close();tmp.rename(folder/'bag')
 np.savetxt(folder/'reference.tum',[truth(t/10) for t in range(301)])
 (folder/'source.json').write_text(json.dumps(dict(seed=seed,pitch=pitch,range_m=15,layout=farm.digest,geometry='v8 catalogue',noise=noise,terrain=terrain,source='analytic spinning',lidar_hz=10,imu_hz=200,sha256=hashlib.sha256(next((folder/'bag').glob('*.mcap')).read_bytes()).hexdigest())))
def play():
 rclpy.init();node=rclpy.create_node('sl85_replay')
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
