"""SolarLab drone: configuration, TF/URDF contract, world, flight modes, MAVLink and lidar packing (no Isaac)."""
from __future__ import annotations

import math
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / '.local/pydeps')]

from maps import ros2_schema as rs  # noqa: E402
from maps.config_schema import ConfigError, load_config  # noqa: E402
from maps.drone.flight import REST_Z, Drone  # noqa: E402
from maps.drone.world import from_site  # noqa: E402
from maps.drone_isaac import blind_degrees, pack_cloud, parse_args  # noqa: E402

SCENARIO = ROOT / 'configs/solarlab_drone.yaml'


@pytest.fixture(scope='module')
def cfg():
    return load_config(SCENARIO)


class Site:
    """Four rows of six modules, panel tops about 1.6 m, on a gentle slope."""

    catalogue = [dict(kind='panel', center=[c * 2.4, r * 6.0, 1.1], size=[2.278, 1.134, 0.035], tilt_deg=25.0)
                 for r in range(4) for c in range(6)]

    @staticmethod
    def height(x, y):
        return 0.02 * y


@pytest.fixture
def drone(cfg):
    return Drone(cfg.robot, from_site(Site()), seed=7, wind=(0.3, -0.1, 0.0))


def fly(drone, seconds, until=lambda d: False):
    for _ in range(int(seconds * 200)):
        drone.step()
        if until(drone):
            return True
    return False


def airborne(drone):
    assert drone.arm() and drone.takeoff()
    assert fly(drone, 15, lambda d: d.mode == 'HOLD')
    return drone


# ---------- configuration, URDF, ROS 2 ----------

@pytest.mark.parametrize('edit,match', [
    (lambda d: d['drive'].update(spin_dirs=[1, 1, 1, 1]), 'balanced'),
    (lambda d: d['dynamics'].update(thrust_to_weight=1.0), 'thrust_to_weight'),
    (lambda d: d['sensors']['lidar'].update(range_max=0.1), 'range_max'),
    (lambda d: d['sensors']['lidar'].update(frame_id='imu_link'), 'duplicate frame_id'),
    (lambda d: d['sensors']['imu'].update(extra=1), 'unknown key'),
])
def test_invalid_drone_configs_fail_loudly(tmp_path, edit, match):
    scenario = yaml.safe_load(SCENARIO.read_text())
    robot = yaml.safe_load((ROOT / 'configs/robots/uav_kestrel_7.yaml').read_text())
    scenario.update(maps_config=str(ROOT / 'configs/maps.yaml'), robot='uav.yaml')
    scenario['localization']['lio_config'] = str(ROOT / 'maps/lio.yaml')
    robot['ros2']['urdf_path'] = str(ROOT / 'assets/robots/uav_kestrel_7/uav_kestrel_7.urdf')
    edit(robot)
    (tmp_path / 'uav.yaml').write_text(yaml.safe_dump(robot))
    (tmp_path / 'scenario.yaml').write_text(yaml.safe_dump(scenario))
    with pytest.raises(ConfigError, match=match):
        load_config(tmp_path / 'scenario.yaml')


def test_urdf_matches_config_and_tf(cfg):
    urdf = ET.parse(cfg.robot.ros2.urdf_path).getroot()
    assert math.isclose(sum(float(m.get('value')) for m in urdf.iter('mass')), cfg.robot.mass_kg, rel_tol=1e-6)
    rs.validate_uav_tf_tree()
    joints = {j.find('child').get('link'): j for j in urdf.findall('joint')}
    for tf in rs.build_tf_spec(cfg):
        if tf['child'] != 'camera_optical':
            assert [float(v) for v in joints[tf['child']].find('origin').get('xyz').split()] == pytest.approx(tf['xyz'])
    assert rs.UAV_TOPICS['lidar'] == '/drone/lidar/points'


# ---------- world ----------

def test_world_frame_is_zero_at_the_pad():
    world = from_site(Site())
    assert len(world.lo) == 24
    assert world.ground(*world.pad_xy) == pytest.approx(0.0)
    assert world.ground_z == pytest.approx(Site.height(*world.pad_xy))
    assert world.pad_xy[0] < world.lo[:, 0].min()
    assert world.collision(world.lo[0] + 0.1, 0.23, 0.07) == 'panel_collision'
    assert world.collision(world.hi[0] + [0, 0, 1.0], 0.23, 0.07) == ''


