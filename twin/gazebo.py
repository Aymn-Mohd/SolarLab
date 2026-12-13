"""Capture noise-free CPU ray scans once per geometry. Reuse for paired noise sweeps."""
import os,signal,subprocess,time,math
from pathlib import Path
import numpy as np,rclpy
from gazebo_msgs.srv import SetEntityState
from sensor_msgs.msg import PointCloud2
from rclpy.qos import qos_profile_sensor_data
from .bench import GEOMETRY,PITCH
from .bridge import Stage
out=Path('data/v5/gazebo-sync');out.mkdir(parents=True,exist_ok=True)
shard=int(os.getenv('GZ_SHARD','-1'))
world_path=out/f'farm-{shard}.world'
def world():
    text=['''<sdf version="1.6"><world name="lab"><gravity>0 0 0</gravity>
    <physics type="ode"><max_step_size>0.005</max_step_size><real_time_update_rate>200</real_time_update_rate></physics>
    <plugin name="world_state" filename="libgazebo_ros_state.so"><ros><namespace>/gazebo</namespace></ros></plugin>
    <model name="laser"><allow_auto_disable>false</allow_auto_disable><pose>0 3 .65 0 0 0</pose><link name="sensor">
    <sensor name="lidar" type="ray"><always_on>true</always_on><update_rate>40</update_rate>
    <ray><scan><horizontal><samples>360</samples><resolution>1</resolution><min_angle>-3.14159265</min_angle><max_angle>3.12413936</max_angle></horizontal>
    <vertical><samples>12</samples><resolution>1</resolution><min_angle>-.21</min_angle><max_angle>.55</max_angle></vertical></scan>
    <range><min>0.1</min><max>35</max><resolution>0.001</resolution></range></ray>
    <plugin name="ray" filename="libgazebo_ros_ray_sensor.so"><ros><remapping>~/out:=/scan3d</remapping></ros>
    <output_type>sensor_msgs/PointCloud2</output_type><frame_name>lidar_link</frame_name></plugin></sensor>
    </link></model><model name="tables"><static>true</static><link name="farm">''']
    def add(x,y,z,w,l,h,tilt=0.):
        text.append(f'<collision name="c{len(text)}"><pose>{x} {y} {z} {tilt} 0 0</pose><geometry><box><size>{w} {l} {h}</size></box></geometry></collision>')
    runs=[]
    for seed in (100,101):
        for pitch in PITCH:
            for name,(w,l) in GEOMETRY.items():
                index=(seed-100)*15+PITCH.index(pitch)*3+list(GEOMETRY).index(name)
                if shard>=0 and index//5!=shard:continue
                origin=index*100.
                runs.append((seed,pitch,name,origin))
                add(origin+10,25,-.05,90,130,.1)
                a=math.radians(25);z=.6+.5*l*math.sin(a)
                rng=np.random.default_rng(seed)
                for row in range(6):
                    add(origin+6*(w+.02),row*pitch,z,12*(w+.02)-.02,l,.03,a)
                    for j in range(12):
                        add(origin+(j+.5)*(w+.02)+rng.uniform(-.01,.01),row*pitch,z/2,.1,.1,z)
    text.append('</link></model></world></sdf>')
    world_path.write_text(''.join(text));return runs
def main():
    runs=world();rclpy.init();node=Stage('solarlab_gazebo_ray')
    client=node.create_client(SetEntityState,'/gazebo/set_entity_state')
    frames=[]
    def recv(msg):
        if msg.width*msg.height>100 and len(msg.data)>=msg.row_step*msg.height:
            frames.append(msg);del frames[:-3]
    sub=node.create_subscription(PointCloud2,'/scan3d',recv,qos_profile_sensor_data)
    server=subprocess.Popen(['gzserver','--verbose','-s','libgazebo_ros_init.so',str(world_path.resolve())],start_new_session=True)
    try:
        if not client.wait_for_service(timeout_sec=25):raise RuntimeError('Gazebo state service missing')
        for seed,pitch,name,origin in runs:
            path=out/f'{seed}-{pitch}-{name}.npz'
            if path.exists():continue
            data={}
            for i in range(40):
                req=SetEntityState.Request();req.state.name='laser';req.state.reference_frame='world'
                pos=req.state.pose.position;pos.x=origin+1+.25*i;pos.y=pitch/2;pos.z=.65;req.state.pose.orientation.w=1.
                future=client.call_async(req)
                rclpy.spin_until_future_complete(node,future,timeout_sec=2)
                assert future.done() and future.result().success
                frames.clear();until=node.get_clock().now().nanoseconds+50000000;deadline=time.monotonic()+3
                while len(frames)<3 or frames[-1].header.stamp.sec*10**9+frames[-1].header.stamp.nanosec<until:
                    rclpy.spin_once(node,timeout_sec=.1)
                    if time.monotonic()>deadline:raise RuntimeError('scan timeout')
                msg=frames[-1]
                offsets={f.name:f.offset for f in msg.fields}
                a=np.stack([np.ndarray((msg.width*msg.height,),dtype='<f4',buffer=msg.data,offset=offsets[k],strides=(msg.point_step,)) for k in ['x','y','z','intensity']],1)
                a=a[np.isfinite(a).all(1)]
                assert len(a)>100
                data[str(i)]=a
            print('distinct scans',len({v.tobytes() for v in data.values()}),seed,pitch,name,flush=True)
            assert len({v.tobytes() for v in data.values()})==40
            temp=path.with_suffix('.tmp.npz');np.savez_compressed(temp,**data);temp.rename(path)
            print(path,len(a),flush=True)
    finally:
        if server.poll() is None:
            os.killpg(server.pid,signal.SIGINT)
            try:server.wait(timeout=6)
            except subprocess.TimeoutExpired:os.killpg(server.pid,signal.SIGKILL);server.wait()
        node.destroy_node();rclpy.shutdown()
if __name__=='__main__':main()
