"""Independent spinning lidar fixture. Synthetic scan start stamps, per-ray offsets in s."""
import numpy as np,time,sys,json,rclpy
from pathlib import Path
from twin.bridge import Imu,Header,Time,PointCloud2,PointField,Odometry,Writer
from twin.metrics import trajectory
def motion(t):
 # 2 s static, 1.025 s acceleration, 23.35 s steady, symmetric stop
 u=np.clip(t-2,0,25.4);b=1.025
 return 1+.4*(np.maximum(u-b/2,0)*0+np.where(u<b,u*u/(2*b),np.where(u>25.4-b,24.375-(25.4-u)**2/(2*b),u-b/2)))
def stamp(t):return Time(sec=1802678400+int(t),nanosec=round((t-int(t))*1e9))
def cloud(t,poles,rng):
 a=np.arange(360)*np.pi/180
 dt=np.arange(360)/7200.
 x=motion(t+dt)
 dx,dy=np.cos(a),np.sin(a)
 z=np.tan(np.linspace(-.21,.55,12))[:,None]
 D=np.broadcast_to(np.where(z<0,-.65/z,50.),(12,360)).copy()
 for j in range(6):
  # Intersect panels (thin planes) and exact square post footprints.
  y=j*6-3
  m=np.tan(np.deg2rad(25))
  p=(.6+1.139*np.sin(np.deg2rad(25))-.65-y*m)/(z-dy*m+1e-12)
  valid=(p>.1)&(np.abs(dy*p-y)<1.139*np.cos(np.deg2rad(25)))&(x+dx*p>=0)&(x+dx*p<=13.828)
  D=np.minimum(D,np.where(valid,p,50.))
  X=(poles[j,:,None]-x)/(dx+1e-12);Y=y/(dy+1e-12)
  ex=.05/np.abs(dx+1e-12);ey=.05/np.abs(dy+1e-12)
  entry=np.maximum(X-ex,Y-ey)
  nearest=np.min(np.where((entry<=np.minimum(X+ex,Y+ey))&(entry>.1),entry,50.),axis=0)
  D=np.minimum(D,np.where((nearest*z>-.65)&(nearest*z<.4315),nearest,50.))
 ring,col=np.where((D*np.sqrt(1+z*z)<35).T)[::-1]
 d=D[ring,col]+rng.normal(0,.02,len(col))
 pts=np.zeros(len(d),dtype=[('x','<f4'),('y','<f4'),('z','<f4'),('intensity','<f4'),('time','<f4'),('ring','<u2'),('pad','<u2')])
 pts['x']=dx[col]*d;pts['y']=dy[col]*d;pts['z']=z[ring,0]*d;pts['intensity']=1;pts['time']=dt[col];pts['ring']=ring
 fields=[PointField(name=k,offset=i*4,datatype=4 if k=='ring' else 7,count=1) for i,k in enumerate(pts.dtype.names[:-1])]
 msg=PointCloud2(header=Header(stamp=stamp(t),frame_id='lidar_link'),fields=fields,height=1,width=len(d),point_step=24,row_step=pts.nbytes,is_dense=True)
 msg.data=pts.tobytes()
 return msg
def main():
 seed=int(sys.argv[1]);assert seed in [100,101]
 folder=Path(sys.argv[2]);folder.mkdir(parents=True)
 poles=(np.arange(12)+.5)*1.154+np.random.default_rng(seed).uniform(-.01,.01,(6,12))
 rng=np.random.default_rng([seed,62])
 rclpy.init();node=rclpy.create_node('lab_lio')
 pub=node.create_publisher(PointCloud2,'/velodyne_points',20);imu=node.create_publisher(Imu,'/imu/data',100)
 est=[]
 def od(m):
  t=m.header.stamp;p=m.pose.pose.position;q=m.pose.pose.orientation
  est.append([t.sec-1802678400+t.nanosec/1e9,p.x,p.y,p.z,q.x,q.y,q.z,q.w])
 node.create_subscription(Odometry,'/Odometry',od,50)
 w=Writer(folder/'bag')
 start=time.monotonic()
 while not (pub.get_subscription_count() and imu.get_subscription_count()):
  assert time.monotonic()-start<15
  rclpy.spin_once(node,timeout_sec=.1)
 origin=time.monotonic()
 for i in range(6000):
  t=i/200
  m=Imu(header=Header(stamp=stamp(t),frame_id='imu_link'))
  acc=.4/1.025*((2<=t<3.025)-(26.375<=t<27.4))
  v=rng.normal(0,.001,6);v[0]+=acc;v[2]+=9.81
  m.linear_acceleration.x,m.linear_acceleration.y,m.linear_acceleration.z,m.angular_velocity.x,m.angular_velocity.y,m.angular_velocity.z=v.tolist()
  imu.publish(m);msgs={'/imu/data':m}
  if i%10==0:
   c=cloud(t,poles,rng);pub.publish(c);msgs['/velodyne_points']=c
  w.write(msgs,1802678400000000000+i*5000000)
  rclpy.spin_once(node,timeout_sec=0.)
  time.sleep(max(0.,origin+t/1.5-time.monotonic()))
 for _ in range(50):rclpy.spin_once(node,timeout_sec=.02)
 w.close()
 gt=np.array([[t,motion(t),3.,0.,0.,0.,0.,1.] for t in np.arange(1,600)/20])
 np.savetxt(folder/'estimated.tum',est);np.savetxt(folder/'reference.tum',gt)
 path=float(np.linalg.norm(np.diff(np.array(est)[:,1:4],axis=0),axis=1).sum()) if est else 0.
 report=dict(**trajectory(gt,est),seed=seed,coverage=len(est)/599,path=path,reference=9.75,source='analytic spinning, 20 Hz + IMU 200 Hz',failed=len(est)<.9*599 or not 4.875<path<14.625)
 print(report,flush=True);(folder/'score.json').write_text(json.dumps(report))
 node.destroy_node();rclpy.shutdown()
if __name__=='__main__':main()
