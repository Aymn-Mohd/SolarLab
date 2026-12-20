"""SolarLab config schema, UGV Ratel X URDF and unified ROS 2 contract stay consistent with each other."""
import math
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from maps import ros2_schema as rs  # noqa: E402
from maps.config_schema import ConfigError, load_config  # noqa: E402

ROBOT_YAML = ROOT / 'configs/robots/ugv_ratel_x.yaml'
SCENARIO_YAML = ROOT / 'configs/solarlab.yaml'


@pytest.fixture(scope='module')
def cfg():
    return load_config()


@pytest.fixture(scope='module')
def urdf(cfg):
    return ET.parse(cfg.robot.ros2.urdf_path).getroot()


def write_variant(tmp_path, scenario_edit=None, robot_edit=None):
    """Copy scenario + robot YAML to tmp_path (absolute links back to the repo) and apply edits to the raw dicts."""
    scen = yaml.safe_load(SCENARIO_YAML.read_text())
    robot = yaml.safe_load(ROBOT_YAML.read_text())
    scen['maps_config'] = str(ROOT / 'configs/maps.yaml')
    scen['localization']['lio_config'] = str(ROOT / 'maps/lio.yaml')
    robot['asset'] = str(ROOT / 'data/maps/assets/rover/UGV_Ratel_X.usdz')
    robot['ros2']['urdf_path'] = str(ROOT / 'assets/robots/ugv_ratel_x/ugv_ratel_x.urdf')
    (scenario_edit or (lambda d: None))(scen)
    (robot_edit or (lambda d: None))(robot)
    rp = tmp_path / 'robot.yaml'
    rp.write_text(yaml.safe_dump(robot))
    scen['robot'] = 'robot.yaml'
    sp = tmp_path / 'scenario.yaml'
    sp.write_text(yaml.safe_dump(scen))
    return sp


# ---------- config ----------

def test_default_config_loads(cfg):
    r, s = cfg.robot, cfg.scenario
    assert (s.map, s.robot, r.name) == ('sand', 'ugv_ratel_x', 'ugv_ratel_x')
    assert cfg.map['title'] == 'Sand - Solar Farm'
    d = r.dimensions
    assert (d.width_m, d.length_m, d.height_m, d.wheel_radius_m, d.track_width_m, d.wheelbase_m) == (0.645, 1.024, 0.717, 0.165, 0.56, 0.64)
    assert r.mass_kg == 38.0 and r.power.battery_wh == 480.0
    assert r.drive.wheels == ('front_left', 'mid_left', 'rear_left', 'front_right', 'mid_right', 'rear_right')
    assert r.ros2.domain_id == rs.DEFAULT_DOMAIN_ID
    assert (s.rendering.antialiasing_op, s.rendering.width, s.rendering.height) == (4, 960, 540)


def test_relative_paths_resolve_from_declaring_file(cfg):
    assert cfg.robot.ros2.urdf_path == ROOT / 'assets/robots/ugv_ratel_x/ugv_ratel_x.urdf'
    assert cfg.robot.ros2.urdf_path.is_file()
    assert cfg.scenario.maps_config == ROOT / 'configs/maps.yaml'
    assert cfg.scenario.localization.lio_config == ROOT / 'maps/lio.yaml'
    assert cfg.robot.asset == ROOT / 'data/maps/assets/rover/UGV_Ratel_X.usdz'


def test_sensor_mounts_match_live_slam_and_lio(cfg):
    s = cfg.robot.sensors
    src = (ROOT / 'maps/live_slam.py').read_text()
    for name, xyz in (('T_BASE_IMU', s.imu.xyz), ('T_BASE_LIDAR', s.lidar.xyz), ('T_BASE_CAM', s.camera.xyz)):
        assert f'{name} = np.array([{xyz[0]}, {xyz[1]}, {xyz[2]:.2f}])' in src
    lio = yaml.safe_load((ROOT / 'maps/lio.yaml').read_text())['/**']['ros__parameters']
    assert tuple(lio['mapping']['extrinsic_T']) == s.lidar.extrinsic_to_imu
    assert lio['common']['lid_topic'] == rs.TOPICS['lidar']
    assert lio['common']['imu_topic'] == rs.TOPICS['imu']


