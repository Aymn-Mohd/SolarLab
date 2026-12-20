"""Unit tests for closed-loop UGV Ratel X 6x6 controller, variable-speed profile, and wheel-gyro odometry."""
import math
import numpy as np

from maps.physx_rover import (
    PurePursuitController,
    RoverDynamicsParams,
    WHEEL_JOINT_NAMES,
    WheelGyroOdometry,
    skid_steer_wheel_rates,
    variable_speed_target,
)


def test_wheel_joint_names_and_skid_steer_mapping():
    p = RoverDynamicsParams()
    assert len(WHEEL_JOINT_NAMES) == 6
    straight = skid_steer_wheel_rates(0.5, 0.0, p)
    assert np.allclose(straight, 0.5 / p.wheel_radius_m, atol=1e-5)
    # Left turn (+w): right wheels (indices 3,4,5) spin faster than left wheels (indices 0,1,2).
    turn = skid_steer_wheel_rates(0.5, 0.8, p)
    assert np.all(turn[3:] > turn[:3])
    pivot = skid_steer_wheel_rates(0.0, 0.6, p)
    assert np.allclose(pivot[:3], -pivot[3:], atol=1e-5)


def test_variable_speed_profile_bounds_and_corner_slowdown():
    p = RoverDynamicsParams()
    assert variable_speed_target(0.0, 0.5, 0.0, p, variable_speed=True, warmup_s=2.0) == 0.0
    speeds = [variable_speed_target(s, 5.0 + s * 0.2, 0.0, p, variable_speed=True) for s in np.linspace(0, 60, 120)]
    assert min(speeds) < 0.35 and max(speeds) > 0.75
    assert max(speeds) <= p.max_linear_mps
    v_straight = variable_speed_target(10.0, 10.0, 0.0, p, variable_speed=False)
    v_corner = variable_speed_target(10.0, 10.0, math.pi / 2.2, p, variable_speed=False)
    assert v_corner < 0.5 * v_straight


def test_pure_pursuit_follows_serpentine_route_and_reaches_goal():
    p = RoverDynamicsParams()
    ctrl = PurePursuitController(p)
    # Build a synthetic U-turn serpentine corridor (20 m east -> 4 m north -> 20 m west).
    seg1 = np.column_stack([np.linspace(0, 20, 201), np.zeros(201)])
    seg2 = np.column_stack([np.full(40, 20.0), np.linspace(0.1, 4.0, 40)])
    seg3 = np.column_stack([np.linspace(19.9, 0.0, 200), np.full(200, 4.0)])
    xy = np.vstack([seg1, seg2, seg3])
    s = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(xy, axis=0), axis=1))]

    pos = np.array([0.0, 0.0])
    yaw = 0.0
    dt = 0.1
    finished = False
    for k in range(1200):
        v, w, finished, _ = ctrl.compute_to_route(pos, yaw, xy, s, k * dt, dt, variable_speed=True)
        if finished:
            break
        yaw += w * dt
        pos = pos + np.array([math.cos(yaw), math.sin(yaw)]) * v * dt
    assert finished, f'Did not finish serpentine route; progress={ctrl.progress_m:.2f}/{s[-1]:.2f}'
    assert ctrl.max_cross_track_m < 0.65


def test_wheel_gyro_odometry_integrates_straight_and_turn():
    p = RoverDynamicsParams(encoder_slip_std=0.0)
    od = WheelGyroOdometry(p)
    w_straight = skid_steer_wheel_rates(0.6, 0.0, p)
    for _ in range(100):  # 10 s at 0.6 m/s -> 6.0 m along +X
        od.step_imu(np.zeros(3), 0.1)
        od.step_wheels(w_straight, 0.1)
    assert abs(od.pos[0] - 6.0) < 1e-3 and abs(od.pos[1]) < 1e-3
    # 90 deg left turn in place + 3.0 m north
    for _ in range(100):
        od.step_imu(np.array([0.0, 0.0, (math.pi / 2) / 10.0]), 0.1)
    w_north = skid_steer_wheel_rates(0.5, 0.0, p)
    for _ in range(60):  # 6 s at 0.5 m/s -> 3.0 m along +Y
        od.step_wheels(w_north, 0.1)
    assert abs(od.pos[0] - 6.0) < 1e-2 and abs(od.pos[1] - 3.0) < 1e-2


