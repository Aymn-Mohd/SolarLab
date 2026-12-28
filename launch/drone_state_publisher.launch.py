"""robot_state_publisher for the SolarLab UAV Kestrel 7 drone (ROS 2 Humble).

    ros2 launch launch/drone_state_publisher.launch.py config:=configs/solarlab_drone.yaml robot:=uav_kestrel_7

Publishes /robot_description and the drone URDF's static sensor TF on /tf_static; rotor TF follows /drone/joint_states.
"""
import os
import sys
from pathlib import Path

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, OpaqueFunction
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from maps.config_schema import load_config  # noqa: E402
from maps.ros2_schema import UAV_TOPICS  # noqa: E402


def _nodes(context):
    config = Path(LaunchConfiguration('config').perform(context))
    robot = LaunchConfiguration('robot').perform(context) or None
    cfg = load_config(config if config.is_absolute() else ROOT / config, robot_override=robot)
    urdf = cfg.robot.ros2.urdf_path
    if not urdf.is_file():
        raise FileNotFoundError(f'URDF not found: {urdf}')
    env = {'ROS_DOMAIN_ID': str(cfg.robot.ros2.domain_id), 'ROS_LOCALHOST_ONLY': '1' if cfg.robot.ros2.localhost_only else '0'}
    env = {k: v for k, v in env.items() if k not in os.environ}
    use_sim_time = LaunchConfiguration('use_sim_time').perform(context).lower() in ('1', 'true', 'yes')
    return [Node(
        package='robot_state_publisher',
        executable='robot_state_publisher',
        name='drone_state_publisher',
        output='screen',
        parameters=[{'robot_description': urdf.read_text(), 'use_sim_time': use_sim_time}],
        remappings=[('/joint_states', UAV_TOPICS['joint_states'])],
        additional_env=env,
    )]


def generate_launch_description():
    return LaunchDescription([
        DeclareLaunchArgument('config', default_value='configs/solarlab_drone.yaml', description='SolarLab drone scenario YAML'),
        DeclareLaunchArgument('robot', default_value='uav_kestrel_7', description='UAV profile in configs/robots/'),
        DeclareLaunchArgument('use_sim_time', default_value='true'),
        OpaqueFunction(function=_nodes),
    ])
