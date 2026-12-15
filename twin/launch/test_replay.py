import unittest,time,os
from pathlib import Path
import launch,launch_testing,launch_testing.actions
from launch.actions import ExecuteProcess,TimerAction
import rclpy,message_filters
from twin.bridge import SENSOR,STATIC,Image,TFMessage,Clock,Stage,topic,cls,readbag,SENSORS
from twin.run import chunks,ROOT
from twin.launching import robot
from std_msgs.msg import String
bag=Path(os.environ['TEST_RECORD']).resolve()
def generate_test_description():
    model=ExecuteProcess(cmd=['python3','-m','twin.model_node','--model','twin.examples:Ratio'],output='screen')
    args=['twin','--hours','.001','--period','.2','--speed','2','--chunk','8','--seed','100','--out',os.environ['LIVE_OUT']] if 'LIVE_OUT' in os.environ else ['replay',str(bag),'--speed','2']
    replay=ExecuteProcess(cmd=[str(ROOT/'bin/solarlab'),*args],output='screen')
    return launch.LaunchDescription([robot(),model,TimerAction(period=2.,actions=[replay]),launch_testing.actions.ReadyToTest()]), {"replay":replay}
def ns(t):return t.sec*10**9+t.nanosec
class Replay(unittest.TestCase):
    def test_topics(self,proc_info,replay):
        rclpy.init();node=Stage('audit_listener')
        try:
            expected=[];types={};seen={};synced=[];edges=set();pred=[]
            for ch in chunks(bag):
                for name,m,t,_ in readbag(ch/'bag'):
                    types[name]=type(m)
                    if name=='/clock':expected.append(t)
            def record(name,m):
                if hasattr(m,'transforms'):
                    edges.update((tr.header.frame_id,tr.child_frame_id) for tr in m.transforms)
                    stamp=m.transforms[0].header.stamp
                elif name=='/clock':stamp=m.clock
                else:stamp=m.header.stamp
                seen.setdefault(name,[]).append(ns(stamp))
            for k,v in types.items():
                node.create_subscription(v,k,lambda m,k=k:record(k,m),STATIC if k=='/tf_static' else SENSOR if k.removeprefix('/solarlab/') in SENSORS else 10)
            node.create_subscription(String,'/solarlab/model/Ratio/predictions',lambda m:pred.append(m.data),10)
            streams=[message_filters.Subscriber(node,Image,topic(k),qos_profile=SENSOR) for k in ('rgb','depth','instance')]
            sync=message_filters.ApproximateTimeSynchronizer(streams,10,.01)
            sync.registerCallback(lambda *ms:synced.append([ns(m.header.stamp) for m in ms]))
            end=time.monotonic()+12
            while time.monotonic()<end:
                rclpy.spin_once(node,timeout_sec=.05)
                if len(pred)==len(expected) and len(synced)==len(expected) and all(len(seen.get(k,[]))>=len(expected) for k in types):break
            self.assertTrue(node.get_parameter('use_sim_time').value)
            self.assertEqual(synced,[[t]*3 for t in expected])
            for k in types:
                if k=='/tf':self.assertTrue(set(expected)<=set(seen[k]))
                elif k=='/tf_static':self.assertIn(expected[-1],seen[k])
                else:self.assertEqual(seen.get(k),expected,k)
            self.assertTrue(all(b-a==200000000 for a,b in zip(expected,expected[1:])))
            self.assertTrue({('map','odom'),('odom','base_link'),('map','gt_base')}|{('base_link',k+'_link') for k in ['lidar','imu','thermal','camera','gnss']}|{('base_link','wheel_link_'+str(i)) for i in range(4)}<=edges,edges)
            self.assertEqual(len(expected),len(pred))
            proc_info.assertWaitForShutdown(process=replay,timeout=5)
            self.assertEqual(proc_info[replay].returncode,0)
            print('PASS',len(types),'typed topics',len(expected),'timestamps',len(edges),'tf edges',len(pred),'predictions')
        finally:node.destroy_node();rclpy.shutdown()
