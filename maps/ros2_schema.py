"""SolarLab's unified ROS 2 Humble contract: domain, frames, topics, QoS and TF ownership.

Pure Python (no rclpy / Isaac Sim at import time), so maps/live_slam.py, maps/bag.py, twin/bridge.py and tests
can all share it. Canonical topic names are the ones the live Isaac Sim + FAST-LIO2 stack already uses
(maps/live_slam.py, maps/lio.yaml); the digital twin's /solarlab/<key> names stay available as LEGACY_TOPICS.

TF tree (REP-105), one publisher per edge:
    map -> odom -> base_link -> {chassis_link, mast_link, <6 wheels>, imu_link -> lidar_link,
                                 camera_link -> camera_optical, thermal_link, gnss_link}
    map -> camera_init -> body        (FAST-LIO2 odometry frames)
    map -> gt_base                    (ground truth, twin only)
"""
from __future__ import annotations

import math
from typing import NamedTuple

DEFAULT_DOMAIN_ID = 105
WHEELS = ('front_left', 'mid_left', 'rear_left', 'front_right', 'mid_right', 'rear_right')
ROTORS = ('front_left', 'front_right', 'rear_left', 'rear_right')

FRAMES = dict(
    map='map', odom='odom', base_link='base_link', chassis='chassis_link', mast='mast_link',
    imu='imu_link', lidar='lidar_link', camera='camera_link', camera_optical='camera_optical',
    thermal='thermal_link', gnss='gnss_link', camera_init='camera_init', body='body', gt_base='gt_base',
    **{f'{w}_wheel': f'{w}_wheel' for w in WHEELS},
)
WHEEL_JOINTS = tuple(f'{w}_wheel_joint' for w in WHEELS)
UAV_FRAMES = dict(
    map='map', odom='odom', base_link='base_link', chassis='chassis_link', battery='battery_link',
    imu='imu_link', lidar='lidar_link', camera='camera_link', camera_optical='camera_optical',
    altimeter='altimeter_link', downward_cam='downward_cam_link', gnss='gnss_link',
    **{f'{r}_rotor': f'{r}_rotor' for r in ROTORS},
)
ROTOR_JOINTS = tuple(f'{r}_rotor_joint' for r in ROTORS)
# REP-103 optical frame (z forward, x right, y down) relative to camera_link (x forward, z up).
OPTICAL_RPY = (-math.pi / 2, 0.0, -math.pi / 2)

# QoS metadata (rclpy-free). Publishers are RELIABLE: compatible with both reliable and best-effort subscribers,
# and required by FAST-LIO2's default (reliable) lidar/imu subscriptions.
QOS = dict(
    sensor=dict(reliability='reliable', durability='volatile', history='keep_last', depth=10),
    lidar=dict(reliability='reliable', durability='volatile', history='keep_last', depth=20),
    imu=dict(reliability='reliable', durability='volatile', history='keep_last', depth=200),
    tf=dict(reliability='reliable', durability='volatile', history='keep_last', depth=100),
    static=dict(reliability='reliable', durability='transient_local', history='keep_last', depth=1),
    clock=dict(reliability='reliable', durability='volatile', history='keep_last', depth=20),
    command=dict(reliability='reliable', durability='volatile', history='keep_last', depth=10),
)


class Topic(NamedTuple):
    name: str
    msg_type: str
    qos: str
    frame_id: str | None
    owner: str
    legacy: str | None = None


