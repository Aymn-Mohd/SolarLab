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
p.add_argument('--inputs', default='data/maps/rc2/inputs.json')
p.add_argument('--lidar-noise', type=float, default=0.02, help='Gaussian range noise std (m)')
p.add_argument('--imu-acc-noise', type=float, default=0.002)
p.add_argument('--imu-gyr-noise', type=float, default=0.001)
p.add_argument('--warmup-s', type=float, default=2.0, help='Stationary IMU/LiDAR warmup for FAST-LIO2')
p.add_argument('--seed', type=int, default=100, help='Deterministic sensor RNG seed (100=dev; 0..4=sealed test)')
p.add_argument('--reverse', action='store_true', help='Traverse route in reverse direction (VPR Protocol 3)')
p.add_argument('--lateral-offset', type=float, default=0.0, help='Lateral corridor offset in metres (VPR Protocol 3 = 0.5)')
args = p.parse_args()

gui = not args.out and not args.check and not args.sweeps_only
if args.out:
    args.out.mkdir(parents=True, exist_ok=False)

app = SimulationApp(dict(
    headless=not gui,
    width=960,
    height=540,
    multi_gpu=False,
    renderer='RaytracedLighting',
    anti_aliasing=1,
    extra_args=['--/app/sensors/nv/lidar/enableMotionBVH=true'],
))

import carb, omni.kit.commands, omni.replicator.core as rep, omni.timeline, omni.usd
from isaacsim.core.utils.extensions import enable_extension
from isaacsim.core.utils.viewports import set_camera_view
from pxr import Gf, UsdGeom as U

from maps.native import Native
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
    from sensor_msgs.msg import CameraInfo, Image as RosImage, Imu, PointCloud2, PointField
    from std_msgs.msg import Header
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

    node.create_subscription(Twist, '/rover/cmd_vel', on_cmd, 10)
    node.create_subscription(Odometry, '/Odometry', on_odom, 50)
    node.create_subscription(PointCloud2, '/cloud_registered', on_cloud_reg, 20)

    pubs = dict(
        clock=node.create_publisher(Clock, '/clock', 20),
        tf=node.create_publisher(TFMessage, '/tf', 50),
        tf_static=node.create_publisher(TFMessage, '/tf_static', 10),
        lidar=node.create_publisher(PointCloud2, '/velodyne_points', 20),
        imu=node.create_publisher(Imu, '/imu/data', 200),
        rgb=node.create_publisher(RosImage, '/rover/rgb/image_raw', 10),
        depth=node.create_publisher(RosImage, '/rover/depth/image_raw', 10),
        info=node.create_publisher(CameraInfo, '/rover/rgb/camera_info', 10),
        odom=node.create_publisher(Odometry, '/rover/odom', 20),
        gt_path=node.create_publisher(RosPath, '/rover/GT_Trajectory', 10),
    )
    fields = [
        PointField(name=k, offset=i * 4, datatype=PointField.UINT16 if k == 'ring' else PointField.FLOAT32, count=1)
        for i, k in enumerate(('x', 'y', 'z', 'intensity', 'time', 'ring'))
    ]
    msgs = dict(Clock=Clock, TFMessage=TFMessage, TransformStamped=TransformStamped,
                PointCloud2=PointCloud2, Imu=Imu, RosImage=RosImage, CameraInfo=CameraInfo,
                Odometry=Odometry, RosPath=RosPath, PoseStamped=PoseStamped, Header=Header,
                fields=fields)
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


