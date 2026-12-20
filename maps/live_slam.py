"""Live Isaac Sim 5.1 + ROS 2 Humble + FAST-LIO2 SLAM runtime for all three SolarLab maps.

Supports:
  - Interactive desktop mode (GUI + live FAST-LIO2 + optional RViz2 + live /World map variant switching
    and /rover/cmd_vel teleoperation).
  - Headless benchmark mode (--out DIR): executes the shared multi-corridor GT trajectory while running
    live FAST-LIO2 over ROS 2, saving fastlio.tum, reference.tum, odom.tum, 3D LiDAR scans (clouds.bin
    for KISS-ICP), and synchronized TUM RGB-D frames (for ORB-SLAM3 Mono/RGB-D and VPR).
"""
from pathlib import Path
import argparse, json, math, os, sys, time, traceback
import numpy as np
from PIL import Image
from scipy.spatial.transform import Rotation as Rot
from isaacsim import SimulationApp

p = argparse.ArgumentParser()
p.add_argument('stage', type=Path, help='SolarLab-Maps.usda')
p.add_argument('--map', required=True, choices=['sand', 'europe', 'agri'])
p.add_argument('--config', default='configs/solarlab.yaml', help='Validated SolarLab scenario YAML')
p.add_argument('--robot', default=None, help='Robot profile override from configs/robots/')
p.add_argument('--aa', choices=['fxaa', 'dlss', 'dlaa'], default=None, help='Anti-aliasing override (dlaa=4, dlss=3, fxaa=1)')
p.add_argument('--physics', action='store_true', help='Closed-loop 6x6 PhysX wheel-drive dynamics (UGV Ratel X)')
p.add_argument('--kinematic', action='store_true', help='Force deterministic kinematic route replay')
p.add_argument('--night', action='store_true', help='Night-time LiDAR-only autonomy (hour=22, dark sky, RGB disabled)')
p.add_argument('--variable-speed', action='store_true', help='Dynamic variable-speed patrol profile (0.25-0.85 m/s + corner slowdown)')
p.add_argument('--target-row', type=int, default=None, help='Autonomous closed-loop navigation to target cleaning row/corridor index')
p.add_argument('--no-rsp', action='store_true', help='Publish static sensor TF from live_slam.py instead of robot_state_publisher')
p.add_argument('--out', type=Path, help='Headless benchmark output directory')
p.add_argument('--check', action='store_true', help='Short headless live-SLAM self-check')
p.add_argument('--check-switch', action='store_true', help='Headless verification of live /World variant switching across all 3 maps')
p.add_argument('--rgb-only', action='store_true', help='Skip LiDAR/FAST-LIO2 (fast shared-GT visual pass)')
p.add_argument('--sweeps-only', action='store_true', help='Capture static illumination and dust sweeps only')
p.add_argument('--max-length', type=float, default=None, help='Override route distance (m)')
p.add_argument('--speed', type=float, default=0.5, help='Rover speed along route (m/s, MarsLab default 0.5)')
p.add_argument('--step-m', type=float, default=0.10, help='Distance between recorded 10 Hz frames (m)')
p.add_argument('--width', type=int, default=640)
p.add_argument('--height', type=int, default=480)
p.add_argument('--hour', type=int, choices=range(24), default=12)
p.add_argument('--aod', type=float, default=0.05)
p.add_argument('--cloud', type=float, default=0.0)
p.add_argument('--wind', type=float, default=0.18)
p.add_argument('--rain', type=float, default=0.0)
p.add_argument('--weather', choices=['live', 'clean', 'dust', 'wash'], default='clean')
p.add_argument('--live-weather', action='store_true', help='Fetch real-time Open-Meteo + CAMS weather for the active map')
p.add_argument('--live-hour', type=int, choices=range(24), default=None, help='With --live-weather: preview today Open-Meteo hourly forecast at local hour 0..23')
p.add_argument('--inputs', default='data/maps/rc3/inputs.json')
p.add_argument('--lidar-noise', type=float, default=0.02, help='Gaussian range noise std (m)')
p.add_argument('--imu-acc-noise', type=float, default=0.002)
p.add_argument('--imu-gyr-noise', type=float, default=0.001)
p.add_argument('--warmup-s', type=float, default=2.0, help='Stationary IMU/LiDAR warmup for FAST-LIO2')
args = p.parse_args()

from maps.config_schema import load_config
from maps.ros2_schema import FRAMES, TOPICS, WHEEL_JOINTS, build_tf_spec, qos_profile as schema_qos

cfg = load_config(args.config, robot_override=args.robot, map_override=args.map)
use_physics = True if args.physics else (False if args.kinematic else (cfg.scenario.runtime.physics_mode == 'physics'))
is_night = bool(args.night or cfg.scenario.runtime.night_mode)
use_var_speed = bool(args.variable_speed or cfg.scenario.runtime.variable_speed)
if is_night:
    args.hour = 22
aa_op = {'fxaa': 1, 'dlss': 3, 'dlaa': 4}[args.aa] if args.aa else cfg.scenario.rendering.antialiasing_op
disable_rgb = bool(is_night and cfg.robot.sensors.camera.night_disable_rgb)

gui = not args.out and not args.check and not args.sweeps_only
if args.out:
    args.out.mkdir(parents=True, exist_ok=False)

app = SimulationApp(dict(
    headless=not gui,
    width=cfg.scenario.rendering.width,
    height=cfg.scenario.rendering.height,
    multi_gpu=False,
    renderer='RaytracedLighting',
    anti_aliasing=aa_op,
    extra_args=['--/app/sensors/nv/lidar/enableMotionBVH=true'],
))

import carb, omni.kit.commands, omni.replicator.core as rep, omni.timeline, omni.usd
from isaacsim.core.utils.extensions import enable_extension
from isaacsim.core.utils.viewports import set_camera_view
from pxr import Gf, UsdGeom as U

from maps.localizer import SolarParkLocalizer
from maps.native import Native
from maps.physx_rover import (
    PhysXRatelX,
    PurePursuitController,
    WheelGyroOdometry,
    odometry_params,
    skid_steer_wheel_rates,
    variable_speed_target,
)
from maps.routes import Route
from v8.poses import T, T0, flip, rot, stamp, tum
from v86.ground import rover as load_rover

# Velodyne-compatible 24-byte point layout consumed natively by FAST-LIO2 (lidar_type=2).
VELO_DTYPE = np.dtype([
    ('x', '<f4'), ('y', '<f4'), ('z', '<f4'),
    ('intensity', '<f4'), ('time', '<f4'), ('ring', '<u2'), ('pad', '<u2'),
])
# Sensor mounts clear of UGV Ratel X (scale 0.54 -> 0.41 m front deck, 0.72 m rear mast).
# T_BASE_LIDAR - T_BASE_IMU = [0, 0, 0.45] matches extrinsic_T in maps/lio.yaml.
T_BASE_IMU = np.array([0.0, 0.0, 0.40])
T_BASE_LIDAR = np.array([0.0, 0.0, 0.85])
T_BASE_CAM = np.array([0.35, 0.0, 0.62])
# Override from validated robot YAML profile if customized.
T_BASE_IMU = np.array(cfg.robot.sensors.imu.xyz, dtype=float)
T_BASE_LIDAR = np.array(cfg.robot.sensors.lidar.xyz, dtype=float)
T_BASE_CAM = np.array(cfg.robot.sensors.camera.xyz, dtype=float)
DEPTH_MAP_FACTOR = 1000.0  # depth PNG units per metre (recorded in done.json)
CAM_LOCAL = T(rot('z', -np.pi / 2) @ rot('x', np.pi / 2), T_BASE_CAM)