def test_overrides(cfg):
    c = load_config(map_override='europe', cli_overrides=['rendering.antialiasing_op=3', 'runtime.physics_mode=kinematic',
                                                          'robot.dynamics.max_linear_mps=0.8'])
    assert c.scenario.map == 'europe' and c.scenario.rendering.antialiasing_op == 3
    assert c.robot.dynamics.mode == 'kinematic' and c.robot.dynamics.max_linear_mps == 0.8
    assert cfg.scenario.rendering.antialiasing_op == 4  # the cached default is untouched


@pytest.mark.parametrize('scenario_edit,robot_edit,match', [
    (lambda d: d.update(colour='red'), None, r"unknown key\(s\) \['colour'\]"),
    (lambda d: d['rendering'].update(dlaa=True), None, r"rendering: unknown key"),
    (None, lambda d: d['sensors']['imu'].update(noise=0.1), r"imu: unknown key"),
    (None, lambda d: d['dynamics'].pop('kp_linear'), r"missing key\(s\) \['kp_linear'\]"),
    (lambda d: d['rendering'].update(antialiasing_op=2), None, r'antialiasing_op'),
    (lambda d: d['rendering'].update(antialiasing_op='4'), None, r'expected an integer'),
    (lambda d: d.update(map='mars'), None, r"'mars' not in"),
    (None, lambda d: d['sensors']['lidar'].update(extrinsic_to_imu=[0.0, 0.0, 0.5]), r'extrinsic_to_imu'),
    (None, lambda d: d['sensors']['imu'].update(xyz=[0.0, 0.0, 0.3]), r'extrinsic_to_imu'),
    (None, lambda d: d.update(mass_kg=-1.0), r'mass_kg: must be > 0'),
    (None, lambda d: d['dimensions'].update(wheel_radius_m=0.0), r'wheel_radius_m: must be > 0'),
    (None, lambda d: d['dynamics'].update(lateral_slip_coeff=1.5), r'lateral_slip_coeff'),
    (None, lambda d: d['odometry'].update(profile='harsh'), r'odometry.profile'),
    (None, lambda d: d['odometry']['stressed'].update(encoder_noise=-0.1), r'encoder_noise'),
    (None, lambda d: d['drive'].update(wheels=['a', 'b']), r'drive.wheels'),
    (None, lambda d: d['sensors']['camera'].update(xyz=[0.35, 0.0]), r'expected 3 items'),
])
def test_invalid_configs_fail_loudly(tmp_path, scenario_edit, robot_edit, match):
    with pytest.raises(ConfigError, match=match):
        load_config(write_variant(tmp_path, scenario_edit, robot_edit))


def test_bad_overrides_fail_loudly():
    with pytest.raises(ConfigError, match='unknown key'):
        load_config(cli_overrides=['rendering.dlaa=1'])
    with pytest.raises(ConfigError, match='extrinsic_to_imu'):
        load_config(cli_overrides=['robot.sensors.lidar.extrinsic_to_imu=[0, 0, 0.5]'])
    with pytest.raises(ConfigError, match='antialiasing_op'):
        load_config(cli_overrides={'rendering.antialiasing_op': 0})


def test_check_assets(tmp_path):
    with pytest.raises(ConfigError, match='urdf_path: file not found'):
        load_config(write_variant(tmp_path, robot_edit=lambda d: d['ros2'].update(urdf_path=str(tmp_path / 'nope.urdf'))),
                    check_assets=True)
    fake_usd = tmp_path / 'rover.usdz'
    fake_usd.write_bytes(b'')
    load_config(write_variant(tmp_path, robot_edit=lambda d: d.update(asset=str(fake_usd))), check_assets=True)


# ---------- URDF ----------

def _xyz(joint):
    return tuple(float(v) for v in joint.find('origin').get('xyz').split())


