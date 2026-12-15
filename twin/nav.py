"""Closed-loop Nav2 pilot. Odometry and noisy ENU fixes are separate from truth."""
import math,time,json,sys
from pathlib import Path
from .bridge import *
from .sensors import lidar
from .bench import layout_for
from nav_msgs.msg import Path as Route,OccupancyGrid
from geometry_msgs.msg import PoseStamped,Twist
from nav2_msgs.action import FollowPath
from rclpy.action import ActionClient
from rclpy.executors import SingleThreadedExecutor

def tum(file,msg):
    t=msg.header.stamp;p=msg.pose.pose;v=p.position;q=p.orientation
    print(f'{t.sec}.{t.nanosec:09d}',v.x,v.y,v.z,q.x,q.y,q.z,q.w,file=file,flush=True)
def enu(gps):
    if gps.status.status<0:return
    msg=Odometry(header=Header(stamp=gps.header.stamp,frame_id='odom'),child_frame_id='base_link')
    pos=msg.pose.pose.position
    pos.x=(gps.longitude-55.3)*111320*math.cos(math.radians(25.2))
    pos.y=(gps.latitude-25.2)*111320
    msg.pose.covariance[0]=msg.pose.covariance[7]=.09
    return msg
def main():
    path=Path(sys.argv[1]);path.mkdir(exist_ok=False,parents=True)
    rclpy.init();node=Stage('mission');ex=SingleThreadedExecutor();ex.add_node(node)
    rng=np.random.default_rng(100)
    c=dict(tilt=25,width=1.134,length=2.278,pitch=5,rows=3,columns=4);l=layout_for(c)
    waypoints=[(-1.,2.5),(l['span']+2,2.5),(l['span']+2,7.5),(-1.,7.5)]
    x,y=waypoints[0];yaw=0.;cmd=Twist()
    stats=dict(failures=0,recoveries=0,wrong_entries=0,costmaps=0,occupied=0,commands=0,goals=0)
    def control(m):
        nonlocal cmd
        cmd=m;stats['commands']+=1
    def cost(m):
        stats['costmaps']+=1;stats['occupied']=max(stats['occupied'],sum(v>=90 for v in m.data))
    files={k:(path/(k+'.tum')).open('w') for k in ('gt','wheel','ekf')}
    node.create_subscription(Twist,'/cmd_vel',control,10)
    node.create_subscription(OccupancyGrid,'/local_costmap/costmap',cost,10)
    node.create_subscription(Odometry,'/odometry/filtered',lambda m:tum(files['ekf'],m),10)
    client=ActionClient(node,FollowPath,'follow_path')
    result=goal=None;leg=0;last_wrong=False;energy=0;start=time.monotonic()
    for i in range(1600):
        dt=.05
        v=cmd.linear.x;omega=cmd.angular.z
        x+=v*math.cos(yaw)*dt;y+=v*math.sin(yaw)*dt;yaw+=omega*dt
        energy+=(25+60*int(abs(v)+abs(omega)>.01))*dt/3600
        stamp=Time(sec=1802678400+i//20,nanosec=(i%20)*50000000)
        node.send('/clock',Clock(clock=stamp))
        ox=x*1.002;oy=y*.999
        node.send('/tf',TFMessage(transforms=[tf(stamp,'map','odom'),tf(stamp,'odom','base_link',ox,oy,0,yaw),tf(stamp,'map','gt_base',x,y,0,yaw)]))
        if i%10==0:node.send('/tf_static',TFMessage(transforms=[tf(stamp,'base_link',k,*xyz) for k,xyz in MOUNTS.items()]))
        h=Header(stamp=stamp,frame_id='odom')
        od=Odometry(header=h,child_frame_id='base_link');od.pose.pose.position.x=ox;od.pose.pose.position.y=oy
        rot(od.pose.pose.orientation,yaw);od.twist.twist.linear.x=v;od.twist.twist.angular.z=omega
        od.pose.covariance[0]=od.pose.covariance[7]=.0025;od.pose.covariance[35]=.0001
        node.send('wheel',od);tum(files['wheel'],od)
        od.pose.pose.position.x=x;od.pose.pose.position.y=y;od.header.frame_id='map';od.child_frame_id='gt_base'
        node.send('gt/odom',od);tum(files['gt'],od)
        imu=Imu(header=Header(stamp=stamp,frame_id='imu_link'));imu.angular_velocity.z=omega+rng.normal(0,.002)
        imu.angular_velocity_covariance[8]=.000004;imu.orientation_covariance[0]=-1.;node.send('imu',imu)
        if i%10==0:
            gps=NavSatFix(header=Header(stamp=stamp,frame_id='gnss_link'),latitude=25.2+(y+rng.normal(0,.3))/111320,longitude=55.3+(x+rng.normal(0,.3))/(111320*math.cos(math.radians(25.2))))
            node.send('gnss',gps);node.send('fix_enu',enu(gps))
        if i%2==0:
            _,ranges=lidar(dict(x=x,y=y,yaw=yaw),c,l,.01,rng)
            scan=LaserScan(header=Header(stamp=stamp,frame_id='lidar_link'),angle_max=math.radians(359),angle_increment=math.pi/180,range_min=.05,range_max=35.)
            scan.ranges=ranges.tolist();node.send('scan',scan)
        if i>=60 and goal is None and client.server_is_ready():
            a,b=waypoints[leg:leg+2];heading=math.atan2(b[1]-a[1],b[0]-a[0])
            plan=Route(header=Header(stamp=stamp,frame_id='odom'))
            for f in np.linspace(0,1,60):
                p=PoseStamped(header=plan.header);p.pose.position.x=a[0]+f*(b[0]-a[0]);p.pose.position.y=a[1]+f*(b[1]-a[1])
                rot(p.pose.orientation,heading);plan.poses.append(p)
            goal=client.send_goal_async(FollowPath.Goal(path=plan,controller_id='FollowPath',goal_checker_id='goal_checker'))
        if goal and goal.done() and result is None:
            if not goal.result().accepted:stats['failures']+=1;break
            result=goal.result().get_result_async()
        if result and result.done():
            print('leg',leg,'status',result.result().status,x,y,flush=True)
            if result.result().status!=4:
                stats['failures']+=1
                if stats['recoveries']>=1:break
                stats['recoveries']+=1
            else:leg+=1;stats['goals']+=1
            result=goal=None
            if leg==3:break
        wrong=0<x<l['span'] and ((leg==0 and y>5) or (leg==2 and y<5))
        stats['wrong_entries']+=int(wrong and not last_wrong);last_wrong=wrong
        end=start+(i+1)*.025
        while time.monotonic()<end:ex.spin_once(timeout_sec=max(0,end-time.monotonic()))
        if i==500 and stats['commands']==0:break
    stats.update(x=x,y=y,seconds=i*dt,wh=energy)
    print(stats,flush=True);(path/'nav.json').write_text(json.dumps(stats))
    node.destroy_node();rclpy.shutdown()
    assert leg==3 and stats['occupied']>0 and files['ekf'].tell()>0
if __name__=='__main__':main()
