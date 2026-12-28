"""Isaac Sim 5.1 runtime of SolarLab's drone (UAV Kestrel 7) on the sand, europe and agri maps.

The airframe, an RTX 3D lidar and an RGB-D camera fly in the real USD map; control comes from MAVLink,
ROS 2 or the built-in survey. Launch with:  bash studio/isaac-drone.sh sand --ros2 --rviz
"""
from __future__ import annotations

import argparse
import collections
import json
import math
import os
import sys
import time
import traceback
from pathlib import Path
from typing import Optional, Sequence

import numpy as np
from scipy.spatial.transform import Rotation

from maps.config_schema import UavRobotConfig, load_config
from maps.drone.flight import DT, REST_Z, Drone
from maps.drone.world import from_site
from maps.ros2_schema import ROTOR_JOINTS, UAV_FRAMES, UAV_TOPICS, build_tf_spec, qos_profile

FRAME_STEPS = 20  # physics steps per rendered frame: 0.1 s, exactly one turn of the lidar
CLOUD_DTYPE = np.dtype([('x', '<f4'), ('y', '<f4'), ('z', '<f4'), ('intensity', '<f4'), ('time', '<f4'), ('ring', '<u2'), ('pad', '<u2')])


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description='SolarLab drone in Isaac Sim 5.1')
    ap.add_argument('stage', type=Path, help='Path to SolarLab-Maps.usda')
    ap.add_argument('--map', required=True, choices=['sand', 'europe', 'agri'])
    ap.add_argument('--config', default='configs/solarlab_drone.yaml')
    ap.add_argument('--survey', action='store_true', help='Arm and fly the built-in survey (default with --out and --check)')
    ap.add_argument('--mavlink', default=None, help="pymavlink URL (default udpout:127.0.0.1:14550), or 'off'")
    ap.add_argument('--ros2', action='store_true', help='Publish ROS 2 topics and accept cmd_vel, goal_pose, command')
    ap.add_argument('--no-rsp', action='store_true', help='Publish the static sensor TF without robot_state_publisher')
    ap.add_argument('--view', choices=['chase', 'overview'], default='chase', help='GUI viewport camera')
    ap.add_argument('--headless', action='store_true', help='No window; run until --max-time (for MAVLink or ROS 2 clients)')
    ap.add_argument('--max-time', type=float, default=None, help='Seconds of flight time (default: 240 headless, unlimited GUI)')
    ap.add_argument('--check', action='store_true', help='Short headless self-check: take off, scan, land')
    ap.add_argument('--out', type=Path, default=None, help='Headless run that writes a summary, the trajectory and stills')
    ap.add_argument('--stills', type=float, nargs='*', default=[], metavar='T', help='With --out: 1920x1080 pictures and the raw lidar and RGB-D data at these times')
    ap.add_argument('--seed', type=int, default=100)
    ap.add_argument('--aa', choices=['fxaa', 'dlss', 'dlaa'], default=None)
    ap.add_argument('--hour', type=int, choices=range(24), default=12)
    ap.add_argument('--aod', type=float, default=0.05)
    ap.add_argument('--cloud', type=float, default=0.0)
    ap.add_argument('--wind', type=float, default=0.4)
    ap.add_argument('--rain', type=float, default=0.0)
    ap.add_argument('--night', action='store_true')
    ap.add_argument('--weather', choices=['live', 'clean', 'dust', 'wash'], default='clean')
    ap.add_argument('--live-weather', action='store_true')
    ap.add_argument('--live-hour', type=int, choices=range(24), default=None)
    ap.add_argument('--inputs', default='data/maps/rc3/inputs.json')
    return ap.parse_args(argv)


def pack_cloud(data: dict, rng, noise: float, range_min: float, range_max: float) -> np.ndarray:
    """RTX lidar scan buffer -> x y z intensity time ring points (the layout FAST-LIO2 reads)."""
    pts = np.asarray(data.get('data', np.empty((0, 3))), dtype=np.float32).reshape(-1, 3)
    dist = np.linalg.norm(pts, axis=1)
    ok = np.isfinite(dist) & (dist >= range_min) & (dist <= range_max)  # range_min also drops the drone itself
    pts, dist = pts[ok], dist[ok]
    out = np.zeros(len(pts), dtype=CLOUD_DTYPE)
    if not len(pts):
        return out
    if noise > 0:
        pts = pts * ((dist + rng.normal(0.0, noise, len(dist))) / dist)[:, None]
    azimuth = np.arctan2(pts[:, 1], pts[:, 0])
    elevation = np.degrees(np.arctan2(pts[:, 2], np.hypot(pts[:, 0], pts[:, 1])))
    intensity = np.asarray(data.get('intensity', ()), dtype=np.float32)
    out['x'], out['y'], out['z'] = pts.T
    out['intensity'] = intensity[ok] if len(intensity) == len(ok) else 1.0
    out['time'] = (azimuth + np.pi) / (2 * np.pi) * 0.1
    out['ring'] = np.clip(np.round((elevation + 44.5) / 89.0 * 127), 0, 127)  # OS0 REV7: 128 channels, -44.5 to 44.5 deg
    return out