def _rpy(joint):
    return tuple(float(v) for v in joint.find('origin').get('rpy', '0 0 0').split())


def test_urdf_structure(urdf, cfg):
    links = {l.get('name') for l in urdf.findall('link')}
    joints = {j.get('name'): j for j in urdf.findall('joint')}
    assert urdf.get('name') == 'ugv_ratel_x'
    for f in ('base_link', 'chassis_link', 'mast_link', 'imu_link', 'lidar_link', 'camera_link', 'camera_optical',
              'thermal_link', 'gnss_link'):
        assert f in links
    for name in rs.WHEEL_JOINTS:
        j = joints[name]
        assert j.get('type') == 'continuous' and j.find('axis').get('xyz') == '0 1 0'
    assert sum(j.get('type') == 'continuous' for j in joints.values()) == 6
    # Every joint references existing links and every link except base_link has exactly one parent.
    children = [j.find('child').get('link') for j in joints.values()]
    assert sorted(children) == sorted(links - {'base_link'})
    assert all(j.find('parent').get('link') in links for j in joints.values())
    box = urdf.find("link[@name='chassis_link']/collision/geometry/box").get('size')
    d = cfg.robot.dimensions
    assert tuple(map(float, box.split())) == (d.length_m, d.width_m, d.chassis_height_m) == (1.024, 0.645, 0.34)
    mass = sum(float(m.get('value')) for m in urdf.iter('mass'))
    assert math.isclose(mass, cfg.robot.mass_kg)


def test_urdf_wheel_geometry_matches_yaml(urdf, cfg):
    d = cfg.robot.dimensions
    joints = {j.get('name'): j for j in urdf.findall('joint')}
    for w in cfg.robot.drive.wheels:
        along, side = w.split('_')
        x, y, z = _xyz(joints[f'{w}_wheel_joint'])
        assert math.isclose(x, {'front': 1, 'mid': 0, 'rear': -1}[along] * d.wheelbase_m / 2, abs_tol=1e-9)
        assert math.isclose(y, (1 if side == 'left' else -1) * d.track_width_m / 2, abs_tol=1e-9)
        assert math.isclose(z, d.wheel_radius_m)
        cyl = urdf.find(f"link[@name='{w}_wheel']/collision/geometry/cylinder")
        assert float(cyl.get('radius')) == d.wheel_radius_m


def test_urdf_sensor_offsets_match_yaml(urdf, cfg):
    joints = {j.find('child').get('link'): j for j in urdf.findall('joint')}

    def in_base(link):  # sensor joints are pure translations up to camera_optical
        xyz = [0.0, 0.0, 0.0]
        while link != 'base_link':
            j = joints[link]
            xyz = [a + b for a, b in zip(xyz, _xyz(j))]
            link = j.find('parent').get('link')
        return tuple(xyz)

    s = cfg.robot.sensors
    for sensor in (s.imu, s.lidar, s.thermal, s.gnss):
        assert in_base(sensor.frame_id) == pytest.approx(sensor.xyz, abs=1e-9)
    assert in_base('camera_link') == pytest.approx(s.camera.xyz, abs=1e-9)
    assert joints['lidar_link'].find('parent').get('link') == 'imu_link'
    assert _xyz(joints['lidar_link']) == pytest.approx(s.lidar.extrinsic_to_imu, abs=1e-9)
    assert _xyz(joints['camera_optical']) == (0.0, 0.0, 0.0)
    assert _rpy(joints['camera_optical']) == pytest.approx(rs.OPTICAL_RPY, abs=1e-6)


# ---------- ROS 2 schema ----------

def test_tf_tree_has_unique_ownership():
    parent = rs.validate_tf_tree()
    assert parent['base_link'].parent == 'odom' and parent['odom'].parent == 'map'
    assert parent['lidar_link'].parent == 'imu_link' and parent['body'].parent == 'camera_init'
    assert parent['camera_optical'].parent == 'camera_link'


