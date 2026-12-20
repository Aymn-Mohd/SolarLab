"""Closed-loop 6x6 PhysX wheel-drive rover controller, variable-speed profile, and wheel odometry.

Separates pure-Python control / odometry / variable-speed logic (testable without Isaac Sim)
from the Isaac Sim 5.1 PhysX 6x6 UGV Ratel X articulation builder (`PhysXRatelX`).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Optional, Tuple

import numpy as np
from scipy.spatial.transform import Rotation

# Exact 6-wheel joint order matching assets/robots/ugv_ratel_x/ugv_ratel_x.urdf
WHEEL_JOINT_NAMES: Tuple[str, ...] = (
    'front_left_wheel_joint',
    'mid_left_wheel_joint',
    'rear_left_wheel_joint',
    'front_right_wheel_joint',
    'mid_right_wheel_joint',
    'rear_right_wheel_joint',
)

# (x_m, y_m, side_sign: +1 right / -1 left for angular velocity mapping)
# Spacing 0.34 m vs diameter 0.27 m (r=0.135 m) gives 7 cm wheel-to-wheel clearance;
# y = ±0.31 m vs chassis half-width 0.22 m + wheel half-width 0.0425 m gives 4.75 cm chassis clearance.
WHEEL_LAYOUT: Tuple[Tuple[str, float, float, float], ...] = (
    ('front_left_wheel_joint',   0.34,  0.31, -1.0),
    ('mid_left_wheel_joint',     0.00,  0.31, -1.0),
    ('rear_left_wheel_joint',   -0.34,  0.31, -1.0),
    ('front_right_wheel_joint',  0.34, -0.31, +1.0),
    ('mid_right_wheel_joint',    0.00, -0.31, +1.0),
    ('rear_right_wheel_joint',  -0.34, -0.31, +1.0),
)


@dataclass
class RoverDynamicsParams:
    """Parameters for UGV Ratel X 6x6 PhysX drive & pure-pursuit controller."""
    wheel_radius_m: float = 0.135
    track_width_m: float = 0.62
    skid_steer_gain: float = 1.95
    chassis_mass_kg: float = 34.0
    wheel_mass_kg: float = 1.2
    static_friction: float = 0.80
    dynamic_friction: float = 0.65
    wheel_damping: float = 4.5
    wheel_max_force: float = 65.0
    max_linear_mps: float = 1.0
    max_angular_rps: float = 1.6
    lookahead_m: float = 1.25
    kp_angular: float = 2.4
    nominal_speed_mps: float = 0.50
    min_speed_mps: float = 0.28
    max_speed_mps: float = 0.82
    accel_limit_mps2: float = 0.70
    # Visual USDZ alignment
    visual_scale: float = 0.54
    visual_y_min_m: float = -0.70759
    body_z_center_m: float = 0.26
    # Nominal wheel encoder noise (relative 1-sigma per step on the wheel-derived speed)
    encoder_slip_std: float = 0.006
    # Odometry error model, set from configs/robots/*.yaml `odometry` (see odometry_params). Applied only by
    # WheelGyroOdometry on top of the measured wheel rates and gyro; zero = ideal kinematic encoders.
    longitudinal_slip: float = 0.0   # wheels over-read ground distance: ds_wheel = ds_true / (1 - s)
    lateral_slip: float = 0.0        # unmeasured outward sideslip speed = lateral_slip * yaw_rate * track/2
    gyro_bias_rps: float = 0.0       # initial z-gyro bias (rad/s)
    gyro_bias_rw: float = 0.0        # gyro bias random walk on every axis (rad/s/sqrt(s))


def wrap_angle(a: float) -> float:
    return (a + math.pi) % (2.0 * math.pi) - math.pi


def variable_speed_target(
    s_m: float,
    t_s: float,
    ang_err_rad: float,
    params: RoverDynamicsParams,
    variable_speed: bool = False,
    warmup_s: float = 0.0,
) -> float:
    """Compute target forward speed (m/s) with smooth warmup, corner slowdown, and optional speed profile.

    When `variable_speed=True`, smoothly varies cruise speed between `min_speed_mps` and `max_speed_mps`
    across distance/time (including brief slow inspection zones and straight-corridor sprints), while
    slowing proportionally on sharp headland turns.
    """
    if t_s < warmup_s:
        return 0.0
    ramp = min(1.0, max(0.0, (t_s - warmup_s) / 1.0))
    if variable_speed:
        # Smooth multi-frequency profile across corridors: slow inspection (0.28 m/s) -> fast transit (0.82 m/s).
        wave = 0.5 + 0.5 * math.sin(0.18 * s_m + 0.15 * t_s)
        cruise = params.min_speed_mps + (params.max_speed_mps - params.min_speed_mps) * wave
    else:
        cruise = params.nominal_speed_mps
    # Cornering slowdown: drop smoothly to 35% of cruise speed on tight headland U-turns.
    turn_factor = max(0.35, math.cos(min(abs(ang_err_rad), math.pi / 2.0)))
    return float(np.clip(ramp * cruise * turn_factor, 0.0, params.max_linear_mps))


@dataclass
class PurePursuitController:
    """Closed-loop lookahead path tracker with rate-limited speed commands and goal-stop support."""
    params: RoverDynamicsParams = field(default_factory=RoverDynamicsParams)
    progress_m: float = 0.0
    last_v_cmd: float = 0.0
    max_cross_track_m: float = 0.0

    def reset(self, progress_m: float = 0.0) -> None:
        self.progress_m = float(progress_m)
        self.last_v_cmd = 0.0
        self.max_cross_track_m = 0.0

    def compute_to_route(
        self,
        pos_xy: np.ndarray,
        yaw: float,
        route_xy: np.ndarray,
        route_s: np.ndarray,
        t_s: float,
        dt: float,
        variable_speed: bool = False,
        warmup_s: float = 0.0,
        stop_tolerance_m: float = 0.55,
    ) -> Tuple[float, float, bool, float]:
        """Return `(v_cmd, w_cmd, finished, cross_track_err_m)`."""
        pos = np.asarray(pos_xy, dtype=float)[:2]
        # Local window around current progress to avoid jumping across adjacent parallel corridors!
        lo_i = max(0, int(np.searchsorted(route_s, max(0.0, self.progress_m - 2.0))))
        hi_i = min(len(route_xy), int(np.searchsorted(route_s, self.progress_m + 15.0)) + 2)
        hi_i = max(hi_i, min(len(route_xy), lo_i + 20))
        dists = np.linalg.norm(route_xy[lo_i:hi_i] - pos, axis=1)
        idx = lo_i + int(np.argmin(dists))
        cte = float(dists.min())
        self.max_cross_track_m = max(self.max_cross_track_m, cte)
        self.progress_m = max(self.progress_m, float(route_s[idx]))

        total_len = float(route_s[-1])
        if self.progress_m >= total_len - stop_tolerance_m:
            self.last_v_cmd = 0.0
            return 0.0, 0.0, True, cte

        la = min(total_len, self.progress_m + self.params.lookahead_m)
        tx = float(np.interp(la, route_s, route_xy[:, 0]))
        ty = float(np.interp(la, route_s, route_xy[:, 1]))
        ang_err = wrap_angle(math.atan2(ty - pos[1], tx - pos[0]) - yaw)

        v_des = variable_speed_target(
            self.progress_m, t_s, ang_err, self.params,
            variable_speed=variable_speed, warmup_s=warmup_s,
        )
        # Decelerate smoothly near the end of the route.
        rem = max(0.0, total_len - self.progress_m)
        if rem < 2.0:
            v_des = min(v_des, max(0.18, 0.45 * rem))

        max_dv = self.params.accel_limit_mps2 * max(dt, 1e-3)
        v_cmd = float(np.clip(v_des, self.last_v_cmd - max_dv, self.last_v_cmd + max_dv))
        self.last_v_cmd = v_cmd
        w_cmd = float(np.clip(self.params.kp_angular * ang_err,
                              -self.params.max_angular_rps, self.params.max_angular_rps))
        if t_s < warmup_s:
            return 0.0, 0.0, False, cte
        return v_cmd, w_cmd, False, cte

    def compute_to_goal(
        self,
        pos_xy: np.ndarray,
        yaw: float,
        goal_xy: np.ndarray,
        t_s: float,
        dt: float,
        variable_speed: bool = False,
        goal_tol_m: float = 0.25,  # must stay below navigate_to_row tol (0.35) or the rover parks short forever
    ) -> Tuple[float, float, bool, float]:
        """Closed-loop steering toward a specific `(x, y)` cleaning/inspection target."""
        pos = np.asarray(pos_xy, dtype=float)[:2]
        goal = np.asarray(goal_xy, dtype=float)[:2]
        diff = goal - pos
        dist = float(np.linalg.norm(diff))
        if dist <= goal_tol_m:
            self.last_v_cmd = 0.0
            return 0.0, 0.0, True, dist
        ang_err = wrap_angle(math.atan2(diff[1], diff[0]) - yaw)
        v_des = variable_speed_target(dist, t_s, ang_err, self.params, variable_speed=variable_speed)
        if dist < 1.8:
            v_des = min(v_des, max(0.16, 0.4 * dist))
        if abs(ang_err) > 1.0:
            v_des = min(v_des, 0.12)
        max_dv = self.params.accel_limit_mps2 * max(dt, 1e-3)
        v_cmd = float(np.clip(v_des, self.last_v_cmd - max_dv, self.last_v_cmd + max_dv))
        self.last_v_cmd = v_cmd
        w_cmd = float(np.clip(self.params.kp_angular * ang_err,
                              -self.params.max_angular_rps, self.params.max_angular_rps))
        return v_cmd, w_cmd, False, dist


def skid_steer_wheel_rates(v_mps: float, w_rps: float, params: RoverDynamicsParams) -> np.ndarray:
    """Map chassis twist `(v, w)` to 6 wheel angular velocity targets (rad/s) matching `WHEEL_LAYOUT`."""
    half_track = 0.5 * params.track_width_m * params.skid_steer_gain
    out = np.zeros(len(WHEEL_LAYOUT), dtype=np.float32)
    for i, (_, _, _, side) in enumerate(WHEEL_LAYOUT):
        # Right side (+1) spins faster for left turn (+w); left side (-1) spins slower.
        v_wheel = v_mps + side * w_rps * half_track
        out[i] = v_wheel / params.wheel_radius_m
    return out


@dataclass
class WheelGyroOdometry:
    """Dead-reckoning odometry integrating 6-wheel encoder rates + IMU gyro (zero GT access)."""
    params: RoverDynamicsParams = field(default_factory=RoverDynamicsParams)
    pos: np.ndarray = field(default_factory=lambda: np.zeros(3, dtype=float))
    R: np.ndarray = field(default_factory=lambda: np.eye(3, dtype=float))
    wheel_angles: np.ndarray = field(default_factory=lambda: np.zeros(6, dtype=float))
    traveled_m: float = 0.0
    gyro_bias: np.ndarray = field(default_factory=lambda: np.zeros(3, dtype=float))

    def __post_init__(self) -> None:
        self.gyro_bias = np.array([0.0, 0.0, self.params.gyro_bias_rps])

    def reset(self) -> None:
        self.pos[:] = 0.0
        self.R[:] = np.eye(3, dtype=float)
        self.wheel_angles[:] = 0.0
        self.traveled_m = 0.0
        self.gyro_bias = np.array([0.0, 0.0, self.params.gyro_bias_rps])

    def step_imu(self, gyro_body: np.ndarray, dt: float, rng: Optional[np.random.Generator] = None) -> None:
        if rng is not None and self.params.gyro_bias_rw > 0:
            self.gyro_bias = self.gyro_bias + rng.normal(0.0, self.params.gyro_bias_rw * math.sqrt(dt), 3)
        w = np.asarray(gyro_body, dtype=float) + self.gyro_bias
        self.R = self.R @ Rotation.from_rotvec(w * dt).as_matrix()

    def step_wheels(self, wheel_ang_vel_rps: np.ndarray, dt: float, rng: Optional[np.random.Generator] = None) -> Tuple[float, np.ndarray]:
        """Update position from measured 6-wheel angular velocities (rad/s); return `(ds_m, quat_xyzw)`."""
        w = np.asarray(wheel_ang_vel_rps, dtype=float).reshape(-1)
        self.wheel_angles = self.wheel_angles + w[:6] * dt
        p = self.params
        v_mean = float(np.mean(w[:6])) * p.wheel_radius_m / (1.0 - p.longitudinal_slip)
        if rng is not None and p.encoder_slip_std > 0:
            v_mean *= float(1.0 + rng.normal(0.0, p.encoder_slip_std))
        ds = v_mean * dt
        self.pos = self.pos + self.R[:, 0] * ds
        if p.lateral_slip > 0:
            # The body slides outward in turns but encoders cannot see it, so odometry ends up offset inward.
            half_track = 0.5 * p.track_width_m * p.skid_steer_gain
            yaw_rate = float(np.mean(w[3:6]) - np.mean(w[:3])) * p.wheel_radius_m / (2.0 * half_track)
            self.pos = self.pos + self.R[:, 1] * (p.lateral_slip * yaw_rate * 0.5 * p.track_width_m * dt)
        self.traveled_m += abs(ds)
        return ds, Rotation.from_matrix(self.R).as_quat()


def odometry_params(robot_cfg, profile: Optional[str] = None, **base) -> RoverDynamicsParams:
    """RoverDynamicsParams with the odometry error profile of a loaded RobotConfig (maps.config_schema).

    Slip comes from dynamics.*_slip_coeff scaled by the profile's slip_scale, so nominal (0) keeps ideal
    encoders and stressed (1) applies the configured coefficients.
    """
    o = robot_cfg.odometry
    pr = getattr(o, profile or o.profile)
    y = robot_cfg.dynamics
    return RoverDynamicsParams(
        encoder_slip_std=pr.encoder_noise, gyro_bias_rps=pr.gyr_bias, gyro_bias_rw=pr.gyr_bias_rw,
        longitudinal_slip=pr.slip_scale * y.longitudinal_slip_coeff, lateral_slip=pr.slip_scale * y.lateral_slip_coeff,
        **base)


def simulate_odometry(gt_xyyaw: np.ndarray, dt: float, params: RoverDynamicsParams, rng: np.random.Generator,
                      gyr_noise: float = 0.001, substeps: int = 20) -> np.ndarray:
    """Feed a planar ground-truth trajectory (N,3: x, y, yaw) through WheelGyroOdometry.

    Ground truth only generates ideal wheel rates and gyro samples (as in kinematic replay); the error model
    in `params` and the gyro white noise corrupt them. Returns the dead-reckoned (N,3) trajectory from gt[0].
    """
    g = np.asarray(gt_xyyaw, float)
    od = WheelGyroOdometry(params)
    od.pos = np.array([g[0, 0], g[0, 1], 0.0])
    od.R = Rotation.from_euler('z', g[0, 2]).as_matrix()
    out = [g[0].copy()]
    for i in range(1, len(g)):
        d = g[i, :2] - g[i - 1, :2]
        c, s = math.cos(g[i - 1, 2]), math.sin(g[i - 1, 2])
        v = (c * d[0] + s * d[1]) / dt
        w = wrap_angle(g[i, 2] - g[i - 1, 2]) / dt
        for _ in range(substeps):
            od.step_imu(np.array([0.0, 0.0, w]) + rng.normal(0.0, gyr_noise, 3), dt / substeps, rng)
        od.step_wheels(skid_steer_wheel_rates(v, w, params), dt, rng)
        out.append([od.pos[0], od.pos[1], math.atan2(od.R[1, 0], od.R[0, 0])])
    return np.array(out)


class PhysXRatelX:
    """Live Isaac Sim 5.1 6x6 PhysX articulated UGV Ratel X with real ground contact & wheel drives."""

    def __init__(self, stage, params: Optional[RoverDynamicsParams] = None, usdz_path: Optional[Path] = None):
        from isaacsim.core.api import World
        from isaacsim.core.prims import Articulation
        from pxr import Gf, UsdGeom as U, UsdPhysics as P, UsdShade as S

        self.params = params or RoverDynamicsParams()
        self.usdz_path = (usdz_path or Path('data/maps/assets/rover/UGV_Ratel_X.usdz')).resolve()
        assert self.usdz_path.is_file(), f'Missing UGV Ratel X USDZ: {self.usdz_path}'

        self.stage = stage
        self.root_path = '/World/Rover'
        root = U.Xform.Define(stage, self.root_path)
        P.ArticulationRootAPI.Apply(root.GetPrim())

        tyre_mat = S.Material.Define(stage, '/World/RatelXTyreMat')
        phys_mat = P.MaterialAPI.Apply(tyre_mat.GetPrim())
        phys_mat.CreateStaticFrictionAttr(self.params.static_friction)
        phys_mat.CreateDynamicFrictionAttr(self.params.dynamic_friction)
        phys_mat.CreateRestitutionAttr(0.0)

        # Invisible PhysX collision hull carrying the real UGV Ratel X USDZ visual mesh.
        body = U.Cube.Define(stage, self.root_path + '/body')
        body.CreateSizeAttr(1.0)
        body.AddTranslateOp().Set((0.0, 0.0, self.params.body_z_center_m))
        body.AddScaleOp().Set((0.88, 0.44, 0.22))
        body.CreatePurposeAttr(U.Tokens.guide)
        P.CollisionAPI.Apply(body.GetPrim())
        P.RigidBodyAPI.Apply(body.GetPrim())
        P.MassAPI.Apply(body.GetPrim()).CreateMassAttr(self.params.chassis_mass_kg)

        # Attach visible UGV Ratel X USDZ cleanly relative to body local frame (undo non-uniform body scale).
        vis = U.Xform.Define(stage, self.root_path + '/body/RatelXVisual')
        sc = self.params.visual_scale
        z_off = (-self.params.visual_y_min_m * sc) - self.params.body_z_center_m
        vis.AddScaleOp(opSuffix='unscale').Set(Gf.Vec3f(1.0 / 0.88, 1.0 / 0.44, 1.0 / 0.22))
        vis.AddTranslateOp().Set(Gf.Vec3d(0.0, 0.0, z_off))
        vis.AddRotateZOp().Set(90.0)
        vis.AddRotateXOp().Set(90.0)
        vis.AddScaleOp(opSuffix='asset').Set(Gf.Vec3f(sc * 0.01, sc * 0.01, sc * 0.01))
        vis.GetPrim().GetReferences().AddReference(str(self.usdz_path))

        # 6 PhysX wheel cylinders with revolute drives matching URDF joint names.
        r_w = self.params.wheel_radius_m
        for jname, wx, wy, _ in WHEEL_LAYOUT:
            w = U.Cylinder.Define(stage, f'{self.root_path}/{jname}_link')
            w.CreateAxisAttr('Y')
            w.CreateHeightAttr(0.085)
            w.CreateRadiusAttr(r_w)
            w.AddTranslateOp().Set((wx, wy, r_w))
            w.CreatePurposeAttr(U.Tokens.guide)
            P.CollisionAPI.Apply(w.GetPrim())
            P.RigidBodyAPI.Apply(w.GetPrim())
            P.MassAPI.Apply(w.GetPrim()).CreateMassAttr(self.params.wheel_mass_kg)
            S.MaterialBindingAPI.Apply(w.GetPrim()).Bind(tyre_mat, materialPurpose='physics')

            J = P.RevoluteJoint.Define(stage, f'{self.root_path}/{jname}')
            J.CreateAxisAttr('Y')
            J.CreateBody0Rel().SetTargets([body.GetPath()])
            J.CreateBody1Rel().SetTargets([w.GetPath()])
            J.CreateLocalPos0Attr(Gf.Vec3f(wx / 0.88, wy / 0.44, (r_w - self.params.body_z_center_m) / 0.22))
            J.CreateLocalPos1Attr(Gf.Vec3f(0.0, 0.0, 0.0))
            drv = P.DriveAPI.Apply(J.GetPrim(), 'angular')
            drv.CreateTypeAttr('force')
            drv.CreateStiffnessAttr(0.0)
            drv.CreateDampingAttr(self.params.wheel_damping)
            drv.CreateMaxForceAttr(self.params.wheel_max_force)

        self.physics_dt = 0.01
        self.world = World(stage_units_in_meters=1.0, physics_dt=self.physics_dt, rendering_dt=0.10)
        self.bot = self.world.scene.add(Articulation(self.root_path, name='ugv_ratel_x'))
        self.world.reset()
        self.dof_names = list(self.bot.dof_names)
        self._dof_order = [self.dof_names.index(n) for n in WHEEL_JOINT_NAMES]
        self._prev_lin_vel = np.zeros(3, dtype=float)
        self._prev_pose_A = np.eye(4, dtype=float)
        self.last_sim_dt_s = 0.0
        print('PHYSX_ROVER UGV_Ratel_X_6x6 dofs=', self.dof_names, flush=True)

    def place(self, x: float, y: float, yaw: float, ground_z: float) -> np.ndarray:
        q = Rotation.from_euler('z', yaw).as_quat()
        self.bot.set_world_poses(
            np.array([[x, y, ground_z + self.params.body_z_center_m + 0.03]], dtype=np.float32),
            np.array([[q[3], q[0], q[1], q[2]]], dtype=np.float32),
        )
        self.bot.set_velocities(np.zeros((1, 6), dtype=np.float32))
        self.bot.set_joint_velocities(np.zeros((1, len(self.dof_names)), dtype=np.float32))
        self.set_twist(0.0, 0.0)
        for _ in range(40):
            self.world.step(render=False)
        A, _, _, _ = self.read_state()
        self._prev_pose_A = A.copy()
        self._prev_lin_vel[:] = 0.0
        return A

    def set_twist(self, v_mps: float, w_rps: float) -> np.ndarray:
        rates_canonical = skid_steer_wheel_rates(v_mps, w_rps, self.params)
        targets = np.zeros(len(self.dof_names), dtype=np.float32)
        for canon_i, dof_i in enumerate(self._dof_order):
            targets[dof_i] = rates_canonical[canon_i]
        self.bot.set_joint_velocity_targets(targets[None])
        return rates_canonical

    def step(self, dt_s: float = 0.10, render: bool = True) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, float]:
        """Advance PhysX by `dt_s` using 100 Hz physics substeps.

        Returns `(A_base_4x4, wheel_pos_6, wheel_vel_6, imu_samples_Nx6, upright_cos)` where
        `imu_samples` holds `(ax, ay, az, gx, gy, gz)` in `imu_link` body frame for each substep.
        """
        n_sub = max(1, int(round(dt_s / self.physics_dt)))
        imu_rows = []
        t_start = float(self.world.current_time)
        for _ in range(n_sub):
            # world.step(render=True) runs app.update(), which also advances physics by rendering_dt
            # and made one 0.1 s tick ~19 substeps (odometry/IMU then under-counted motion by ~1.9x).
            self.world.step(render=False)
            A, lin_vel, ang_vel, _ = self.read_state()
            R = A[:3, :3]
            a_world = (lin_vel - self._prev_lin_vel) / self.physics_dt + np.array([0.0, 0.0, 9.81])
            self._prev_lin_vel = lin_vel.copy()
            a_body = R.T @ a_world
            w_body = R.T @ ang_vel
            imu_rows.append(np.r_[a_body, w_body])
        self.last_sim_dt_s = float(self.world.current_time) - t_start
        if render:
            self.world.render()  # renders with playSimulations off: no hidden physics steps
        A, _, _, upright = self.read_state()
        jp_raw = np.asarray(self.bot.get_joint_positions()[0], dtype=float)
        jv_raw = np.asarray(self.bot.get_joint_velocities()[0], dtype=float)
        jp = np.array([jp_raw[i] for i in self._dof_order], dtype=float)
        jv = np.array([jv_raw[i] for i in self._dof_order], dtype=float)
        self._prev_pose_A = A.copy()
        return A, jp, jv, np.asarray(imu_rows, dtype=float), upright

    def read_state(self) -> Tuple[np.ndarray, np.ndarray, np.ndarray, float]:
        """Return `(A_base_ground_4x4, lin_vel_world_3, ang_vel_world_3, upright_cos)`."""
        pos, quat_wxyz = self.bot.get_world_poses()
        vel6 = np.asarray(self.bot.get_velocities()[0], dtype=float)
        p = np.asarray(pos[0], dtype=float)
        q = np.asarray(quat_wxyz[0], dtype=float)
        R = Rotation.from_quat([q[1], q[2], q[3], q[0]]).as_matrix()
        # Shift from chassis center back to ground-flush base_link origin (matches URDF/kinematic base_link).
        base_p = p - R @ np.array([0.0, 0.0, self.params.body_z_center_m])
        A = np.eye(4, dtype=float)
        A[:3, :3] = R
        A[:3, 3] = base_p
        return A, vel6[:3], vel6[3:6], float(R[2, 2])