def guard():
    if Path('runs/usage-hold/PAUSED').exists():
        raise SystemExit(75)


def ros_stamp(ns):
    from builtin_interfaces.msg import Time
    return Time(sec=int(ns // 10**9), nanosec=int(ns % 10**9))


def apply_haze(rgb, depth, aod, preset):
    """Physically grounded Beer-Lambert aerial perspective veiling for optical depth tau (aod)."""
    if aod <= 0.08:
        return rgb
    # Extinction beta (1/m) scales with optical depth; warm sand airlight on desert, cooler sky on Europe/Agri.
    beta = 0.042 * max(0.0, aod - 0.05)
    air = np.array([218.0, 198.0, 168.0] if preset == 'dubai' else [196.0, 204.0, 206.0], dtype=np.float32)
    z = np.where((depth > 0.04) & np.isfinite(depth), np.minimum(depth, 120.0), 120.0).astype(np.float32)
    tr = np.exp(-beta * z)[..., None]
    out = rgb.astype(np.float32) * tr + air * (1.0 - tr)
    return np.clip(out, 0, 255).astype(np.uint8)


def setup_ros():
    assert enable_extension('isaacsim.ros2.bridge')
    app.update()
    import rclpy
    from geometry_msgs.msg import PoseStamped, TransformStamped, Twist
    from nav_msgs.msg import Odometry, Path as RosPath
    from rosgraph_msgs.msg import Clock
    from sensor_msgs.msg import CameraInfo, Image as RosImage, Imu, JointState, PointCloud2, PointField
    from std_msgs.msg import Header, String as RosString
    from tf2_msgs.msg import TFMessage

    rclpy.init()
    node = rclpy.create_node('solarlab_isaac_slam')
    cmd_state = dict(v=0.0, w=0.0, last=0.0)

    def on_cmd(msg):
        cmd_state['v'] = float(msg.linear.x)
        cmd_state['w'] = float(msg.angular.z)
        cmd_state['last'] = time.monotonic()

    fastlio_poses = []
    map_voxels = {}
    VOXEL_RES = 0.12

    def on_odom(msg):
        t = msg.header.stamp
        pos = msg.pose.pose.position
        q = msg.pose.pose.orientation
        fastlio_poses.append([t.sec - T0 // 10**9 + t.nanosec * 1e-9,
                              pos.x, pos.y, pos.z, q.x, q.y, q.z, q.w])

    def on_cloud_reg(msg):
        n_pts = int(msg.width) * int(msg.height)
        if n_pts <= 0 or not msg.data:
            return
        step = int(msg.point_step)
        raw = np.frombuffer(msg.data, dtype=np.uint8).reshape(n_pts, step)
        xyz = raw[:, :12].view('<f4').reshape(n_pts, 3)
        inten = raw[:, 12:16].view('<f4').reshape(n_pts) if step >= 16 else np.ones(n_pts, dtype=np.float32)
        ok = np.isfinite(xyz).all(axis=1)
        xyz, inten = xyz[ok], inten[ok]
        if len(xyz) == 0:
            return
        keys = np.floor(xyz / VOXEL_RES).astype(np.int32)
        _, uniq = np.unique(keys, axis=0, return_index=True)
        for idx in uniq:
            k = (int(keys[idx, 0]), int(keys[idx, 1]), int(keys[idx, 2]))
            if k not in map_voxels:
                map_voxels[k] = (float(xyz[idx, 0]), float(xyz[idx, 1]), float(xyz[idx, 2]), float(inten[idx]))

    node.create_subscription(Twist, TOPICS['cmd_vel'], on_cmd, 10)
    node.create_subscription(Odometry, TOPICS['fastlio_odom'], on_odom, 50)
    node.create_subscription(PointCloud2, TOPICS['cloud_registered'], on_cloud_reg, 20)

    pubs = dict(
        clock=node.create_publisher(Clock, TOPICS['clock'], schema_qos('clock')),
        tf=node.create_publisher(TFMessage, TOPICS['tf'], schema_qos('tf')),
        tf_static=node.create_publisher(TFMessage, TOPICS['tf_static'], schema_qos('static')),
        lidar=node.create_publisher(PointCloud2, TOPICS['lidar'], schema_qos('lidar')),
        imu=node.create_publisher(Imu, TOPICS['imu'], schema_qos('imu')),
        rgb=node.create_publisher(RosImage, TOPICS['rgb'], schema_qos('sensor')),
        depth=node.create_publisher(RosImage, TOPICS['depth'], schema_qos('sensor')),
        info=node.create_publisher(CameraInfo, TOPICS['camera_info'], schema_qos('sensor')),
        odom=node.create_publisher(Odometry, TOPICS['odom'], schema_qos('sensor')),
        joints=node.create_publisher(JointState, TOPICS['joint_states'], schema_qos('sensor')),
        gt_path=node.create_publisher(RosPath, TOPICS['gt_path'], schema_qos('sensor')),
        loc_pose=node.create_publisher(PoseStamped, '/solarlab/localization/pose', schema_qos('sensor')),
        loc_status=node.create_publisher(RosString, '/solarlab/localization/status', schema_qos('sensor')),
    )
    fields = [
        PointField(name=k, offset=i * 4, datatype=PointField.UINT16 if k == 'ring' else PointField.FLOAT32, count=1)
        for i, k in enumerate(('x', 'y', 'z', 'intensity', 'time', 'ring'))
    ]
    msgs = dict(Clock=Clock, TFMessage=TFMessage, TransformStamped=TransformStamped,
                PointCloud2=PointCloud2, Imu=Imu, JointState=JointState, RosImage=RosImage,
                CameraInfo=CameraInfo, Odometry=Odometry, RosPath=RosPath, PoseStamped=PoseStamped,
                Header=Header, RosString=RosString, fields=fields)
    return rclpy, node, pubs, msgs, cmd_state, fastlio_poses, map_voxels


def write_pcd_xyzi(path: Path, pts_xyzi: np.ndarray):
    pts = np.asarray(pts_xyzi, dtype=np.float32).reshape(-1, 4)
    n = len(pts)
    header = (
        "# .PCD v0.7 - Point Cloud Data file format\n"
        "VERSION 0.7\n"
        "FIELDS x y z intensity\n"
        "SIZE 4 4 4 4\n"
        "TYPE F F F F\n"
        "COUNT 1 1 1 1\n"
        f"WIDTH {n}\n"
        "HEIGHT 1\n"
        "VIEWPOINT 0 0 0 1 0 0 0\n"
        f"POINTS {n}\n"
        "DATA binary\n"
    ).encode('ascii')
    with path.open('wb') as f:
        f.write(header)
        if n:
            f.write(np.ascontiguousarray(pts).tobytes())


def make_lidar(st):
    rig = U.Xform.Define(st, '/World/RoverLidarRig')
    op = rig.AddTransformOp()
    _, prim = omni.kit.commands.execute(
        'IsaacSensorCreateRtxLidar',
        path='/World/RoverLidarRig/Lidar',
        parent=None,
        config='OS1',
        variant='OS1_REV6_32ch10hz512res',
        translation=(0.0, 0.0, 0.0),
        orientation=Gf.Quatd(1, 0, 0, 0),
    )
    rp = rep.create.render_product(prim.GetPath(), [1, 1])
    ann = rep.AnnotatorRegistry.get_annotator('IsaacCreateRTXLidarScanBuffer')
    ann.initialize(
        outputAzimuth=True, outputElevation=True, outputDistance=True,
        outputIntensity=True, outputTimestamp=True, transformPoints=False,
    )
    ann.attach([rp])
    return op, rp, ann


def make_camera(st, w, h, focal=12.0):
    path = '/World/RoverCam'
    cam = U.Camera.Define(st, path)
    cam.CreateFocalLengthAttr(focal)
    cam.CreateHorizontalApertureAttr(20.0)
    cam.CreateVerticalApertureAttr(20.0 * h / w)
    cam.CreateClippingRangeAttr((0.04, 1500.0))
    op = cam.AddTransformOp()
    rp = rep.create.render_product(path, (w, h))
    rgb = rep.AnnotatorRegistry.get_annotator('rgb')
    depth = rep.AnnotatorRegistry.get_annotator('distance_to_image_plane')
    rgb.attach(rp)
    depth.attach(rp)
    fx = w * focal / 20.0
    K = [fx, 0.0, (w - 1) / 2.0, 0.0, fx, (h - 1) / 2.0, 0.0, 0.0, 1.0]
    return op, rp, rgb, depth, K


def pack_lidar(data, rng, noise_std, scan_period=0.1, rings=32):
    pts = np.asarray(data.get('data', np.empty((0, 3))), dtype=np.float32)
    if len(pts) == 0:
        return np.empty(0, dtype=VELO_DTYPE)
    dist = np.linalg.norm(pts, axis=1)
    ok = np.isfinite(dist) & (dist > 0.45) & (dist < 95.0)
    pts, dist = pts[ok], dist[ok]
    if len(pts) == 0:
        return np.empty(0, dtype=VELO_DTYPE)
    if noise_std > 0:
        scale = np.maximum(0.45, dist + rng.normal(0.0, noise_std, len(dist)).astype(np.float32)) / dist
        pts = pts * scale[:, None]
        dist = dist * scale
    az = np.arctan2(pts[:, 1], pts[:, 0])
    el = np.arcsin(np.clip(pts[:, 2] / np.maximum(dist, 1e-6), -1.0, 1.0))
    # Map elevation [-22.5°, +22.5°] of Ouster OS1 Rev7 cleanly to ring indices [0..31].
    ring = np.clip(np.round((np.degrees(el) + 22.5) / 45.0 * (rings - 1)), 0, rings - 1).astype(np.uint16)
    rel_t = ((az + np.pi) / (2.0 * np.pi) * scan_period).astype(np.float32)
    inten = np.asarray(data.get('intensity', np.ones(len(pts))), dtype=np.float32)
    inten = inten[ok] if len(inten) == len(ok) else np.ones(len(pts), dtype=np.float32)
    out = np.zeros(len(pts), dtype=VELO_DTYPE)
    out['x'], out['y'], out['z'] = pts[:, 0], pts[:, 1], pts[:, 2]
    out['intensity'], out['time'], out['ring'] = inten, rel_t, ring
    return out


def imu_sample(route, d_func, t, rng, acc_noise, gyr_noise):
    h = 0.005
    A0 = route.pose(d_func(t))
    Am = route.pose(d_func(t - h))
    Ap = route.pose(d_func(t + h))
    R0 = A0[:3, :3]
    p0 = A0[:3, 3] + R0 @ T_BASE_IMU
    pm = Am[:3, 3] + Am[:3, :3] @ T_BASE_IMU
    pp = Ap[:3, 3] + Ap[:3, :3] @ T_BASE_IMU
    a_world = (pp + pm - 2.0 * p0) / (h * h) + np.array([0.0, 0.0, 9.81])
    a_body = R0.T @ a_world + rng.normal(0.0, acc_noise, 3)
    w_body = Rot.from_matrix(Am[:3, :3].T @ Ap[:3, :3]).as_rotvec() / (2.0 * h) + rng.normal(0.0, gyr_noise, 3)
    return a_body, w_body, A0


def _mk_tf(msgs, st_t, parent, child, M):
    tr = msgs['TransformStamped']()
    tr.header.stamp, tr.header.frame_id, tr.child_frame_id = st_t, parent, child
    q = Rot.from_matrix(M[:3, :3]).as_quat()
    tr.transform.translation.x, tr.transform.translation.y, tr.transform.translation.z = map(float, M[:3, 3])
    tr.transform.rotation.x, tr.transform.rotation.y, tr.transform.rotation.z, tr.transform.rotation.w = map(float, q)
    return tr


def publish_static_tf(pubs, msgs, ns, origin_imu, publish_sensor_tf=True):
    """Publish latched REP-105 static transforms (map->camera_init, plus sensor TF if robot_state_publisher is off)."""
    st_t = ros_stamp(ns)
    transforms = [_mk_tf(msgs, st_t, FRAMES['map'], FRAMES['camera_init'], origin_imu)]
    if publish_sensor_tf:
        for spec in build_tf_spec(cfg):
            tr = msgs['TransformStamped']()
            tr.header.stamp, tr.header.frame_id, tr.child_frame_id = st_t, spec['parent'], spec['child']
            tr.transform.translation.x, tr.transform.translation.y, tr.transform.translation.z = spec['xyz']
            tr.transform.rotation.x, tr.transform.rotation.y, tr.transform.rotation.z, tr.transform.rotation.w = spec['quat']
            transforms.append(tr)
    pubs['tf_static'].publish(msgs['TFMessage'](transforms=transforms))


def publish_tf(pubs, msgs, ns, odom_pose_4x4, map_est_4x4, publish_odom_tf=True):
    """Publish REP-105 dynamic transforms: map -> odom (localization) and odom -> base_link (odometry)."""
    st_t = ros_stamp(ns)
    t_map_odom = map_est_4x4 @ np.linalg.inv(odom_pose_4x4)
    transforms = [_mk_tf(msgs, st_t, FRAMES['map'], FRAMES['odom'], t_map_odom)]
    if publish_odom_tf:
        transforms.append(_mk_tf(msgs, st_t, FRAMES['odom'], FRAMES['base_link'], odom_pose_4x4))
    pubs['tf'].publish(msgs['TFMessage'](transforms=transforms))


def publish_localization(pubs, msgs, ns, loc_est, odom_pose_4x4, wheel_pos, wheel_vel):
    st_t = ros_stamp(ns)
    ps = msgs['PoseStamped'](header=msgs['Header'](stamp=st_t, frame_id=FRAMES['map']))
    ps.pose.position.x, ps.pose.position.y, ps.pose.position.z = float(loc_est.x), float(loc_est.y), float(loc_est.z)
    q = Rot.from_euler('z', float(loc_est.yaw)).as_quat()
    ps.pose.orientation.x, ps.pose.orientation.y, ps.pose.orientation.z, ps.pose.orientation.w = map(float, q)
    pubs['loc_pose'].publish(ps)
    pubs['loc_status'].publish(msgs['RosString'](data=json.dumps(dict(
        corridor_id=int(loc_est.corridor_id), corridor_conf=round(float(loc_est.corridor_conf), 4),
        heading_sign=int(loc_est.heading_sign), scan_score=round(float(loc_est.scan_score), 4),
        vpr_used=bool(loc_est.vpr_used), mode=str(loc_est.mode), converged=bool(loc_est.converged),
        runtime_ms=round(float(loc_est.runtime_ms), 3),
    ))))
    od = msgs['Odometry'](header=msgs['Header'](stamp=st_t, frame_id=FRAMES['odom']), child_frame_id=FRAMES['base_link'])
    od.pose.pose.position.x, od.pose.pose.position.y, od.pose.pose.position.z = map(float, odom_pose_4x4[:3, 3])
    qo = Rot.from_matrix(odom_pose_4x4[:3, :3]).as_quat()
    od.pose.pose.orientation.x, od.pose.pose.orientation.y, od.pose.pose.orientation.z, od.pose.pose.orientation.w = map(float, qo)
    pubs['odom'].publish(od)
    js = msgs['JointState'](header=msgs['Header'](stamp=st_t, frame_id=FRAMES['base_link']),
                            name=list(WHEEL_JOINTS),
                            position=[float(v) for v in wheel_pos[:6]],
                            velocity=[float(v) for v in wheel_vel[:6]])
    pubs['joints'].publish(js)


def run_sweeps(st, key, route, cam_op, rgb_ann, depth_ann, out):
    """MarsLab Fig. 5 & Fig. 6 equivalent: controlled illumination and dust sweeps from a fixed rover pose."""
    out.mkdir(parents=True, exist_ok=True)
    d_pose = 18.0 if key != 'europe' else 22.0
    A = route.pose(d_pose)
    cam_op.Set(Gf.Matrix4d((A @ CAM_LOCAL).T.tolist()))
    meta = dict(map=key, distance_m=d_pose, illumination=[], dust=[])
    for hr in (7, 10, 12, 15, 17):
        guard()
        a = argparse.Namespace(weather='clean', inputs=args.inputs, out=None, hour=hr, cloud=0.0, wind=0.18, aod=0.05, rain=0.0)
        w = Native(st, key, route.site, a)
        for _ in range(12):
            rep.orchestrator.step(rt_subframes=3, delta_time=0, pause_timeline=True)
        img = rgb_ann.get_data()[:, :, :3].copy()
        w.close()
        fname = f'illum_h{hr:02d}.png'
        Image.fromarray(img).save(out / fname)
        meta['illumination'].append(dict(hour=hr, file=fname, mean_luma=float(img.mean()), std=float(img.std())))
    for label, aod, wmode in [('clean_0.05', 0.05, 'clean'), ('moderate_0.45', 0.45, 'dust'), ('heavy_1.00', 1.00, 'dust')]:
        guard()
        a = argparse.Namespace(weather=wmode, inputs=args.inputs, out=None, hour=12, cloud=0.0, wind=0.18, aod=aod, rain=0.0)
        w = Native(st, key, route.site, a)
        for _ in range(12):
            rep.orchestrator.step(rt_subframes=3, delta_time=0, pause_timeline=True)
        img = rgb_ann.get_data()[:, :, :3].copy()
        dep = depth_ann.get_data().reshape(args.height, args.width)
        img = apply_haze(img, dep, aod, route.site.preset)
        w.close()
        fname = f'dust_{label}.png'
        Image.fromarray(img).save(out / fname)
        meta['dust'].append(dict(label=label, aod=aod, weather=wmode, file=fname, mean_luma=float(img.mean()), std=float(img.std())))
    (out / 'sweeps.json').write_text(json.dumps(meta, indent=2))
    print('SWEEPS_DONE', key, len(meta['illumination']), len(meta['dust']), flush=True)


def run():
    ctx = omni.usd.get_context()
    assert ctx.open_stage(str(args.stage.resolve()))
    st = ctx.get_stage()
    st.SetEditTarget(st.GetSessionLayer())
    world = st.GetPrimAtPath('/World')
    pick = world.GetVariantSet('map')
    sites = world.GetCustomDataByKey('solarlab:sites')
    # Switch variant BEFORE first app.update() so Hydra never populates unused PointInstancers.
    pick.SetVariantSelection(args.map)
    for _ in range(10):
        app.update()
    carb.settings.get_settings().set('/rtx/post/histogram/enabled', False)

    current = args.map
    route = Route(current, max_length_m=args.max_length)
    dyn_params = odometry_params(  # RoverDynamicsParams + the robot yaml's odometry error profile
        cfg.robot, None,
        wheel_radius_m=cfg.robot.dimensions.wheel_radius_m,
        track_width_m=cfg.robot.dimensions.track_width_m,
        chassis_mass_kg=cfg.robot.mass_kg,
        max_linear_mps=cfg.robot.dynamics.max_linear_mps,
        max_angular_rps=cfg.robot.dynamics.max_angular_rps,
        lookahead_m=cfg.robot.dynamics.lookahead_m,
        kp_angular=cfg.robot.dynamics.kp_angular,
        nominal_speed_mps=args.speed,
        visual_scale=cfg.robot.scale,
    )
    physx_bot = None
    if use_physics and not args.sweeps_only:
        physx_bot = PhysXRatelX(st, dyn_params, usdz_path=cfg.robot.asset)
        move = None
    else:
        move = load_rover(st)
    cam_op, cam_rp, rgb_ann, depth_ann, cam_K = make_camera(
        st, args.width, args.height, focal=cfg.robot.sensors.camera.focal_mm
    )

    if args.sweeps_only:
        A0 = route.pose(18.0 if current != 'europe' else 22.0)
        move(A0, 10.0)
        run_sweeps(st, current, route, cam_op, rgb_ann, depth_ann, args.out)
        return

    # Frozen weather for headless capture, live weather for GUI.
    w_args = argparse.Namespace(
        weather=args.weather if (args.out or args.check) else 'live',
        inputs=args.inputs,
        out=None,
        hour=args.hour,
        cloud=args.cloud,
        wind=args.wind,
        aod=args.aod,
        rain=args.rain,
        live_weather=args.live_weather,
        live_hour=args.live_hour,
    )
    weather = Native(st, current, route.site, w_args)

    use_ros = not args.rgb_only
    if use_ros:
        rclpy, node, pubs, msgs, cmd_state, fastlio_poses, map_voxels = setup_ros()
        lidar_op, lidar_rp, lidar_ann = make_lidar(st)
        tl = omni.timeline.get_timeline_interface()
        tl.play()
    else:
        rclpy = node = pubs = msgs = cmd_state = fastlio_poses = map_voxels = lidar_op = lidar_rp = lidar_ann = tl = None

    # Settle sensor buffers and spawn rover at route start.
    A0 = route.pose(0.0)
    if physx_bot is not None:
        gz0 = float(route.site.height(float(A0[0, 3]), float(A0[1, 3])))
        A0 = physx_bot.place(float(A0[0, 3]), float(A0[1, 3]), float(route.yaw[0]), gz0)
    else:
        move(A0, 0.0)
    cam_op.Set(Gf.Matrix4d((A0 @ CAM_LOCAL).T.tolist()))
    if use_ros:
        lidar_op.Set(Gf.Matrix4d((A0 @ T(np.eye(3), T_BASE_LIDAR)).T.tolist()))
    for _ in range(10):
        app.update()

    yaw0 = float(np.arctan2(A0[1, 0], A0[0, 0]))
    loc = SolarParkLocalizer.from_site(
        route.site, current, night_mode=is_night,
        init_pose=(float(A0[0, 3]), float(A0[1, 3]), yaw0),
    )
    ctrl = PurePursuitController(dyn_params)
    wheel_odom = WheelGyroOdometry(dyn_params)
    origin_A = A0.copy()
    origin_imu = origin_A @ T(np.eye(3), T_BASE_IMU)
    origin_imu_inv = np.linalg.inv(origin_imu)
    if use_ros:
        publish_static_tf(pubs, msgs, T0, origin_imu, publish_sensor_tf=args.no_rsp)

    def est_to_mat(est):
        M = np.eye(4, dtype=float)
        M[:3, :3] = Rot.from_euler('z', float(est.yaw)).as_matrix()
        M[:3, 3] = [float(est.x), float(est.y), float(est.z)]
        return M

    def odom_to_mat(od):
        M = np.eye(4, dtype=float)
        M[:3, :3] = od.R
        M[:3, 3] = od.pos
        return M

    # ---------- Interactive desktop mode ----------
    if gui:
        def look(A):
            pt = lambda q: Gf.Vec3d(*(A[:3, :3] @ q + A[:3, 3]))
            set_camera_view(eye=list(pt([2.2, -1.8, 1.4])), target=list(pt([0, 0, 0.3])))
        look(A0)
        rng = np.random.default_rng(100)
        t_sim = 0.0
        d_cur = 0.0
        n = 0
        A = A0.copy()
        loc_est = loc.state()
        while app.is_running():
            guard()
            if pick.GetVariantSelection() != current and pick.GetVariantSelection() in sites:
                current = pick.GetVariantSelection()
                route = Route(current, max_length_m=args.max_length)
                weather.close()
                weather = Native(st, current, route.site, w_args)
                t_sim = 0.0; d_cur = 0.0; n = 0
                A0 = route.pose(0.0)
                if physx_bot is not None:
                    gz0 = float(route.site.height(float(A0[0, 3]), float(A0[1, 3])))
                    A0 = physx_bot.place(float(A0[0, 3]), float(A0[1, 3]), float(route.yaw[0]), gz0)
                else:
                    move(A0, 0.0)
                A = A0.copy(); origin_imu = A0 @ T(np.eye(3), T_BASE_IMU); look(A0)
                ctrl.reset(); wheel_odom.reset()
                loc = SolarParkLocalizer.from_site(
                    route.site, current, night_mode=is_night,
                    init_pose=(float(A0[0, 3]), float(A0[1, 3]), float(np.arctan2(A0[1, 0], A0[0, 0]))),
                )
                loc_est = loc.state()
                publish_static_tf(pubs, msgs, T0, origin_imu, publish_sensor_tf=args.no_rsp)
                print('MAP_SWITCH', current, flush=True)
            dt = 0.1
            weather.update(t_sim)
            ns = T0 + int(round(t_sim * 1e9))
            manual_active = (time.monotonic() - cmd_state['last']) < 0.5
            if physx_bot is not None:
                if manual_active:
                    v_cmd, w_cmd = cmd_state['v'], cmd_state['w']
                elif args.target_row is not None:
                    nav_t = loc.navigate_to_row(args.target_row, loc_est)
                    v_cmd, w_cmd, _, _ = ctrl.compute_to_goal(
                        np.array([loc_est.x, loc_est.y]), loc_est.yaw, np.array(nav_t.next_wp),
                        t_sim, dt, variable_speed=use_var_speed,
                    )
                else:
                    v_cmd, w_cmd, finished, _ = ctrl.compute_to_route(
                        A[:2, 3], float(np.arctan2(A[1, 0], A[0, 0])),
                        route.xy, route.s, t_sim, dt, variable_speed=use_var_speed, warmup_s=args.warmup_s,
                    )
                    if finished:
                        ctrl.reset(0.0)
                physx_bot.set_twist(v_cmd, w_cmd)
                A, wpos, wvel, imu_sub, _ = physx_bot.step(dt_s=dt, render=True)
                cam_op.Set(Gf.Matrix4d((A @ CAM_LOCAL).T.tolist()))
                lidar_op.Set(Gf.Matrix4d((A @ T(np.eye(3), T_BASE_LIDAR)).T.tolist()))
                for k in range(20):
                    tk = max(0.0, t_sim - dt + (k + 1) * 0.005)
                    row_i = imu_sub[min(len(imu_sub) - 1, k // 2)]
                    acc = row_i[:3] + rng.normal(0.0, args.imu_acc_noise, 3)
                    gyr = row_i[3:6] + rng.normal(0.0, args.imu_gyr_noise, 3)
                    im = msgs['Imu'](header=msgs['Header'](stamp=ros_stamp(T0 + int(round(tk * 1e9))), frame_id=FRAMES['imu']))
                    im.linear_acceleration.x, im.linear_acceleration.y, im.linear_acceleration.z = map(float, acc)
                    im.angular_velocity.x, im.angular_velocity.y, im.angular_velocity.z = map(float, gyr)
                    pubs['imu'].publish(im)
                    wheel_odom.step_imu(gyr, 0.005, rng)
                wheel_odom.step_wheels(wvel, dt, rng)
                gyr_z_mean = float(np.mean(imu_sub[:, 5]))
            else:
                v_cmd = cmd_state['v'] if manual_active else variable_speed_target(
                    d_cur, t_sim, 0.0, dyn_params, variable_speed=use_var_speed, warmup_s=args.warmup_s
                )
                d_prev = d_cur
                d_cur = (d_cur + v_cmd * dt) % route.length
                A = route.pose(d_cur)
                move(A, d_cur)
                cam_op.Set(Gf.Matrix4d((A @ CAM_LOCAL).T.tolist()))
                lidar_op.Set(Gf.Matrix4d((A @ T(np.eye(3), T_BASE_LIDAR)).T.tolist()))
                app.update()
                d_fn = lambda tau: max(0.0, d_prev + v_cmd * (tau - t_sim))
                gyrs = []
                for k in range(20):
                    tk = max(0.0, t_sim - dt + (k + 1) * 0.005)
                    acc, gyr, _ = imu_sample(route, d_fn, tk, rng, args.imu_acc_noise, args.imu_gyr_noise)
                    gyrs.append(gyr[2])
                    im = msgs['Imu'](header=msgs['Header'](stamp=ros_stamp(T0 + int(round(tk * 1e9))), frame_id=FRAMES['imu']))
                    im.linear_acceleration.x, im.linear_acceleration.y, im.linear_acceleration.z = map(float, acc)
                    im.angular_velocity.x, im.angular_velocity.y, im.angular_velocity.z = map(float, gyr)
                    pubs['imu'].publish(im)
                    wheel_odom.step_imu(gyr, 0.005, rng)
                wvel = skid_steer_wheel_rates(v_cmd, float(np.mean(gyrs)), dyn_params)
                wheel_odom.step_wheels(wvel, dt, rng)
                wpos = wheel_odom.wheel_angles.copy()
                gyr_z_mean = float(np.mean(gyrs))
            pts = pack_lidar(lidar_ann.get_data(), rng, args.lidar_noise)
            if len(pts):
                pc = msgs['PointCloud2'](
                    header=msgs['Header'](stamp=ros_stamp(ns), frame_id=FRAMES['lidar']),
                    height=1, width=len(pts), fields=msgs['fields'],
                    point_step=24, row_step=pts.nbytes, is_dense=True, data=pts.tobytes(),
                )
                pubs['lidar'].publish(pc)
            rgb_luma = 0.0
            if not disable_rgb:
                img = apply_haze(rgb_ann.get_data()[:, :, :3].copy(), depth_ann.get_data().reshape(args.height, args.width), weather.effective_aod, route.site.preset)
                rgb_luma = float(img.mean())
                pubs['rgb'].publish(msgs['RosImage'](
                    header=msgs['Header'](stamp=ros_stamp(ns), frame_id=FRAMES['camera_optical']),
                    height=args.height, width=args.width, encoding='rgb8', step=args.width * 3, data=img.tobytes(),
                ))
            q_od = Rot.from_matrix(wheel_odom.R).as_quat()
            loc_est = loc.step([*wheel_odom.pos.tolist(), *q_od.tolist()], pts if len(pts) else None,
                               imu_gyr_z=gyr_z_mean, rgb_luma=rgb_luma, dt=dt)
            pubs['clock'].publish(msgs['Clock'](clock=ros_stamp(ns)))
            publish_tf(pubs, msgs, ns, odom_to_mat(wheel_odom), est_to_mat(loc_est),
                       publish_odom_tf=cfg.robot.ros2.publish_odom_tf)
            publish_localization(pubs, msgs, ns, loc_est, odom_to_mat(wheel_odom), wpos, wvel)
            rclpy.spin_once(node, timeout_sec=0.0)
            t_sim += dt
            n += 1
            if n == 20:
                print('LIVE_SLAM_READY', current, 'physics=', use_physics, 'night=', is_night,
                      'fastlio_poses', len(fastlio_poses), 'loc_mode', loc_est.mode, flush=True)
        tl.stop(); weather.close(); node.destroy_node(); rclpy.shutdown()
        return

    # ---------- Headless benchmark / self-check mode ----------
    out = args.out
    rng = np.random.default_rng([100, hash(current) & 0xFFFF])
    speed = args.speed
    dt_lidar = 0.10
    warmup_s = args.warmup_s if use_ros else 0.0
    if args.check:
        drive_s = 4.0
    elif args.target_row is not None:
        drive_s = 140.0
    else:
        drive_s = (route.length / max(0.25, speed)) * (1.6 if use_physics else 1.25 if use_var_speed else 1.0)
    n_steps = int(round((warmup_s + drive_s) / dt_lidar))

    # Precompute smooth variable-speed arc-length schedule for kinematic mode.
    kin_s = [0.0]
    if not use_physics:
        cur_s = 0.0
        for step_i in range(n_steps + 2):
            t_k = step_i * dt_lidar
            v_k = variable_speed_target(cur_s, t_k, 0.0, dyn_params, variable_speed=use_var_speed, warmup_s=warmup_s)
            cur_s = min(route.length, cur_s + v_k * dt_lidar)
            kin_s.append(cur_s)
        kin_s_arr = np.asarray(kin_s, dtype=float)

    def d_at(t):
        idx = t / dt_lidar
        return float(np.interp(idx, np.arange(len(kin_s_arr)), kin_s_arr))

    if use_ros:
        # Wait up to 15 s for FAST-LIO2 to subscribe if running live.
        t_wait = time.monotonic()
        while not (pubs['lidar'].get_subscription_count() and pubs['imu'].get_subscription_count()):
            if time.monotonic() - t_wait > 15.0:
                print('WARN: no FAST-LIO2 subscriber after 15s, continuing without live LIO', flush=True)
                break
            rclpy.spin_once(node, timeout_sec=0.1)

    nav = out / 'nav' if out else None
    if nav and not disable_rgb:
        (nav / 'rgb').mkdir(parents=True, exist_ok=True)
        (nav / 'depth').mkdir(parents=True, exist_ok=True)

    clouds_f = (out / 'clouds.bin').open('wb') if (out and use_ros) else None
    frames = []
    ref_imu = []
    ref_map = []
    odom_est = []
    loc_traj = []
    loc_corrs = []
    gt_corrs = []
    loc_ms = []
    speeds_seen = []
    A = A0.copy()
    loc_est = loc.state()
    prev_d = 0.0
    t_wall0 = time.monotonic()
    pts_total = 0
    min_upright = 1.0
    target_reached = False
    target_err_m = None
    wheel_slip_samples = []
    sim_times = []  # physics clock per tick: must advance exactly dt_lidar

    for step_i in range(n_steps):
        guard()
        t_cur = step_i * dt_lidar
        ns = T0 + int(round(t_cur * 1e9))
        tag = stamp(ns)

        if physx_bot is not None:
            if t_cur < warmup_s:
                v_cmd, w_cmd, finished = 0.0, 0.0, False
            elif args.target_row is not None:
                # Closed-loop autonomous navigation using ONLY SolarParkLocalizer estimates (zero GT!).
                nav_t = loc.navigate_to_row(args.target_row, loc_est)
                v_cmd, w_cmd, _, _ = ctrl.compute_to_goal(
                    np.array([loc_est.x, loc_est.y]), loc_est.yaw, np.array(nav_t.next_wp),
                    t_cur, dt_lidar, variable_speed=use_var_speed,
                )
                finished = bool(nav_t.reached)
                if finished:
                    target_reached = True
                    target_err_m = float(np.hypot(A[0, 3] - nav_t.x_goal, A[1, 3] - nav_t.y_goal))
            else:
                v_cmd, w_cmd, finished, _ = ctrl.compute_to_route(
                    A[:2, 3], float(np.arctan2(A[1, 0], A[0, 0])),
                    route.xy, route.s, t_cur, dt_lidar, variable_speed=use_var_speed, warmup_s=warmup_s,
                )
            physx_bot.set_twist(v_cmd, w_cmd)
            prev_xy = A[:2, 3].copy()
            A, wpos, wvel, imu_sub, upright = physx_bot.step(dt_s=dt_lidar, render=True)
            min_upright = min(min_upright, upright)
            sim_times.append(float(physx_bot.world.current_time))
            d_cur = ctrl.progress_m
            actual_ds = float(np.linalg.norm(A[:2, 3] - prev_xy))
            speeds_seen.append(actual_ds / dt_lidar)
            cam_usd = A @ CAM_LOCAL
            cam_op.Set(Gf.Matrix4d(cam_usd.T.tolist()))
            if use_ros:
                lidar_op.Set(Gf.Matrix4d((A @ T(np.eye(3), T_BASE_LIDAR)).T.tolist()))
                pts = pack_lidar(lidar_ann.get_data(), rng, args.lidar_noise)
                for _ in range(4):
                    if len(pts) > 0:
                        break
                    physx_bot.world.render()  # app.update() here would step physics while the timeline plays
                    pts = pack_lidar(lidar_ann.get_data(), rng, args.lidar_noise)
                for k in range(20):
                    tk = max(0.0, t_cur - dt_lidar + (k + 1) * 0.005)
                    row_i = imu_sub[min(len(imu_sub) - 1, k // 2)]
                    acc = row_i[:3] + rng.normal(0.0, args.imu_acc_noise, 3)
                    gyr = row_i[3:6] + rng.normal(0.0, args.imu_gyr_noise, 3)
                    im = msgs['Imu'](header=msgs['Header'](stamp=ros_stamp(T0 + int(round(tk * 1e9))), frame_id=FRAMES['imu']))
                    im.linear_acceleration.x, im.linear_acceleration.y, im.linear_acceleration.z = map(float, acc)
                    im.angular_velocity.x, im.angular_velocity.y, im.angular_velocity.z = map(float, gyr)
                    pubs['imu'].publish(im)
                    wheel_odom.step_imu(gyr, 0.005, rng)
                wheel_ds, q_o = wheel_odom.step_wheels(wvel, dt_lidar, rng)
                if abs(wheel_ds) > 0.015:
                    wheel_slip_samples.append(abs(wheel_ds - actual_ds) / max(abs(wheel_ds), 1e-4))
                odom_est.append([t_cur, *wheel_odom.pos.tolist(), *q_o.tolist()])
                gyr_z_mean = float(np.mean(imu_sub[:, 5]))
            else:
                pts = np.empty(0, dtype=VELO_DTYPE)
                gyr_z_mean = 0.0
        else:
            finished = False
            if args.target_row is not None and t_cur >= warmup_s:
                nav_t = loc.navigate_to_row(args.target_row, loc_est)
                v_cmd, w_cmd, _, _ = ctrl.compute_to_goal(
                    np.array([loc_est.x, loc_est.y]), loc_est.yaw, np.array(nav_t.next_wp),
                    t_cur, dt_lidar, variable_speed=use_var_speed,
                )
                yaw_cur = float(np.arctan2(A[1, 0], A[0, 0])) + w_cmd * dt_lidar
                nx = float(A[0, 3]) + v_cmd * math.cos(yaw_cur) * dt_lidar
                ny = float(A[1, 3]) + v_cmd * math.sin(yaw_cur) * dt_lidar
                from v8.poses import basepose
                A = basepose(nx, ny, yaw_cur, route.site)
                d_cur = prev_d + abs(v_cmd) * dt_lidar
                speeds_seen.append(abs(v_cmd))
                if nav_t.reached:
                    finished = True
                    target_reached = True
                    target_err_m = float(np.hypot(A[0, 3] - nav_t.x_goal, A[1, 3] - nav_t.y_goal))
            else:
                d_cur = d_at(t_cur)
                A = route.pose(d_cur)
                speeds_seen.append(abs(d_cur - prev_d) / dt_lidar)
                if not args.check and d_cur >= route.length - 1e-3 and t_cur > warmup_s + 1.0:
                    finished = True
            move(A, d_cur)
            cam_usd = A @ CAM_LOCAL
            cam_op.Set(Gf.Matrix4d(cam_usd.T.tolist()))
            if use_ros:
                lidar_op.Set(Gf.Matrix4d((A @ T(np.eye(3), T_BASE_LIDAR)).T.tolist()))
                pts = np.empty(0, dtype=VELO_DTYPE)
                for _ in range(8):
                    app.update()
                    cand = pack_lidar(lidar_ann.get_data(), rng, args.lidar_noise)
                    if len(cand) > 0:
                        pts = cand
                        break
                gyrs = []
                for k in range(20):
                    tk = max(0.0, t_cur - dt_lidar + (k + 1) * 0.005)
                    if args.target_row is not None:
                        acc = np.array([0.0, 0.0, 9.81]) + rng.normal(0.0, args.imu_acc_noise, 3)
                        gyr = np.array([0.0, 0.0, w_cmd if t_cur >= warmup_s else 0.0]) + rng.normal(0.0, args.imu_gyr_noise, 3)
                    else:
                        acc, gyr, _ = imu_sample(route, d_at, tk, rng, args.imu_acc_noise, args.imu_gyr_noise)
                    gyrs.append(gyr[2])
                    im = msgs['Imu'](header=msgs['Header'](stamp=ros_stamp(T0 + int(round(tk * 1e9))), frame_id=FRAMES['imu']))
                    im.linear_acceleration.x, im.linear_acceleration.y, im.linear_acceleration.z = map(float, acc)
                    im.angular_velocity.x, im.angular_velocity.y, im.angular_velocity.z = map(float, gyr)
                    pubs['imu'].publish(im)
                    wheel_odom.step_imu(gyr, 0.005, rng)
                v_kin = (d_cur - prev_d) / dt_lidar
                wvel = skid_steer_wheel_rates(v_kin, float(np.mean(gyrs)), dyn_params)
                _, q_o = wheel_odom.step_wheels(wvel, dt_lidar, rng)
                wpos = wheel_odom.wheel_angles.copy()
                odom_est.append([t_cur, *wheel_odom.pos.tolist(), *q_o.tolist()])
                gyr_z_mean = float(np.mean(gyrs))
            else:
                rep.orchestrator.step(rt_subframes=3 if step_i == 0 else 1, delta_time=0, pause_timeline=True)
                pts = np.empty(0, dtype=VELO_DTYPE)
                gyr_z_mean = 0.0
            prev_d = d_cur

        # Publish LiDAR, update SolarParkLocalizer, publish REP-105 TF & JointState.
        rgb_luma = 0.0
        if out and not disable_rgb and t_cur >= warmup_s - 1e-6:
            rgb = rgb_ann.get_data()[:, :, :3].copy()
            dep = depth_ann.get_data().reshape(args.height, args.width)
            rgb = apply_haze(rgb, dep, weather.effective_aod, route.site.preset)
            rgb_luma = float(rgb.mean())
            # millimetres: the old 5000/m factor wrapped uint16 beyond 13.107 m (6.8-13.4 % of pixels)
            depth_u16 = np.where((dep > 0.04) & (dep < 25.0) & np.isfinite(dep), DEPTH_MAP_FACTOR * dep, 0.0).astype(np.uint16)
            Image.fromarray(rgb).save(nav / 'rgb' / f'{tag}.png', compress_level=1)
            Image.fromarray(depth_u16).save(nav / 'depth' / f'{tag}.png', compress_level=1)
            cam_tum = tum(cam_usd @ flip)
            frames.append(dict(
                frame=len(frames), ns=ns, tag=tag, t=round(t_cur, 4), d=round(d_cur, 4),
                xy=[round(float(A[0, 3]), 4), round(float(A[1, 3]), 4)],
                corridor=route.corridor_id(A[:2, 3]),
                nav=cam_tum, smooth=float(np.arctan2(A[1, 0], A[0, 0])),
                headland=route.corridor_id(A[:2, 3]) < 0,
            ))

        if use_ros:
            pts_total += len(pts)
            if len(pts):
                pc = msgs['PointCloud2'](
                    header=msgs['Header'](stamp=ros_stamp(ns), frame_id=FRAMES['lidar']),
                    height=1, width=len(pts), fields=msgs['fields'],
                    point_step=24, row_step=pts.nbytes, is_dense=True, data=pts.tobytes(),
                )
                pubs['lidar'].publish(pc)
                if clouds_f:
                    clouds_f.write(len(pts).to_bytes(4, 'little'))
                    clouds_f.write(pts.tobytes())
            # Update upgraded multi-modal / night-capable localizer (zero GT leakage!).
            loc_est = loc.step(odom_est[-1][1:8], pts if len(pts) else None,
                               imu_gyr_z=gyr_z_mean, rgb_luma=rgb_luma, dt=dt_lidar)
            q_loc = Rot.from_euler('z', float(loc_est.yaw)).as_quat()
            loc_traj.append([t_cur, float(loc_est.x), float(loc_est.y), float(loc_est.z), *q_loc.tolist()])
            loc_corrs.append(int(route.corridor_id(np.array([loc_est.x, loc_est.y]))))  # route numbering: the park map can index a larger park (Europe +6)
            gt_corrs.append(int(route.corridor_id(A[:2, 3])))
            loc_ms.append(float(loc_est.runtime_ms))

            pubs['clock'].publish(msgs['Clock'](clock=ros_stamp(ns)))
            publish_tf(pubs, msgs, ns, odom_to_mat(wheel_odom), est_to_mat(loc_est),
                       publish_odom_tf=cfg.robot.ros2.publish_odom_tf)
            publish_localization(pubs, msgs, ns, loc_est, odom_to_mat(wheel_odom), wpos, wvel)
            for _ in range(6):
                rclpy.spin_once(node, timeout_sec=0.004)

            rel_imu = origin_imu_inv @ (A @ T(np.eye(3), T_BASE_IMU))
            q_r = Rot.from_matrix(rel_imu[:3, :3]).as_quat()
            ref_imu.append([t_cur, *rel_imu[:3, 3].tolist(), *q_r.tolist()])
            q_m = Rot.from_matrix(A[:3, :3]).as_quat()
            ref_map.append([t_cur, *A[:3, 3].tolist(), *q_m.tolist()])

        if step_i % 100 == 0:
            print(f'STEP {step_i}/{n_steps} d={d_cur:.1f}/{route.length:.1f}m pts={pts_total} '
                  f'lio={len(fastlio_poses) if use_ros else 0} loc_corr={loc_est.corridor_id} '
                  f'loc_ms={loc_est.runtime_ms:.2f}', flush=True)
        if finished:
            print(f'ROUTE_FINISHED step={step_i} d={d_cur:.1f}m target_reached={target_reached}', flush=True)
            break

    if use_ros:
        # Drain remaining FAST-LIO2 odometry and registered cloud messages.
        for _ in range(120):
            rclpy.spin_once(node, timeout_sec=0.01)
        if args.check_switch and physx_bot is None:
            switched = []
            for target_map in ('sand', 'europe', 'agri'):
                if target_map == current:
                    continue
                pick.SetVariantSelection(target_map)
                for _ in range(8):
                    app.update()
                r2 = Route(target_map, max_length_m=6.0)
                weather.close()
                weather = Native(st, target_map, r2.site, w_args)
                A2 = r2.pose(1.0)
                move(A2, 1.0)
                cam_op.Set(Gf.Matrix4d((A2 @ CAM_LOCAL).T.tolist()))
                lidar_op.Set(Gf.Matrix4d((A2 @ T(np.eye(3), T_BASE_LIDAR)).T.tolist()))
                pts2 = np.empty(0, dtype=VELO_DTYPE)
                for _ in range(8):
                    app.update()
                    cand = pack_lidar(lidar_ann.get_data(), rng, args.lidar_noise)
                    if len(cand) > 0:
                        pts2 = cand
                        break
                assert len(pts2) > 500, f'Variant switch to {target_map} produced only {len(pts2)} LiDAR pts'
                switched.append(dict(map=target_map, lidar_pts=int(len(pts2)), route_len=round(r2.length, 2)))
                current = target_map
            print('SWITCH_CHECK_OK', json.dumps(switched), flush=True)
        tl.stop()
    if clouds_f:
        clouds_f.close()

    # Compute live localization metrics (map frame, zero alignment cheating!).
    loc_ate_m = None
    loc_wrong_row_pct = None
    if loc_traj and ref_map:
        lt = np.asarray(loc_traj)[:, 1:3]
        rt = np.asarray(ref_map)[:, 1:3]
        loc_ate_m = float(np.sqrt(np.mean(np.sum((lt - rt) ** 2, axis=1))))
        in_corr = [i for i, c in enumerate(gt_corrs) if c >= 0]
        if in_corr:
            wrong = sum(1 for i in in_corr if loc_corrs[i] >= 0 and loc_corrs[i] != gt_corrs[i])
            loc_wrong_row_pct = round(100.0 * wrong / len(in_corr), 3)

    if out:
        if nav and not disable_rgb:
            (nav / 'rgb.txt').write_text(''.join(f"{r['tag']} rgb/{r['tag']}.png\n" for r in frames))
            (nav / 'depth.txt').write_text(''.join(f"{r['tag']} depth/{r['tag']}.png\n" for r in frames))
            (nav / 'groundtruth.txt').write_text(''.join(f"{r['tag']} {' '.join(map(str, r['nav']))}\n" for r in frames))
            (out / 'frames.json').write_text(json.dumps(frames))
        if use_ros:
            np.savetxt(out / 'reference.tum', np.asarray(ref_imu))
            np.savetxt(out / 'reference_map.tum', np.asarray(ref_map))
            np.savetxt(out / 'odom.tum', np.asarray(odom_est))
            np.savetxt(out / 'localized.tum', np.asarray(loc_traj))
            if fastlio_poses:
                np.savetxt(out / 'fastlio.tum', np.asarray(fastlio_poses))
            if map_voxels:
                pts_map = np.asarray(list(map_voxels.values()), dtype=np.float32)
                write_pcd_xyzi(out / 'fastlio_map.pcd', pts_map)
        summary = dict(
            map=args.map, preset=route.site.preset, layout=route.site.hash, seed=route.site.seed,
            robot=cfg.robot.name, physics_mode='physics' if use_physics else 'kinematic',
            night_mode=is_night, rgb_disabled=disable_rgb, variable_speed=use_var_speed,
            antialiasing_op=aa_op,
            route_length_m=round(route.length, 3), speed_mps=speed, depth_map_factor=DEPTH_MAP_FACTOR,
            mounts=dict(T_BASE_CAM=T_BASE_CAM.tolist(), T_BASE_LIDAR=T_BASE_LIDAR.tolist(), T_BASE_IMU=T_BASE_IMU.tolist()),
            speed_range_mps=[round(min(speeds_seen), 3), round(max(speeds_seen), 3)] if speeds_seen else [0.0, 0.0],
            dt_s=dt_lidar, width=args.width, height=args.height, camera_K=cam_K,
            hour=weather.hour if weather.use_live else args.hour,
            aod=weather.effective_aod, cloud=weather.live_snap['active']['cloud'] if weather.live_snap else args.cloud,
            weather=args.weather, live_weather=weather.use_live,
            weather_source=weather.live_snap['source'] if weather.live_snap else 'Synthetic pvlib Ineichen clear-sky',
            weather_observed_time=weather.live_snap['observed_time'] if weather.live_snap else None,
            rgb_frames=len(frames), lidar_scans=len(ref_imu) if use_ros else 0,
            lidar_points_total=int(pts_total), fastlio_poses=len(fastlio_poses) if use_ros else 0,
            fastlio_map_points=len(map_voxels) if use_ros else 0,
            loc_ate_m=round(loc_ate_m, 4) if loc_ate_m is not None else None,
            loc_wrong_row_pct=loc_wrong_row_pct,
            loc_mean_ms=round(float(np.mean(loc_ms)), 3) if loc_ms else None,
            physx_max_cte_m=round(ctrl.max_cross_track_m, 3) if use_physics else None,
            physx_min_upright=round(min_upright, 4) if use_physics else None,
            physx_sim_dt_s=round(float(np.median(np.diff(sim_times))), 5) if len(sim_times) > 1 else None,
            physx_mean_slip=round(float(np.mean(wheel_slip_samples)), 4) if wheel_slip_samples else None,
            target_row=args.target_row,
            target_row_reached=target_reached if args.target_row is not None else None,
            target_row_err_m=round(target_err_m, 4) if target_err_m is not None else None,
            wall_s=round(time.monotonic() - t_wall0, 2),
        )
        (out / 'done.json').write_text(json.dumps(summary, indent=2))
        print('CAPTURE_DONE', json.dumps(summary), flush=True)
    else:
        assert pts_total > 1000, f'Expected RTX LiDAR points, got {pts_total}'
        print('CHECK_OK', current, 'physics=', use_physics, 'night=', is_night,
              'pts_total=', pts_total, 'fastlio_poses=', len(fastlio_poses),
              'loc_ate_m=', round(loc_ate_m, 4) if loc_ate_m is not None else None,
              'loc_wrong_row_pct=', loc_wrong_row_pct, flush=True)

    weather.close()
    if use_ros:
        node.destroy_node()
        rclpy.shutdown()


try:
    run()
except BaseException:
    traceback.print_exc()
    sys.stderr.flush()
    os._exit(1)
app.close()