def test_tf_tree_rejects_conflicts():
    with pytest.raises(ValueError, match='two parents'):
        rs.validate_tf_tree(rs.TF_TREE + (rs.TfEdge('base_link', 'camera_optical', 'live_slam', False),))
    with pytest.raises(ValueError, match='non-canonical'):
        rs.validate_tf_tree(rs.TF_TREE + (rs.TfEdge('base_link', 'velodyne', 'x', True),))
    with pytest.raises(ValueError, match='not map'):
        rs.validate_tf_tree((rs.TfEdge('odom', 'base_link', 'x', False),))


def test_urdf_edges_are_owned_by_robot_state_publisher(urdf):
    owner = {(e.parent, e.child): e.owner for e in rs.TF_TREE}
    for j in urdf.findall('joint'):
        edge = (j.find('parent').get('link'), j.find('child').get('link'))
        assert owner.get(edge) == rs.RSP, edge
    rsp_edges = {k for k, v in owner.items() if v == rs.RSP}
    assert len(rsp_edges) == len(urdf.findall('joint'))


def test_build_tf_spec_matches_urdf(cfg, urdf):
    joints = {(j.find('parent').get('link'), j.find('child').get('link')): j for j in urdf.findall('joint')}
    spec = rs.build_tf_spec(cfg)
    assert spec == rs.build_tf_spec(cfg.robot)
    assert {t['child'] for t in spec} == {'imu_link', 'lidar_link', 'camera_link', 'camera_optical', 'thermal_link', 'gnss_link'}
    for t in spec:
        j = joints[(t['parent'], t['child'])]
        assert t['xyz'] == pytest.approx(_xyz(j), abs=1e-9)
        assert t['rpy'] == pytest.approx(_rpy(j), abs=1e-6)
        assert sum(q * q for q in t['quat']) == pytest.approx(1.0)
    opt = next(t for t in spec if t['child'] == 'camera_optical')
    assert opt['quat'] == pytest.approx((-0.5, 0.5, -0.5, 0.5))


def test_topics_are_consistent():
    names = list(rs.TOPICS.values())
    assert len(names) == len(set(names)), 'two keys share a canonical topic'
    legacy = list(rs.LEGACY_TOPICS.items())
    for key, name in legacy:  # a legacy alias may only equal its own canonical name
        assert all(name != n for k, n in rs.TOPICS.items() if k != key), (key, name)
    assert len({n for _, n in legacy}) == len(legacy)
    frames = set(rs.FRAMES.values())
    for key, t in rs.TOPIC_SPECS.items():
        assert t.name.startswith('/') and t.qos in rs.QOS and t.msg_type.count('/') == 2
        assert t.frame_id is None or t.frame_id in frames, key
    assert rs.canonical_topic('lidar') == '/velodyne_points'
    assert rs.canonical_topic('lidar', legacy=True) == '/solarlab/lidar'
    assert rs.canonical_topic('odom', legacy=True) == '/rover/odom'
    assert rs.canonical_topic('/custom') == '/custom'
    with pytest.raises(KeyError):
        rs.canonical_topic('nope')


def test_twin_legacy_names_match_bridge_convention():
    # twin/bridge.py publishes key k as '/solarlab/' + k; the legacy table must reproduce those names.
    for key in ('rgb', 'depth', 'semantic', 'instance', 'thermal', 'camera_info', 'thermal_info', 'lidar', 'scan',
                'imu', 'gnss', 'joint_states', 'electrical', 'environment'):
        assert rs.canonical_topic(key, legacy=True) == f'/solarlab/{key}'
    assert rs.canonical_topic('wheel_odom', legacy=True) == '/solarlab/wheel'
    assert rs.canonical_topic('gt_odom', legacy=True) == '/solarlab/gt/odom'


def test_schemas_import_without_ros_or_isaac():
    import subprocess
    code = ("import sys, maps.ros2_schema, maps.config_schema; "
            "bad = {'rclpy', 'pxr', 'isaacsim', 'omni'} & set(sys.modules); assert not bad, bad")
    subprocess.run([sys.executable, '-c', code], cwd=ROOT, check=True)