_S = 'isaac_sim'
TOPIC_SPECS = dict(
    clock=Topic('/clock', 'rosgraph_msgs/msg/Clock', 'clock', None, _S, '/clock'),
    tf=Topic('/tf', 'tf2_msgs/msg/TFMessage', 'tf', None, 'multiple', '/tf'),
    tf_static=Topic('/tf_static', 'tf2_msgs/msg/TFMessage', 'static', None, 'robot_state_publisher', '/tf_static'),
    robot_description=Topic('/robot_description', 'std_msgs/msg/String', 'static', None, 'robot_state_publisher'),
    cmd_vel=Topic('/rover/cmd_vel', 'geometry_msgs/msg/Twist', 'command', None, 'operator'),
    joint_states=Topic('/rover/joint_states', 'sensor_msgs/msg/JointState', 'sensor', 'base_link', _S, '/solarlab/joint_states'),
    lidar=Topic('/velodyne_points', 'sensor_msgs/msg/PointCloud2', 'lidar', 'lidar_link', _S, '/solarlab/lidar'),
    scan=Topic('/rover/scan', 'sensor_msgs/msg/LaserScan', 'sensor', 'lidar_link', _S, '/solarlab/scan'),
    imu=Topic('/imu/data', 'sensor_msgs/msg/Imu', 'imu', 'imu_link', _S, '/solarlab/imu'),
    rgb=Topic('/rover/rgb/image_raw', 'sensor_msgs/msg/Image', 'sensor', 'camera_optical', _S, '/solarlab/rgb'),
    depth=Topic('/rover/depth/image_raw', 'sensor_msgs/msg/Image', 'sensor', 'camera_optical', _S, '/solarlab/depth'),
    semantic=Topic('/rover/semantic/image_raw', 'sensor_msgs/msg/Image', 'sensor', 'camera_optical', _S, '/solarlab/semantic'),
    instance=Topic('/rover/instance/image_raw', 'sensor_msgs/msg/Image', 'sensor', 'camera_optical', _S, '/solarlab/instance'),
    camera_info=Topic('/rover/rgb/camera_info', 'sensor_msgs/msg/CameraInfo', 'sensor', 'camera_optical', _S, '/solarlab/camera_info'),
    thermal=Topic('/rover/thermal/image_raw', 'sensor_msgs/msg/Image', 'sensor', 'thermal_link', _S, '/solarlab/thermal'),
    thermal_info=Topic('/rover/thermal/camera_info', 'sensor_msgs/msg/CameraInfo', 'sensor', 'thermal_link', _S, '/solarlab/thermal_info'),
    gnss=Topic('/rover/gnss/fix', 'sensor_msgs/msg/NavSatFix', 'sensor', 'gnss_link', _S, '/solarlab/gnss'),
    odom=Topic('/rover/odom', 'nav_msgs/msg/Odometry', 'sensor', 'odom', _S),
    wheel_odom=Topic('/rover/wheel/odom', 'nav_msgs/msg/Odometry', 'sensor', 'odom', _S, '/solarlab/wheel'),
    gt_odom=Topic('/rover/gt/odom', 'nav_msgs/msg/Odometry', 'sensor', 'map', _S, '/solarlab/gt/odom'),
    gt_path=Topic('/rover/GT_Trajectory', 'nav_msgs/msg/Path', 'sensor', 'camera_init', _S),
    fastlio_odom=Topic('/Odometry', 'nav_msgs/msg/Odometry', 'sensor', 'camera_init', 'fast_lio'),
    cloud_registered=Topic('/cloud_registered', 'sensor_msgs/msg/PointCloud2', 'lidar', 'camera_init', 'fast_lio'),
    fastlio_path=Topic('/path', 'nav_msgs/msg/Path', 'sensor', 'camera_init', 'fast_lio'),
    electrical=Topic('/solarlab/electrical', 'solarlab_msgs/msg/Electrical', 'sensor', 'map', 'twin', '/solarlab/electrical'),
    environment=Topic('/solarlab/environment', 'solarlab_msgs/msg/Environment', 'sensor', 'map', 'twin', '/solarlab/environment'),
)
TOPICS = {k: t.name for k, t in TOPIC_SPECS.items()}
LEGACY_TOPICS = {k: t.legacy for k, t in TOPIC_SPECS.items() if t.legacy}