def blind_degrees(cloud: np.ndarray) -> int:
    """Degrees of azimuth without a single return: a partial scan shows up here."""
    if not len(cloud):
        return 360
    bins = ((np.degrees(np.arctan2(cloud['y'], cloud['x'])) + 180) // 10).astype(int) % 36
    return 10 * (36 - len(np.unique(bins)))


def look_at(eye, target) -> np.ndarray:
    """Orientation (x, y, z, w) of a USD camera (-Z forward, +Y up) at `eye` looking at `target`."""
    z = np.asarray(eye, float) - np.asarray(target, float)
    z /= np.linalg.norm(z)
    x = np.cross([0.0, 0.0, 1.0], z)
    x = x / np.linalg.norm(x) if np.linalg.norm(x) > 1e-6 else np.array([1.0, 0.0, 0.0])
    return Rotation.from_matrix(np.column_stack([x, np.cross(z, x), z])).as_quat()


def chase_poses(pos, heading) -> dict:
    """(eye, target) of the outside cameras, relative to the drone's heading."""
    fwd = np.array([math.cos(heading), math.sin(heading), 0.0])
    side, up = np.array([-fwd[1], fwd[0], 0.0]), np.array([0.0, 0.0, 1.0])
    return dict(chase=(pos - fwd * 1.7 + side * 0.45 + up * 0.75, pos + fwd * 0.9 - up * 0.2),
                close=(pos + fwd * 0.62 - side * 0.52 + up * 0.28, pos + up * 0.02),
                wide=(pos - fwd * 6.0 + side * 4.5 + up * 3.0, pos + fwd * 3.0 - up * 1.0))


def material(stage, prim, path, color, roughness=0.6):
    from pxr import Gf, Sdf, UsdShade

    mat = UsdShade.Material.Define(stage, path)
    shader = UsdShade.Shader.Define(stage, f'{path}/Shader')
    shader.CreateIdAttr('UsdPreviewSurface')
    shader.CreateInput('diffuseColor', Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(*color))
    shader.CreateInput('roughness', Sdf.ValueTypeNames.Float).Set(float(roughness))
    mat.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(), 'surface')
    UsdShade.MaterialBindingAPI.Apply(prim).Bind(mat)


def landing_pad(stage, xy, ground_z: float, thickness: float):
    """A round dark pad with a white ring and H; its top is where the drone's feet rest."""
    from pxr import Gf, UsdGeom

    def disc(name, radius, z, height, color):
        # A 96-sided mesh: RTX draws UsdGeom.Cylinder as a coarse polygon.
        a = np.arange(96) * 2 * np.pi / 96
        ring = np.column_stack([xy[0] + radius * np.cos(a), xy[1] + radius * np.sin(a)])
        points = [Gf.Vec3f(float(x), float(y), float(z + dz)) for dz in (-height / 2, height / 2) for x, y in ring]
        faces = [[*range(96, 192)], [*range(95, -1, -1)]] + [[i, (i + 1) % 96, (i + 1) % 96 + 96, i + 96] for i in range(96)]
        mesh = UsdGeom.Mesh.Define(stage, f'/World/LandingPad/{name}')
        mesh.CreateSubdivisionSchemeAttr('none')
        mesh.CreatePointsAttr(points)
        mesh.CreateFaceVertexCountsAttr([len(f) for f in faces])
        mesh.CreateFaceVertexIndicesAttr([i for f in faces for i in f])
        material(stage, mesh.GetPrim(), f'/World/LandingPad/Looks/{name}', color)

    UsdGeom.Xform.Define(stage, '/World/LandingPad')
    top = ground_z + thickness
    disc('base', 0.75, ground_z + thickness / 2, thickness, (0.05, 0.055, 0.065))
    disc('ring', 0.66, top, 0.002, (0.85, 0.85, 0.82))
    disc('middle', 0.58, top + 0.001, 0.002, (0.05, 0.055, 0.065))
    for name, x, y, sx, sy in [('left', 0, 0.16, 0.5, 0.08), ('right', 0, -0.16, 0.5, 0.08), ('bar', 0, 0, 0.08, 0.24)]:
        c = UsdGeom.Cube.Define(stage, f'/World/LandingPad/{name}')
        c.CreateSizeAttr(1.0)
        c.AddTranslateOp().Set(Gf.Vec3d(float(xy[0]) + x, float(xy[1]) + y, top + 0.002))
        c.AddScaleOp().Set(Gf.Vec3f(sx, sy, 0.002))
        material(stage, c.GetPrim(), f'/World/LandingPad/Looks/{name}', (0.9, 0.9, 0.87))