def publish_tf(pubs, msgs, ns, A, origin):
    st_t = ros_stamp(ns)
    def mk(parent, child, M):
        tr = msgs['TransformStamped']()
        tr.header.stamp, tr.header.frame_id, tr.child_frame_id = st_t, parent, child
        q = Rot.from_matrix(M[:3, :3]).as_quat()
        tr.transform.translation.x, tr.transform.translation.y, tr.transform.translation.z = map(float, M[:3, 3])
        tr.transform.rotation.x, tr.transform.rotation.y, tr.transform.rotation.z, tr.transform.rotation.w = map(float, q)
        return tr
    rel = np.linalg.inv(origin) @ A
    pubs['tf'].publish(msgs['TFMessage'](transforms=[
        mk('map', 'base_link', rel),
        mk('base_link', 'imu_link', T(np.eye(3), T_BASE_IMU)),
        mk('imu_link', 'lidar_link', T(np.eye(3), T_BASE_LIDAR - T_BASE_IMU)),
        mk('base_link', 'camera_optical', CAM_LOCAL),
    ]))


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
    move = load_rover(st)
    cam_op, cam_rp, rgb_ann, depth_ann, cam_K = make_camera(st, args.width, args.height)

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

    # Settle sensor buffers.
    A0 = route.pose(0.0)
    move(A0, 0.0)
    cam_op.Set(Gf.Matrix4d((A0 @ CAM_LOCAL).T.tolist()))
    if use_ros:
        lidar_op.Set(Gf.Matrix4d((A0 @ T(np.eye(3), T_BASE_LIDAR)).T.tolist()))
    for _ in range(10):
        app.update()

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
        gt_path_msg = msgs['RosPath']()
        gt_path_msg.header.frame_id = 'camera_init'
        origin_imu = A0 @ T(np.eye(3), T_BASE_IMU)
        while app.is_running():
            guard()
            if pick.GetVariantSelection() != current and pick.GetVariantSelection() in sites:
                current = pick.GetVariantSelection()
                route = Route(current, max_length_m=args.max_length)
                weather.close()
                weather = Native(st, current, route.site, w_args)
                t_sim = 0.0; d_cur = 0.0; n = 0
                A0 = route.pose(0.0); origin_imu = A0 @ T(np.eye(3), T_BASE_IMU)
                move(A0, 0.0); look(A0)
                gt_path_msg.poses.clear()
                print('MAP_SWITCH', current, flush=True)
            dt = 0.1
            if time.monotonic() - cmd_state['last'] < 0.5:
                v_cmd = cmd_state['v']
            else:
                v_cmd = 0.0 if t_sim < args.warmup_s else args.speed
            d_prev = d_cur
            d_cur = (d_cur + v_cmd * dt) % route.length
            weather.update(t_sim)
            A = route.pose(d_cur)
            move(A, d_cur)
            cam_op.Set(Gf.Matrix4d((A @ CAM_LOCAL).T.tolist()))
            lidar_op.Set(Gf.Matrix4d((A @ T(np.eye(3), T_BASE_LIDAR)).T.tolist()))
            app.update()
            ns = T0 + int(round(t_sim * 1e9))
            # Publish 20 IMU samples across this 0.1 s step.
            d_fn = lambda tau: max(0.0, d_prev + v_cmd * (tau - t_sim))
            for k in range(20):
                tk = t_sim - dt + (k + 1) * (dt / 20.0)
                acc, gyr, _ = imu_sample(route, d_fn, max(0.0, tk), rng, args.imu_acc_noise, args.imu_gyr_noise)
                im = msgs['Imu'](header=msgs['Header'](stamp=ros_stamp(T0 + int(round(max(0.0, tk) * 1e9))), frame_id='imu_link'))
                im.linear_acceleration.x, im.linear_acceleration.y, im.linear_acceleration.z = map(float, acc)
                im.angular_velocity.x, im.angular_velocity.y, im.angular_velocity.z = map(float, gyr)
                pubs['imu'].publish(im)
            pts = pack_lidar(lidar_ann.get_data(), rng, args.lidar_noise)
            if len(pts):
                pc = msgs['PointCloud2'](
                    header=msgs['Header'](stamp=ros_stamp(ns), frame_id='lidar_link'),
                    height=1, width=len(pts), fields=msgs['fields'],
                    point_step=24, row_step=pts.nbytes, is_dense=True, data=pts.tobytes(),
                )
                pubs['lidar'].publish(pc)
            img = apply_haze(rgb_ann.get_data()[:, :, :3].copy(), depth_ann.get_data().reshape(args.height, args.width), args.aod, route.site.preset)
            pubs['rgb'].publish(msgs['RosImage'](
                header=msgs['Header'](stamp=ros_stamp(ns), frame_id='camera_optical'),
                height=args.height, width=args.width, encoding='rgb8', step=args.width * 3, data=img.tobytes(),
            ))
            pubs['clock'].publish(msgs['Clock'](clock=ros_stamp(ns)))
            publish_tf(pubs, msgs, ns, A, A0)
            rclpy.spin_once(node, timeout_sec=0.0)
            t_sim += dt
            n += 1
            if n == 20:
                print('LIVE_SLAM_READY', current, 'fastlio_poses', len(fastlio_poses), flush=True)
        tl.stop(); weather.close(); node.destroy_node(); rclpy.shutdown()
        return

    # ---------- Headless benchmark / self-check mode ----------
    out = args.out
    rng = np.random.default_rng([int(args.seed), sum(ord(c) for c in current)])
    speed = args.speed
    dt = args.step_m / speed  # default 0.10 m / 0.5 m/s = 0.20 s (5 Hz) or 0.05 m / 0.5 = 0.10 s (10 Hz)
    # Use 10 Hz LiDAR ticks (dt_lidar = 0.10 s) so FAST-LIO2 matches scan_rate=10 exactly.
    dt_lidar = 0.10
    drive_s = 4.0 if args.check else (route.length / speed)
    warmup_s = args.warmup_s if use_ros else 0.0
    n_steps = int(round((warmup_s + drive_s) / dt_lidar))

    def d_at(t):
        if t <= warmup_s:
            return 0.0
        # Smooth 1.0 s acceleration ramp from 0 to `speed` so IMU has no infinite impulse.
        u = t - warmup_s
        if u < 1.0:
            return 0.5 * speed * u * u
        return min(route.length, 0.5 * speed + speed * (u - 1.0))

    if use_ros:
        # Wait up to 15 s for FAST-LIO2 to subscribe if running live.
        t_wait = time.monotonic()
        while not (pubs['lidar'].get_subscription_count() and pubs['imu'].get_subscription_count()):
            if time.monotonic() - t_wait > 15.0:
                print('WARN: no FAST-LIO2 subscriber after 15s, continuing without live LIO', flush=True)
                break
            rclpy.spin_once(node, timeout_sec=0.1)

    nav = out / 'nav' if out else None
    if nav:
        (nav / 'rgb').mkdir(parents=True, exist_ok=True)
        (nav / 'depth').mkdir(parents=True, exist_ok=True)

    clouds_f = (out / 'clouds.bin').open('wb') if (out and use_ros) else None
    frames = []
    ref_imu = []
    odom_est = []
    pos_o = np.zeros(3)
    R_o = np.eye(3)
    prev_d = 0.0
    origin_A = route.pose(0.0)
    origin_imu = origin_A @ T(np.eye(3), T_BASE_IMU)
    origin_imu_inv = np.linalg.inv(origin_imu)
    t_wall0 = time.monotonic()
    pts_total = 0

    for step_i in range(n_steps):
        guard()
        t_cur = step_i * dt_lidar
        d_raw = d_at(t_cur)
        d_cur = (route.length - d_raw) if args.reverse else d_raw
        A = route.pose(d_cur, offset=args.lateral_offset, reverse=args.reverse)
        move(A, d_cur)
        cam_usd = A @ CAM_LOCAL
        cam_op.Set(Gf.Matrix4d(cam_usd.T.tolist()))
        if use_ros:
            lidar_op.Set(Gf.Matrix4d((A @ T(np.eye(3), T_BASE_LIDAR)).T.tolist()))

        # Step renderer & RTX LiDAR (default 60 FPS timeline = 6 ticks per 10 Hz OS1 rotation).
        if use_ros:
            pts = np.empty(0, dtype=VELO_DTYPE)
            for _ in range(8):
                app.update()
                cand = pack_lidar(lidar_ann.get_data(), rng, args.lidar_noise)
                if len(cand) > 0:
                    pts = cand
                    break
        else:
            rep.orchestrator.step(rt_subframes=3 if step_i == 0 else 1, delta_time=0, pause_timeline=True)

        ns = T0 + int(round(t_cur * 1e9))
        tag = stamp(ns)

        # Publish 200 Hz IMU (20 samples over [t_cur - 0.1, t_cur]) + 10 Hz RTX LiDAR to live FAST-LIO2.
        if use_ros:
            for k in range(20):
                tk = max(0.0, t_cur - dt_lidar + (k + 1) * 0.005)
                acc, gyr, _ = imu_sample(route, d_at, tk, rng, args.imu_acc_noise, args.imu_gyr_noise)
                im = msgs['Imu'](header=msgs['Header'](stamp=ros_stamp(T0 + int(round(tk * 1e9))), frame_id='imu_link'))
                im.linear_acceleration.x, im.linear_acceleration.y, im.linear_acceleration.z = map(float, acc)
                im.angular_velocity.x, im.angular_velocity.y, im.angular_velocity.z = map(float, gyr)
                pubs['imu'].publish(im)
                if k % 5 == 4:
                    rclpy.spin_once(node, timeout_sec=0.001)
                # Integrate all 20 IMU gyro substeps (200 Hz, 0.005 s) into wheel+gyro dead-reckoning.
                R_o = R_o @ Rot.from_rotvec(gyr * 0.005).as_matrix()
                if k == 19:
                    ds = (d_cur - prev_d) * (1.0 + rng.normal(0.0, 0.005))
                    pos_o = pos_o + R_o[:, 0] * ds
                    q_o = Rot.from_matrix(R_o).as_quat()
                    odom_est.append([t_cur, *pos_o.tolist(), *q_o.tolist()])
            prev_d = d_cur
            pts_total += len(pts)
            if len(pts):
                pc = msgs['PointCloud2'](
                    header=msgs['Header'](stamp=ros_stamp(ns), frame_id='lidar_link'),
                    height=1, width=len(pts), fields=msgs['fields'],
                    point_step=24, row_step=pts.nbytes, is_dense=True, data=pts.tobytes(),
                )
                pubs['lidar'].publish(pc)
                if clouds_f:
                    clouds_f.write(len(pts).to_bytes(4, 'little'))
                    clouds_f.write(pts.tobytes())
            pubs['clock'].publish(msgs['Clock'](clock=ros_stamp(ns)))
            publish_tf(pubs, msgs, ns, A, origin_A)
            # B4 fix: wait briefly for FAST-LIO2 to consume each scan before publishing the next.
            prev_lio_n = len(fastlio_poses)
            t_spin0 = time.monotonic()
            while len(fastlio_poses) == prev_lio_n and (time.monotonic() - t_spin0) < (0.15 if t_cur >= warmup_s else 0.025):
                rclpy.spin_once(node, timeout_sec=0.004)

            # Reference IMU pose in camera_init (initial IMU) frame for direct ATE comparison with FAST-LIO2.
            rel_imu = origin_imu_inv @ (A @ T(np.eye(3), T_BASE_IMU))
            q_r = Rot.from_matrix(rel_imu[:3, :3]).as_quat()
            ref_imu.append([t_cur, *rel_imu[:3, 3].tolist(), *q_r.tolist()])

        # Record RGB-D frames after stationary warmup (so visual SLAM starts cleanly on motion).
        if out and t_cur >= warmup_s - 1e-6:
            rgb = rgb_ann.get_data()[:, :, :3].copy()
            dep = depth_ann.get_data().reshape(args.height, args.width)
            rgb = apply_haze(rgb, dep, args.aod, route.site.preset)
            depth_u16 = np.where((dep > 0.04) & (dep < 13.0) & np.isfinite(dep), np.clip(5000.0 * dep, 0.0, 65535.0), 0.0).astype(np.uint16)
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

        if step_i % 100 == 0:
            print(f'STEP {step_i}/{n_steps} d={d_cur:.1f}/{route.length:.1f}m pts={pts_total} lio={len(fastlio_poses) if use_ros else 0}', flush=True)

    if use_ros:
        # Drain remaining FAST-LIO2 odometry and registered cloud messages.
        for _ in range(120):
            rclpy.spin_once(node, timeout_sec=0.01)
        if args.check_switch:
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

    if out:
        (nav / 'rgb.txt').write_text(''.join(f"{r['tag']} rgb/{r['tag']}.png\n" for r in frames))
        (nav / 'depth.txt').write_text(''.join(f"{r['tag']} depth/{r['tag']}.png\n" for r in frames))
        (nav / 'groundtruth.txt').write_text(''.join(f"{r['tag']} {' '.join(map(str, r['nav']))}\n" for r in frames))
        (out / 'frames.json').write_text(json.dumps(frames))
        if use_ros:
            np.savetxt(out / 'reference.tum', np.asarray(ref_imu))
            np.savetxt(out / 'odom.tum', np.asarray(odom_est))
            if fastlio_poses:
                np.savetxt(out / 'fastlio.tum', np.asarray(fastlio_poses))
            if map_voxels:
                pts_map = np.asarray(list(map_voxels.values()), dtype=np.float32)
                write_pcd_xyzi(out / 'fastlio_map.pcd', pts_map)
        summary = dict(
            map=args.map, preset=route.site.preset, layout=route.site.hash, seed=int(args.seed), reverse=bool(args.reverse), lateral_offset_m=float(args.lateral_offset),
            route_length_m=round(route.length, 3), speed_mps=speed, dt_s=dt_lidar,
            width=args.width, height=args.height, camera_K=cam_K,
            hour=args.hour, aod=args.aod, cloud=args.cloud, weather=args.weather,
            rgb_frames=len(frames), lidar_scans=n_steps if use_ros else 0,
            lidar_points_total=int(pts_total), fastlio_poses=len(fastlio_poses) if use_ros else 0,
            fastlio_map_points=len(map_voxels) if use_ros else 0,
            wall_s=round(time.monotonic() - t_wall0, 2),
        )
        (out / 'done.json').write_text(json.dumps(summary, indent=2))
        print('CAPTURE_DONE', json.dumps(summary), flush=True)
    else:
        assert pts_total > 1000, f'Expected RTX LiDAR points, got {pts_total}'
        print('CHECK_OK', current, 'pts_total=', pts_total, 'fastlio_poses=', len(fastlio_poses), 'map_pts=', len(map_voxels), flush=True)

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
