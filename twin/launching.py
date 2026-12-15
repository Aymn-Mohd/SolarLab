"""YAML-backed ROS launch entrypoints."""
from pathlib import Path
import yaml
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, OpaqueFunction, ExecuteProcess, Shutdown
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from .run import ROOT
def robot():
    return Node(package='robot_state_publisher',executable='robot_state_publisher',parameters=[{'robot_description':(ROOT/'twin/rover.urdf').read_text(),'use_sim_time':True}],remappings=[('joint_states','/solarlab/joint_states'),('/tf_static','/solarlab/urdf_static')])
def description(name):
    def start(context):
        cfg=yaml.safe_load(Path(LaunchConfiguration('config').perform(context)).read_text())
        cmd=['/usr/bin/python3','-m','twin.model_node'] if name=='model' else [str(ROOT/'bin/solarlab')]+(['bench','--exp',name[6:]] if name.startswith('bench_') else ['twin'])
        for k,v in cfg.items():
            if v is not None and v is not False:
                cmd.append('--'+k)
                if v is not True:cmd.append(str(v))
        return ([robot()] if name=='twin' else [])+[ExecuteProcess(cmd=cmd,cwd=str(ROOT),output='screen',on_exit=[Shutdown()])]
    return LaunchDescription([DeclareLaunchArgument('config',default_value=str(ROOT/'twin/config'/(name+'.yaml'))),OpaqueFunction(function=start)])