class Ros2:
    """Publishers for UAV_TOPICS and the three command subscriptions."""

    def __init__(self, app, cfg, drone, static_tf: bool):
        from isaacsim.core.utils.extensions import enable_extension

        assert enable_extension('isaacsim.ros2.bridge'), 'the ROS 2 bridge did not load'
        app.update()
        import rclpy
        from builtin_interfaces.msg import Time
        from geometry_msgs.msg import PoseStamped, TransformStamped, Twist
        from nav_msgs.msg import Odometry, Path as RosPath
        from rosgraph_msgs.msg import Clock
        from sensor_msgs.msg import BatteryState, CameraInfo, Image, Imu, JointState, NavSatFix, PointCloud2, PointField, Range
        from std_msgs.msg import Header, String
        from tf2_msgs.msg import TFMessage

        self.m = dict(Time=Time, PoseStamped=PoseStamped, TransformStamped=TransformStamped, Odometry=Odometry, Path=RosPath,
                      Clock=Clock, BatteryState=BatteryState, CameraInfo=CameraInfo, Image=Image, Imu=Imu, JointState=JointState,
                      NavSatFix=NavSatFix, PointCloud2=PointCloud2, Range=Range, Header=Header, String=String, TFMessage=TFMessage)
        self.rclpy, self.drone, self.cfg = rclpy, drone, cfg
        rclpy.init()
        self.node = rclpy.create_node('solarlab_drone')
        kinds = dict(clock=('Clock', 'clock'), tf=('TFMessage', 'tf'), tf_static=('TFMessage', 'static'), imu=('Imu', 'imu'),
                     lidar=('PointCloud2', 'lidar'), rgb=('Image', 'sensor'), depth=('Image', 'sensor'),
                     camera_info=('CameraInfo', 'sensor'), altimeter=('Range', 'sensor'), gps=('NavSatFix', 'sensor'),
                     battery=('BatteryState', 'sensor'), odom=('Odometry', 'sensor'), path=('Path', 'sensor'),
                     state=('String', 'sensor'), joint_states=('JointState', 'sensor'))
        self.pub = {k: self.node.create_publisher(self.m[t], UAV_TOPICS[k], qos_profile(q)) for k, (t, q) in kinds.items()}
        self.node.create_subscription(Twist, UAV_TOPICS['cmd_vel'], self.on_twist, 10)
        self.node.create_subscription(PoseStamped, UAV_TOPICS['goal_pose'], self.on_goal, 10)
        self.node.create_subscription(String, UAV_TOPICS['command'], self.on_command, 10)
        self.fields = [PointField(name=k, offset=4 * i, datatype=PointField.UINT16 if k == 'ring' else PointField.FLOAT32, count=1)
                       for i, k in enumerate(('x', 'y', 'z', 'intensity', 'time', 'ring'))]
        self.path = []
        tfs = [self.transform(0, UAV_FRAMES['map'], UAV_FRAMES['odom'], (0, 0, drone.world.ground_z), (0, 0, 0, 1))]
        if static_tf:
            tfs += [self.transform(0, t['parent'], t['child'], t['xyz'], t['quat']) for t in build_tf_spec(cfg)]
        self.pub['tf_static'].publish(TFMessage(transforms=tfs))

    def on_twist(self, msg):
        self.drone.set_velocity(msg.linear.x, msg.linear.y, msg.linear.z, msg.angular.z)

    def on_goal(self, msg):
        p, q = msg.pose.position, msg.pose.orientation
        yaw = None if (q.x, q.y, q.z, q.w) in ((0, 0, 0, 0), (0, 0, 0, 1)) else math.atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y ** 2 + q.z ** 2))
        self.drone.goto(p.x, p.y, p.z, yaw)

    def on_command(self, msg):
        d = self.drone
        action = {'arm': d.arm, 'disarm': d.disarm, 'takeoff': d.takeoff, 'hold': d.hold, 'land': d.land, 'rtl': d.rtl,
                  'survey': lambda: d.arm() and d.start_mission(d.survey())}.get(msg.data.strip().lower())
        d._say(f'ros command {msg.data!r} {"accepted" if action and action() else "refused"}')

    def stamp(self, t):
        ns = int(round(t * 1e9))
        return self.m['Time'](sec=ns // 10**9, nanosec=ns % 10**9)

    def header(self, t, frame):
        return self.m['Header'](stamp=self.stamp(t), frame_id=frame)

    def transform(self, t, parent, child, xyz, quat):
        tf = self.m['TransformStamped'](header=self.header(t, parent), child_frame_id=child)
        v, q = tf.transform.translation, tf.transform.rotation
        v.x, v.y, v.z = map(float, xyz)
        q.x, q.y, q.z, q.w = map(float, quat)
        return tf

    def step(self):
        """200 Hz: clock and IMU."""
        d = self.drone
        self.pub['clock'].publish(self.m['Clock'](clock=self.stamp(d.t)))
        acc, gyr = d.imu()
        msg = self.m['Imu'](header=self.header(d.t, UAV_FRAMES['imu']))
        msg.orientation_covariance[0] = -1.0  # no orientation estimate
        a, w = msg.linear_acceleration, msg.angular_velocity
        a.x, a.y, a.z = map(float, acc)
        w.x, w.y, w.z = map(float, gyr)
        self.pub['imu'].publish(msg)

    def frame(self, cloud, rgb, depth, K, lat, lon):
        """10 Hz: everything else."""
        d, m, t = self.drone, self.m, self.drone.t
        odom = m['Odometry'](header=self.header(t, UAV_FRAMES['odom']), child_frame_id=UAV_FRAMES['base_link'])
        p, q, v, w = odom.pose.pose.position, odom.pose.pose.orientation, odom.twist.twist.linear, odom.twist.twist.angular
        p.x, p.y, p.z = map(float, d.pos)
        q.x, q.y, q.z, q.w = map(float, d.quat)
        v.x, v.y, v.z = map(float, d.rotation.T @ d.vel)
        w.x, w.y, w.z = map(float, d.omega)
        self.pub['odom'].publish(odom)
        self.pub['tf'].publish(m['TFMessage'](transforms=[self.transform(t, UAV_FRAMES['odom'], UAV_FRAMES['base_link'], d.pos, d.quat)]))
        pose = m['PoseStamped'](header=odom.header, pose=odom.pose.pose)
        self.path = self.path[-1199:] + [pose]
        self.pub['path'].publish(m['Path'](header=odom.header, poses=self.path))
        if len(cloud):
            self.pub['lidar'].publish(m['PointCloud2'](
                header=self.header(t, UAV_FRAMES['lidar']), height=1, width=len(cloud), fields=self.fields,
                point_step=CLOUD_DTYPE.itemsize, row_step=cloud.nbytes, is_dense=True, data=cloud.tobytes()))
        if rgb is not None:
            h, wd = rgb.shape[:2]
            head = self.header(t, UAV_FRAMES['camera_optical'])
            self.pub['rgb'].publish(m['Image'](header=head, height=h, width=wd, encoding='rgb8', step=wd * 3, data=rgb.tobytes()))
            self.pub['depth'].publish(m['Image'](header=head, height=h, width=wd, encoding='32FC1', step=wd * 4,
                                                 data=np.ascontiguousarray(depth, dtype=np.float32).tobytes()))
            self.pub['camera_info'].publish(m['CameraInfo'](
                header=head, height=h, width=wd, distortion_model='plumb_bob', d=[0.0] * 5, k=K,
                r=[1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0], p=[K[0], 0.0, K[2], 0.0, 0.0, K[4], K[5], 0.0, 0.0, 0.0, 1.0, 0.0]))
        alt, a = d.altimeter(), self.cfg.robot.sensors.altimeter
        self.pub['altimeter'].publish(m['Range'](header=self.header(t, a.frame_id), radiation_type=1, field_of_view=0.035,
                                                 min_range=a.range_min, max_range=a.range_max, range=float(alt) if alt else math.inf))
        e = d.gnss()
        fix = m['NavSatFix'](header=self.header(t, UAV_FRAMES['gnss']), latitude=lat + float(e[1]) / 111320.0,
                             longitude=lon + float(e[0]) / (111320.0 * math.cos(math.radians(lat))), altitude=float(e[2] + d.world.ground_z))
        fix.position_covariance = [0.16, 0.0, 0.0, 0.0, 0.16, 0.0, 0.0, 0.0, 0.64]
        fix.position_covariance_type = 2
        self.pub['gps'].publish(fix)
        self.pub['battery'].publish(m['BatteryState'](header=self.header(t, UAV_FRAMES['base_link']),
                                                      percentage=float(d.battery_fraction), voltage=19.8 + 5.4 * d.battery_fraction, present=True))
        self.pub['state'].publish(m['String'](data=json.dumps(dict(mode=d.mode, armed=d.armed, landed=d.landed, crashed=d.crashed))))
        joints = m['JointState'](header=self.header(t, UAV_FRAMES['base_link']), name=list(ROTOR_JOINTS))
        speeds = d.rotor_speeds * self.cfg.robot.drive.spin_dirs
        joints.position = [float(x) for x in np.mod(speeds * t, 2 * math.pi)]  # robot_state_publisher needs positions
        joints.velocity = [float(x) for x in speeds]
        self.pub['joint_states'].publish(joints)

    def spin(self):
        for _ in range(8):
            self.rclpy.spin_once(self.node, timeout_sec=0.0)

    def close(self):
        self.node.destroy_node()
        self.rclpy.try_shutdown()  # Ctrl+C may already have shut the context down


def run_isaac_drone(args: argparse.Namespace) -> int:
    cfg = load_config(args.config, map_override=args.map)
    if not isinstance(cfg.robot, UavRobotConfig):
        raise SystemExit(f'Expected a quadrotor robot profile, got {cfg.robot.name!r}')
    if args.night:
        args.hour = 22
    batch = args.check or args.out is not None
    gui = not (batch or args.headless)
    if args.out is not None:
        args.out.mkdir(parents=True, exist_ok=True)

    from isaacsim import SimulationApp

    app = SimulationApp(dict(
        headless=not gui, width=cfg.scenario.rendering.width, height=cfg.scenario.rendering.height, multi_gpu=False,
        renderer='RaytracedLighting',
        anti_aliasing={'fxaa': 1, 'dlss': 3, 'dlaa': 4}[args.aa] if args.aa else cfg.scenario.rendering.antialiasing_op,
        extra_args=['--/app/sensors/nv/lidar/enableMotionBVH=true'],
    ))
    native = ros = link = None
    try:
        import carb
        import omni.kit.commands
        import omni.replicator.core as rep
        import omni.timeline
        import omni.usd
        from isaacsim.core.utils.viewports import set_camera_view
        from PIL import Image
        from pxr import Gf, Usd, UsdGeom, Vt

        from maps.drone import airframe
        from maps.live_weather import SITES
        from maps.native import Native
        from maps.routes import load_site

        context = omni.usd.get_context()
        assert context.open_stage(str(args.stage)), f'Failed to open stage {args.stage}'
        stage = context.get_stage()
        world_prim = stage.GetPrimAtPath('/World')
        if world_prim and world_prim.GetVariantSets().HasVariantSet('map'):
            world_prim.GetVariantSets().GetVariantSet('map').SetVariantSelection(args.map)
        app.update()

        site = load_site(args.map)
        if Path(args.inputs).is_file():
            native = Native(stage, args.map, site, args)
        world = from_site(site)
        drone = Drone(cfg.robot, world, seed=args.seed, wind=(args.wind, -0.15 * args.wind, 0.0))
        s = cfg.robot.sensors
        lat, lon = SITES[args.map]['lat'], SITES[args.map]['lon']
        rng = np.random.default_rng(args.seed)

        # Airframe under one pose; the drone frame's origin is the simulator's body frame.
        root = UsdGeom.Xform.Define(stage, '/World/Drone')
        move, turn = root.AddTranslateOp(), root.AddOrientOp()
        textures = (args.out or Path('runs/drone')) / 'textures'
        rotor_ops = airframe.spawn(stage, '/World/Drone', cfg.robot, textures)
        foot = min(float(p.points[:, 2].min()) for p in airframe.build(cfg.robot) if p.group == 'body')
        landing_pad(stage, world.pad_xy, world.ground_z, REST_Z + foot)

        # RGB-D camera on the nose, pitched down.
        c = s.camera
        camera = UsdGeom.Camera.Define(stage, '/World/Drone/CameraSensor')
        camera.CreateFocalLengthAttr(c.focal_mm)
        camera.CreateHorizontalApertureAttr(c.aperture_mm)
        camera.CreateVerticalApertureAttr(c.aperture_mm * c.height / c.width)
        camera.CreateClippingRangeAttr((0.1, 300.0))  # past the drone's own lens glass
        camera.AddTranslateOp().Set(Gf.Vec3d(*c.xyz))
        camera.AddRotateXYZOp().Set(Gf.Vec3f(90.0 + float(c.pitch_deg), 0.0, -90.0))
        fx = c.width * c.focal_mm / c.aperture_mm
        K = [fx, 0.0, (c.width - 1) / 2, 0.0, fx, (c.height - 1) / 2, 0.0, 0.0, 1.0]
        product = rep.create.render_product('/World/Drone/CameraSensor', (c.width, c.height))
        rgb_annot = rep.AnnotatorRegistry.get_annotator('rgb')
        depth_annot = rep.AnnotatorRegistry.get_annotator('distance_to_image_plane')
        rgb_annot.attach([product])
        depth_annot.attach([product])

        # RTX lidar on its own rig, posed with the drone every frame.
        rig = UsdGeom.Xform.Define(stage, '/World/DroneLidarRig')
        rig_pose = rig.AddTransformOp()
        _, lidar = omni.kit.commands.execute(
            'IsaacSensorCreateRtxLidar', path='/World/DroneLidarRig/Lidar', parent=None,
            config=s.lidar.config, variant=s.lidar.variant, translation=(0.0, 0.0, 0.0), orientation=Gf.Quatd(1, 0, 0, 0))
        # The command also references the vendor's housing; the airframe already models the lidar.
        for prim in Usd.PrimRange(rig.GetPrim()):
            if prim.IsA(UsdGeom.Gprim):
                UsdGeom.Imageable(prim).MakeInvisible()
        lidar_product = rep.create.render_product(lidar.GetPath(), [1, 1])
        lidar_annot = rep.AnnotatorRegistry.get_annotator('IsaacCreateRTXLidarScanBuffer')
        lidar_annot.initialize(outputAzimuth=True, outputElevation=True, outputDistance=True,
                               outputIntensity=True, outputTimestamp=True, transformPoints=False)
        lidar_annot.attach([lidar_product])

        def place():
            R = drone.rotation
            move.Set(Gf.Vec3d(*map(float, drone.pos + [0, 0, world.ground_z])))
            q = drone.quat
            turn.Set(Gf.Quatf(float(q[3]), float(q[0]), float(q[1]), float(q[2])))
            M = np.eye(4)
            M[:3, :3], M[:3, 3] = R, drone.pos + [0, 0, world.ground_z] + R @ s.lidar.xyz
            rig_pose.Set(Gf.Matrix4d(M.T.tolist()))

        # One timeline frame is one lidar turn (the fix from the earlier partial-scan fault).
        carb.settings.get_settings().set('/app/player/useFixedTimeStepping', True)
        carb.settings.get_settings().set('/app/runLoops/main/rateLimitEnabled', False)
        timeline = omni.timeline.get_timeline_interface()
        timeline.set_looping(False)
        timeline.set_time_codes_per_second(10)
        timeline.set_target_framerate(10)
        timeline.set_end_time(1e6)
        timeline.commit()
        timeline.play()
        place()
        for _ in range(12):
            app.update()

        url = args.mavlink or ('off' if batch else None)
        if url != 'off':
            from maps.drone.mavlink import DEFAULT_URL, MavlinkBridge

            link = MavlinkBridge(drone, lat, lon, url or DEFAULT_URL)
        if args.ros2:
            ros = Ros2(app, cfg, drone, args.no_rsp)

        stills = sorted(args.stills) if args.out else []
        if stills:
            still_dir = args.out / 'stills'
            still_dir.mkdir(exist_ok=True)
            cam = UsdGeom.Camera.Define(stage, '/World/DroneStillCam')
            cam.CreateFocalLengthAttr(28.0)
            cam.CreateHorizontalApertureAttr(36.0)
            cam.CreateVerticalApertureAttr(20.25)
            cam.CreateClippingRangeAttr((0.02, 3000.0))
            cam_move, cam_turn = cam.AddTranslateOp(), cam.AddOrientOp()
            still_annot = rep.AnnotatorRegistry.get_annotator('rgb')
            still_product = rep.create.render_product('/World/DroneStillCam', (1920, 1080))
            still_annot.attach([still_product])
            still_product.hydra_texture.set_updates_enabled(False)
            # A typed parent: visibility is only inherited from an imageable prim.
            overlay = UsdGeom.Imageable(UsdGeom.Scope.Define(stage, '/World/DroneOverlay').GetPrim())
            dots = UsdGeom.Points.Define(stage, '/World/DroneOverlay/Scan')
            trail = UsdGeom.BasisCurves.Define(stage, '/World/DroneOverlay/Trail')
            trail.CreateTypeAttr('linear')
            trail.CreateDisplayColorAttr([Gf.Vec3f(0.05, 0.9, 0.4)])
            trail.CreateWidthsAttr(Vt.FloatArray([0.06]))
            overlay.MakeInvisible()

        def shoot(name, eye, target):
            q = look_at(eye, target)
            cam_move.Set(Gf.Vec3d(*map(float, eye)))
            cam_turn.Set(Gf.Quatf(float(q[3]), *map(float, q[:3])))
            rep.orchestrator.step(rt_subframes=32, delta_time=0, pause_timeline=True)
            Image.fromarray(still_annot.get_data()[..., :3]).save(still_dir / f'{args.map}_{name}.jpg', quality=92)

        def world_points(cloud):
            xyz = np.column_stack([cloud['x'], cloud['y'], cloud['z']]) @ drone.rotation.T
            return (xyz + drone.pos + drone.rotation @ s.lidar.xyz + [0.0, 0.0, world.ground_z]).astype(np.float32)

        def take_stills(tag, cloud, rgb, trajectory, recent):
            still_product.hydra_texture.set_updates_enabled(True)
            lift = np.array([0.0, 0.0, world.ground_z])
            poses = chase_poses(drone.pos + lift, drone.heading)
            for view, pose in poses.items():
                shoot(f'{tag}_{view}', *pose)
            if recent and len(trajectory) > 1:
                # The overlay is real geometry, so it is only visible while the still camera renders.
                xyz = np.vstack(recent)[::3]
                dots.CreatePointsAttr().Set(Vt.Vec3fArray.FromNumpy(xyz))
                dots.CreateWidthsAttr().Set(Vt.FloatArray(len(xyz), 0.07))
                dots.CreateDisplayColorAttr([Gf.Vec3f(0.05, 0.2, 1.0)])
                line = [Gf.Vec3f(*map(float, np.asarray(p[1:4]) + lift)) for p in trajectory]
                trail.CreatePointsAttr().Set(Vt.Vec3fArray(line))
                trail.CreateCurveVertexCountsAttr().Set(Vt.IntArray([len(line)]))
                overlay.MakeVisible()
                shoot(f'{tag}_lidar', drone.pos + lift + [-10.0, -8.0, 9.0], drone.pos + lift + [1.0, 1.0, -2.0])
                overlay.MakeInvisible()
                # The drone's lidar and camera must not see it.
                assert dots.ComputeVisibility() == trail.ComputeVisibility() == 'invisible', 'overlay still visible'
            if rgb is not None:
                Image.fromarray(rgb).save(still_dir / f'{args.map}_{tag}_onboard.jpg', quality=92)
                np.savez_compressed(still_dir / f'{args.map}_{tag}_sensors.npz', lidar=cloud, rgb=rgb, depth=depth, K=K,
                                    position=drone.pos, quat=drone.quat)  # the raw data behind the pictures
            still_product.hydra_texture.set_updates_enabled(False)
            timeline.play()
            app.update()
            app.update()  # without this the next lidar scan is empty

        if args.survey or batch:
            assert drone.arm()
            if args.check:
                assert drone.takeoff(), 'takeoff refused'
            else:
                assert drone.start_mission(drone.survey()), 'survey refused'
        recent = collections.deque(maxlen=20)  # the last 2 s of scans in map coordinates, for the lidar picture
        limit = args.max_time or (20.0 if args.check else 240.0 if not gui else math.inf)
        trajectory, points, blind, height, frames, start = [], [], [], [], 0, time.monotonic()
        cloud, rgb, depth = np.zeros(0, dtype=CLOUD_DTYPE), None, None
        print(f'DRONE_READY map={args.map} mavlink={url or "default"} ros2={args.ros2}', flush=True)
        while app.is_running() and drone.t < limit and (ros is None or ros.rclpy.ok()):
            if Path('runs/usage-hold/PAUSED').exists():
                raise SystemExit(75)
            for _ in range(FRAME_STEPS):
                drone.step()
                if link:
                    link.update()
                if ros and ros.rclpy.ok():
                    ros.step()
            if not link:
                for text in drone.events:
                    print(f'DRONE t={drone.t:.2f}s {text}', flush=True)
                drone.events.clear()
            if args.check and drone.mode == 'HOLD' and drone.t > 6:
                drone.land()
            if native is not None:
                native.update(drone.t)
            place()
            for index, spin in enumerate(rotor_ops.values()):
                if drone.armed:
                    spin.Set(float((frames * 73.0 * cfg.robot.drive.spin_dirs[index]) % 360))
            if gui:
                eye, target = chase_poses(drone.pos + [0, 0, world.ground_z], drone.heading)['chase']
                if args.view == 'overview':
                    centre = np.array([*(world.lo[:, :2].mean(0)), world.ground_z + 1.0])
                    eye, target = centre + [-20.0, -20.0, 22.0], centre
                set_camera_view(eye=eye, target=target)
            app.update()
            app.update()  # the first update can still carry the previous pose
            cloud = pack_cloud(lidar_annot.get_data(), rng, s.lidar.range_noise, s.lidar.range_min, s.lidar.range_max)
            rgba, depth_now = rgb_annot.get_data(), depth_annot.get_data()
            if getattr(rgba, 'ndim', 0) == 3 and getattr(depth_now, 'ndim', 0) == 2:
                rgb, depth = np.ascontiguousarray(rgba[..., :3], dtype=np.uint8), depth_now
            if ros and ros.rclpy.ok():
                ros.spin()
                ros.frame(cloud, rgb, depth, K, lat, lon)
            if stills and len(cloud):
                recent.append(world_points(cloud))
            points.append(len(cloud))
            blind.append(blind_degrees(cloud))
            height.append(float(drone.pos[2] - world.surface_below(drone.pos)))
            trajectory.append([drone.t, *drone.pos, *drone.quat])
            frames += 1
            if stills and drone.t >= stills[0]:
                take_stills(f'{stills.pop(0):05.1f}s', cloud, rgb, trajectory, recent)
            if batch and not drone.armed:
                break
            if not batch:
                time.sleep(max(0.0, start + drone.t - time.monotonic()))

        summary = dict(
            map=args.map, flight_time_s=round(drone.t, 2), landed=drone.landed, crashed=drone.crashed, mode=drone.mode,
            waypoint=drone.mission_index + 1 if drone.mission else 0, waypoints=len(drone.mission),
            landing_error_m=round(float(np.linalg.norm(drone.pos[:2] - world.pad_xy)), 3),
            battery_percent=round(100 * drone.battery_fraction, 1), panels_in_world=len(world.lo), frames=frames,
            lidar_points_median=int(np.median(points)) if points else 0,
            lidar_scans_empty=int(sum(n == 0 for n in points)),
            lidar_partial_scans=int(sum(b > 0 for b in blind)),
            lidar_partial_scans_above_1m=[(i, b, round(h, 1)) for i, (b, h) in enumerate(zip(blind, height)) if b and h > 1.0][:8],
            lidar_blind_deg_median=int(np.median(blind)) if blind else 360,
            lidar_blind_deg_max=int(max(blind)) if blind else 360,
            camera_frames_ok=rgb is not None, camera_luma=round(float(rgb.mean()), 1) if rgb is not None else 0,
            wall_s=round(time.monotonic() - start, 1))
        if args.out:
            (args.out / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
            np.savetxt(args.out / 'trajectory.tum', np.array(trajectory), fmt='%.5f')
        print('DRONE_SUMMARY ' + json.dumps(summary), flush=True)
        ok = not drone.crashed and rgb is not None and summary['lidar_points_median'] > 1000
        if not ok:
            os._exit(1)  # app.close() would report success
        return 0
    except Exception:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)  # app.close() ends the process with status 0, which would hide the failure
    finally:
        if link:
            link.close()
        if native is not None:
            native.close()
        if ros:
            ros.close()
        app.close()


if __name__ == '__main__':
    raise SystemExit(run_isaac_drone(parse_args()))