UAV_TOPIC_SPECS = dict(
    clock=Topic('/clock', 'rosgraph_msgs/msg/Clock', 'clock', None, _S),
    tf=Topic('/tf', 'tf2_msgs/msg/TFMessage', 'tf', None, 'multiple'),
    tf_static=Topic('/tf_static', 'tf2_msgs/msg/TFMessage', 'static', None, 'robot_state_publisher'),
    robot_description=Topic('/robot_description', 'std_msgs/msg/String', 'static', None, 'robot_state_publisher'),
    cmd_vel=Topic('/drone/cmd_vel', 'geometry_msgs/msg/Twist', 'command', None, 'drone'),
    goal_pose=Topic('/drone/goal_pose', 'geometry_msgs/msg/PoseStamped', 'command', None, 'drone'),
    command=Topic('/drone/command', 'std_msgs/msg/String', 'command', None, 'drone'),
    joint_states=Topic('/drone/joint_states', 'sensor_msgs/msg/JointState', 'sensor', 'base_link', _S),
    imu=Topic('/drone/imu/data', 'sensor_msgs/msg/Imu', 'imu', 'imu_link', _S),
    lidar=Topic('/drone/lidar/points', 'sensor_msgs/msg/PointCloud2', 'lidar', 'lidar_link', _S),
    rgb=Topic('/drone/rgb/image_raw', 'sensor_msgs/msg/Image', 'sensor', 'camera_optical', _S),
    depth=Topic('/drone/depth/image_raw', 'sensor_msgs/msg/Image', 'sensor', 'camera_optical', _S),
    camera_info=Topic('/drone/rgb/camera_info', 'sensor_msgs/msg/CameraInfo', 'sensor', 'camera_optical', _S),
    altimeter=Topic('/drone/altimeter/range', 'sensor_msgs/msg/Range', 'sensor', 'altimeter_link', _S),
    gps=Topic('/drone/gps/fix', 'sensor_msgs/msg/NavSatFix', 'sensor', 'gnss_link', _S),
    battery=Topic('/drone/battery', 'sensor_msgs/msg/BatteryState', 'sensor', 'base_link', _S),
    odom=Topic('/drone/odom', 'nav_msgs/msg/Odometry', 'sensor', 'odom', 'drone'),
    path=Topic('/drone/path', 'nav_msgs/msg/Path', 'sensor', 'odom', 'drone'),
    state=Topic('/drone/state', 'std_msgs/msg/String', 'sensor', None, 'drone'),
)
UAV_TOPICS = {k: t.name for k, t in UAV_TOPIC_SPECS.items()}


class TfEdge(NamedTuple):
    parent: str
    child: str
    owner: str
    static: bool


RSP = 'robot_state_publisher'
TF_TREE = (
    TfEdge('map', 'odom', 'localization', False),
    TfEdge('odom', 'base_link', 'odometry', False),  # Isaac Sim when ros2.publish_odom_tf, else a wheel-odom node
    TfEdge('map', 'camera_init', 'live_slam', True),  # FAST-LIO2 origin = IMU pose at start
    TfEdge('camera_init', 'body', 'fast_lio', False),
    TfEdge('map', 'gt_base', 'ground_truth', False),
    TfEdge('base_link', 'chassis_link', RSP, True),
    TfEdge('base_link', 'mast_link', RSP, True),
    *(TfEdge('base_link', f'{w}_wheel', RSP, False) for w in WHEELS),
    TfEdge('base_link', 'imu_link', RSP, True),
    TfEdge('imu_link', 'lidar_link', RSP, True),
    TfEdge('base_link', 'camera_link', RSP, True),
    TfEdge('camera_link', 'camera_optical', RSP, True),
    TfEdge('base_link', 'thermal_link', RSP, True),
    TfEdge('base_link', 'gnss_link', RSP, True),
)

UAV_TF_TREE = (
    TfEdge('map', 'odom', 'drone', False),
    TfEdge('odom', 'base_link', 'drone', False),
    TfEdge('base_link', 'chassis_link', RSP, True),
    TfEdge('base_link', 'battery_link', RSP, True),
    *(TfEdge('base_link', f'{r}_rotor', RSP, False) for r in ROTORS),
    TfEdge('base_link', 'imu_link', RSP, True),
    TfEdge('base_link', 'lidar_link', RSP, True),
    TfEdge('base_link', 'camera_link', RSP, True),
    TfEdge('camera_link', 'camera_optical', RSP, True),
    TfEdge('base_link', 'altimeter_link', RSP, True),
    TfEdge('base_link', 'downward_cam_link', RSP, True),
    TfEdge('base_link', 'gnss_link', RSP, True),
)


def canonical_topic(key, legacy=False):
    """Topic name for a key (or pass-through for an absolute '/name'); legacy=True gives the twin's old name."""
    if key.startswith('/'):
        return key
    if key not in TOPIC_SPECS:
        raise KeyError(f'unknown SolarLab topic key {key!r}; known: {sorted(TOPIC_SPECS)}')
    return (LEGACY_TOPICS.get(key) or TOPICS[key]) if legacy else TOPICS[key]


