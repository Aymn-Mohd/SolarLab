"""Interleaved ROS samples, independently scheduled on the simulation clock."""
from .bridge import Imu,Time,Clock,Header
import numpy as np
import json,time
def contract(rate,period):
    streams={}
    for key in ('rgb depth instance semantic thermal camera_info thermal_info lidar scan /tf /tf_static gt/odom environment').split():
        streams[key]=dict(hz=rate,source='analytic')
    for k,hz in [('wheel',10),('joint_states',10),('gnss',1),('imu',100),('/clock',100),('electrical',1/period)]:
        streams[k]=dict(hz=hz,source='analytic')
    return streams

def interleave(i,rate,ns,seed,w,bridge,fw,r):
    if not i:return
    n=100//rate
    rng=np.random.default_rng([seed,910,i])
    for j in range(1,n):
        t=ns-(n-j)*10000000
        stamp=Time(sec=t//10**9,nanosec=t%10**9)
        m=Imu(header=Header(stamp=stamp,frame_id='imu_link'))
        m.orientation_covariance[0]=-1.
        m.angular_velocity_covariance[8]=.000016
        v=rng.normal(0,.004,6);v[2]+=9.81
        if 'pitch' in r:
            b,g=r['pitch'],r['roll']
            v[:3]+=9.81*np.array([np.sin(b),np.cos(b)*np.sin(g),np.cos(b)*np.cos(g)-1])
        m.linear_acceleration.x,m.linear_acceleration.y,m.linear_acceleration.z,m.angular_velocity.x,m.angular_velocity.y,m.angular_velocity.z=v.tolist()
        sub={'/clock':Clock(clock=stamp),'imu':m}
        bridge.publish(sub)
        print(json.dumps(dict(sim_ns=t,imu=v.tolist(),cdr=w.write(sub,t))),file=fw.frames)