# ---------- flight ----------

def test_commands_are_refused_in_the_wrong_state(drone):
    assert not drone.takeoff() and not drone.goto(1, 1, 3) and not drone.set_velocity(1, 0, 0)
    airborne(drone)
    assert not drone.disarm() and not drone.takeoff()
    assert not drone.goto(float('nan'), 0, 3)


def test_takeoff_goto_and_return_to_launch(drone):
    airborne(drone)
    assert drone.pos[2] == pytest.approx(drone.safe_altitude, abs=0.4)
    goal = (8.0, 9.0, drone.safe_altitude)
    assert drone.goto(*goal)
    assert fly(drone, 30, lambda d: np.linalg.norm(d.pos - goal) < 0.3)
    assert drone.rtl()
    assert fly(drone, 40, lambda d: not d.armed)
    assert drone.landed and not drone.crashed
    assert np.linalg.norm(drone.pos - drone.home) < 0.35


def test_goto_is_fenced(drone):
    airborne(drone)
    drone.goto(1e4, -1e4, 500.0)
    x0, y0, x1, y1 = drone.world.bounds
    assert drone.target == pytest.approx([x1, y0, drone.cfg.dynamics.max_altitude_m])


def test_velocity_stream_timeout_holds(drone):
    airborne(drone)
    start = drone.pos.copy()
    for _ in range(400):
        drone.set_velocity(1.0, 0.0, 0.0)
        drone.step()
    assert drone.pos[0] - start[0] > 0.8
    fly(drone, 4)
    assert drone.mode == 'HOLD' and np.linalg.norm(drone.vel) < 0.2


def test_survey_clears_the_panels_and_lands(drone):
    assert drone.arm() and drone.start_mission(drone.survey())
    assert fly(drone, 200, lambda d: not d.armed)
    assert drone.landed and not drone.crashed and drone.mission_index == len(drone.mission) - 1


def test_low_battery_returns_home(drone):
    airborne(drone)
    drone.battery_wh = 0.2501 * drone.cfg.power.battery_wh
    drone.goto(8.0, 9.0, drone.safe_altitude)
    assert fly(drone, 2, lambda d: d.mode == 'RTL')


def test_flying_into_a_panel_is_a_crash(drone):
    airborne(drone)
    target = drone.world.hi[0] * 0.5 + drone.world.lo[0] * 0.5
    drone.goto(*target)
    assert fly(drone, 20, lambda d: bool(d.crashed))
    assert drone.crashed == 'panel_collision' and not drone.armed and not drone.arm()


# ---------- MAVLink over real UDP ----------