def test_goal_stop_is_inside_row_arrival_tolerance():
    """Stopping 0.35-0.45 m short of the row-entry goal deadlocked live night dispatch (never 'reached')."""
    import inspect
    from maps.localizer import SolarParkLocalizer
    nav_tol = inspect.signature(SolarParkLocalizer.navigate_to_row).parameters['tol'].default
    ctrl = PurePursuitController()
    _, _, finished, _ = ctrl.compute_to_goal(np.zeros(2), 0.0, np.array([0.4, 0.0]), 5.0, 0.1)
    assert not finished and 0.4 > nav_tol - 0.1
    _, _, finished, _ = ctrl.compute_to_goal(np.zeros(2), 0.0, np.array([0.2, 0.0]), 5.0, 0.1)
    assert finished and 0.2 < nav_tol


def test_odometry_error_model_slip_bias_and_lateral():
    # longitudinal slip: wheels over-read distance by 1/(1-s)
    p = RoverDynamicsParams(encoder_slip_std=0.0, longitudinal_slip=0.04)
    od = WheelGyroOdometry(p)
    for _ in range(100):
        od.step_wheels(skid_steer_wheel_rates(0.6, 0.0, p), 0.1)
    assert abs(od.pos[0] - 6.0 / 0.96) < 1e-6
    # gyro bias: a stationary rover's heading drifts by bias * t; random walk moves the bias
    p = RoverDynamicsParams(gyro_bias_rps=0.002, gyro_bias_rw=1e-3)
    od = WheelGyroOdometry(p)
    for _ in range(1000):
        od.step_imu(np.zeros(3), 0.01)
    yaw = math.atan2(od.R[1, 0], od.R[0, 0])
    assert abs(yaw - 0.02) < 1e-9  # no rng -> no random walk
    od.step_imu(np.zeros(3), 0.01, np.random.default_rng(0))
    assert not np.allclose(od.gyro_bias, [0, 0, 0.002])
    od.reset()
    assert np.allclose(od.gyro_bias, [0, 0, 0.002])
    # lateral slip: no effect driving straight, inward offset (+y for a left turn) while turning
    for lat, wz, expect_y in ((0.08, 0.0, 0.0), (0.08, 0.5, 1)):
        p = RoverDynamicsParams(encoder_slip_std=0.0, lateral_slip=lat)
        od = WheelGyroOdometry(p)
        od.step_wheels(skid_steer_wheel_rates(0.0, wz, p), 0.1)
        assert (od.pos[1] > 0) if expect_y else abs(od.pos[1]) < 1e-12


def test_simulate_odometry_nominal_tracks_and_stressed_drifts():
    from maps.physx_rover import simulate_odometry
    t = np.arange(0, 120, 0.1)
    yaw = 0.2 * np.sin(0.05 * t)
    xy = np.cumsum(np.column_stack([np.cos(yaw), np.sin(yaw)]) * 0.05, axis=0)
    gt = np.column_stack([xy, yaw])
    ideal = simulate_odometry(gt, 0.1, RoverDynamicsParams(encoder_slip_std=0.0), np.random.default_rng(0), gyr_noise=0.0)
    assert np.abs(ideal[:, :2] - gt[:, :2]).max() < 0.05
    err = lambda p: np.linalg.norm(simulate_odometry(gt, 0.1, p, np.random.default_rng(1))[-1, :2] - gt[-1, :2])
    nominal = err(RoverDynamicsParams())
    stressed = err(RoverDynamicsParams(encoder_slip_std=0.02, longitudinal_slip=0.04, lateral_slip=0.08,
                                       gyro_bias_rps=0.002, gyro_bias_rw=1e-4))
    assert stressed > 5 * nominal


def test_odometry_params_from_robot_config():
    from maps.config_schema import load_config
    from maps.physx_rover import odometry_params
    r = load_config().robot
    n, s = odometry_params(r, 'nominal'), odometry_params(r, 'stressed')
    assert (n.longitudinal_slip, n.lateral_slip, n.gyro_bias_rps) == (0.0, 0.0, 0.0)
    assert s.longitudinal_slip == r.dynamics.longitudinal_slip_coeff and s.lateral_slip == r.dynamics.lateral_slip_coeff
    assert s.gyro_bias_rps == r.odometry.stressed.gyr_bias and s.encoder_slip_std == r.odometry.stressed.encoder_noise
