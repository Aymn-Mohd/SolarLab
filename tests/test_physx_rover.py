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