def test_mavlink_ground_station_round_trip(drone):
    pytest.importorskip('pymavlink')
    from pymavlink import mavutil

    from maps.drone.mavlink import MavlinkBridge, mav

    gcs = mavutil.mavlink_connection('udpin:127.0.0.1:0', source_system=255, dialect='common')
    bridge = MavlinkBridge(drone, 24.755, 55.365, f'udpout:127.0.0.1:{gcs.port.getsockname()[1]}')
    seen = {}

    def pump(want, seconds=60.0):
        """Run the drone until the station has received a message that satisfies `want`."""
        for i in range(int(seconds * 200)):
            drone.step()
            bridge.update()
            if i % 20 == 0:
                time.sleep(0.0005)
                while (msg := gcs.recv_match(blocking=False)) is not None:
                    seen[msg.get_type()] = msg
                    if want(msg):
                        return msg
        raise AssertionError(f'nothing matched; saw {sorted(seen)}')

    def command(cmd, *params):
        gcs.mav.command_long_send(1, 1, cmd, 0, *params, *[0] * (7 - len(params)))
        return pump(lambda m: m.get_type() == 'COMMAND_ACK' and m.command == cmd).result

    try:
        assert pump(lambda m: m.get_type() == 'HEARTBEAT').type == mav.MAV_TYPE_QUADROTOR
        assert command(mav.MAV_CMD_NAV_TAKEOFF) == mav.MAV_RESULT_DENIED  # not armed
        assert command(mav.MAV_CMD_COMPONENT_ARM_DISARM, 1) == mav.MAV_RESULT_ACCEPTED
        assert command(mav.MAV_CMD_NAV_TAKEOFF, 0, 0, 0, 0, 0, 0, 3.5) == mav.MAV_RESULT_ACCEPTED
        pump(lambda m: m.get_type() == 'LOCAL_POSITION_NED' and m.z < -3.2)

        # Position setpoint: 4 m north, 6 m east, 4 m up from the pad.
        gcs.mav.set_position_target_local_ned_send(0, 1, 1, mav.MAV_FRAME_LOCAL_NED, 0b110111111000,
                                                   4, 6, -4, 0, 0, 0, 0, 0, 0, 0, 0)
        pump(lambda m: m.get_type() == 'LOCAL_POSITION_NED' and abs(m.x - 4) < 0.3 and abs(m.y - 6) < 0.3)

        # Mission upload: one waypoint in latitude/longitude, then return to launch.
        lat, lon = bridge._global(drone.home[0] + 5.0, drone.home[1] + 2.0)
        items = [(mav.MAV_FRAME_GLOBAL_RELATIVE_ALT_INT, mav.MAV_CMD_NAV_WAYPOINT, lat, lon, 4.0),
                 (mav.MAV_FRAME_MISSION, mav.MAV_CMD_NAV_RETURN_TO_LAUNCH, 0, 0, 0.0)]
        gcs.mav.mission_count_send(1, 1, len(items))
        for _ in items:
            seq = pump(lambda m: m.get_type() == 'MISSION_REQUEST_INT').seq
            frame, cmd, x, y, z = items[seq]
            gcs.mav.mission_item_int_send(1, 1, seq, frame, cmd, 0, 1, 0, 0, 0, 0, x, y, z)
        assert pump(lambda m: m.get_type() == 'MISSION_ACK').type == mav.MAV_MISSION_ACCEPTED
        assert command(mav.MAV_CMD_MISSION_START) == mav.MAV_RESULT_ACCEPTED
        pump(lambda m: m.get_type() == 'EXTENDED_SYS_STATE' and m.landed_state == mav.MAV_LANDED_STATE_ON_GROUND, 90)
        assert not drone.crashed and drone.mission_index == 1
        assert seen['GLOBAL_POSITION_INT'].lat == pytest.approx(24.755e7, abs=5000)
        assert command(mav.MAV_CMD_DO_SET_SERVO) == mav.MAV_RESULT_UNSUPPORTED
    finally:
        bridge.close()
        gcs.close()


# ---------- lidar packing and CLI ----------

def test_lidar_cloud_filters_the_airframe_and_finds_gaps():
    azimuth = np.radians(np.arange(-180, 180, 2.0))
    ring = np.column_stack([5 * np.cos(azimuth), 5 * np.sin(azimuth), np.full(len(azimuth), -2.0)])
    own_body = np.array([[0.1, 0.0, -0.05]])
    rng = np.random.default_rng(0)
    cloud = pack_cloud(dict(data=np.vstack([ring, own_body])), rng, 0.0, 0.5, 45.0)
    assert len(cloud) == len(ring) and cloud.dtype.itemsize == 24
    assert blind_degrees(cloud) == 0
    assert blind_degrees(cloud[:90]) == 180
    assert blind_degrees(cloud[:0]) == 360
    channels = np.radians(np.linspace(-44.5, 44.5, 128).round(2))  # the sensor's table has 0.01 deg steps
    fan = np.column_stack([5 * np.cos(channels), np.zeros(128), 5 * np.sin(channels)])
    assert pack_cloud(dict(data=fan), rng, 0.0, 0.5, 45.0)['ring'].tolist() == list(range(128))


def test_cli():
    a = parse_args(['maps.usda', '--map', 'agri', '--ros2', '--survey', '--mavlink', 'off'])
    assert (a.map, a.ros2, a.survey, a.mavlink) == ('agri', True, True, 'off')
    assert (ROOT / 'studio/isaac-drone.sh').is_file() and (ROOT / 'maps/drone.rviz').is_file()