def validate_tf_tree(edges=TF_TREE, frames=FRAMES):
    """Each child has exactly one parent/owner, frames are canonical, and every frame reaches 'map'."""
    known = set(frames.values())
    parent = {}
    for e in edges:
        for f in (e.parent, e.child):
            if f not in known:
                raise ValueError(f'non-canonical frame {f!r} in {e}')
        if e.child in parent:
            raise ValueError(f'frame {e.child!r} has two parents/owners: {parent[e.child]} and {e}')
        parent[e.child] = e
    for f in parent:
        seen = {f}
        while f in parent:
            f = parent[f].parent
            if f in seen:
                raise ValueError(f'TF cycle through {f!r}')
            seen.add(f)
        if f != 'map':
            raise ValueError(f'TF chain ends at {f!r}, not map')
    return parent


def validate_uav_tf_tree(edges=UAV_TF_TREE):
    return validate_tf_tree(edges=edges, frames=UAV_FRAMES)


def quat_from_rpy(r, p, y):
    """(x, y, z, w) for fixed-axis roll-pitch-yaw, as in URDF <origin rpy>."""
    cr, sr, cp, sp, cy, sy = math.cos(r / 2), math.sin(r / 2), math.cos(p / 2), math.sin(p / 2), math.cos(y / 2), math.sin(y / 2)
    return (sr * cp * cy - cr * sp * sy, cr * sp * cy + sr * cp * sy, cr * cp * sy - sr * sp * cy, cr * cp * cy + sr * sp * sy)


def build_tf_spec(cfg):
    """Static sensor transforms for a SolarLabConfig or RobotConfig (UGV or UAV), matching the URDF.

    Returns [{'parent', 'child', 'xyz', 'rpy', 'quat'}], ready for TransformStamped / /tf_static.
    """
    robot = getattr(cfg, 'robot', cfg)
    s = robot.sensors
    zero = (0.0, 0.0, 0.0)
    if hasattr(s, 'altimeter'):
        cam_pitch = -math.radians(s.camera.pitch_deg)  # REP-103: +pitch pitches nose down
        down_rpy = (0.0, math.pi / 2, 0.0)
        rows = [
            ('base_link', s.imu.frame_id, s.imu.xyz, zero),
            ('base_link', s.lidar.frame_id, s.lidar.xyz, zero),
            ('base_link', 'camera_link', s.camera.xyz, (0.0, cam_pitch, 0.0)),
            ('camera_link', s.camera.frame_id, zero, OPTICAL_RPY),
            ('base_link', s.altimeter.frame_id, s.altimeter.xyz, down_rpy),
            ('base_link', s.downward_camera.frame_id, s.downward_camera.xyz, down_rpy),
            ('base_link', s.gnss.frame_id, s.gnss.xyz, zero),
        ]
        tree = UAV_TF_TREE
    else:
        rows = [
            ('base_link', s.imu.frame_id, s.imu.xyz, zero),
            (s.imu.frame_id, s.lidar.frame_id, s.lidar.extrinsic_to_imu, zero),
            ('base_link', 'camera_link', s.camera.xyz, zero),
            ('camera_link', s.camera.frame_id, zero, OPTICAL_RPY),
            ('base_link', s.thermal.frame_id, s.thermal.xyz, zero),
            ('base_link', s.gnss.frame_id, s.gnss.xyz, zero),
        ]
        tree = TF_TREE
    spec = [dict(parent=p, child=c, xyz=tuple(map(float, xyz)), rpy=rpy, quat=quat_from_rpy(*rpy)) for p, c, xyz, rpy in rows]
    owned = {(e.parent, e.child) for e in tree}
    for t in spec:
        if (t['parent'], t['child']) not in owned:
            raise ValueError(f"robot sensor frames do not match the TF contract: {t['parent']} -> {t['child']}")
    return spec


def qos_profile(name):
    """Build an rclpy QoSProfile from QOS metadata (imports rclpy lazily)."""
    from rclpy.qos import DurabilityPolicy, HistoryPolicy, QoSProfile, ReliabilityPolicy
    q = QOS[name]
    return QoSProfile(reliability=ReliabilityPolicy[q['reliability'].upper()],
                      durability=DurabilityPolicy[q['durability'].upper()],
                      history=HistoryPolicy[q['history'].upper()], depth=q['depth'])
