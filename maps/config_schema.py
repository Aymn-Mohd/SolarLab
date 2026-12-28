"""Strict, pure-Python schema for SolarLab scenario + robot YAML (stdlib + PyYAML only).

    from maps.config_schema import load_config
    cfg = load_config()                                   # configs/solarlab.yaml
    cfg = load_config(robot_override='ugv_ratel_x', map_override='europe',
                      cli_overrides=['rendering.antialiasing_op=3', 'runtime.headless=true'])

Every YAML mapping must match its dataclass exactly: unknown or missing keys raise ConfigError.
Relative paths are resolved against the YAML file that declares them.
"""
from __future__ import annotations

import dataclasses as dc
import typing
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SCENARIO = ROOT / 'configs' / 'solarlab.yaml'
ROBOTS_DIR = ROOT / 'configs' / 'robots'
WHEELS = ('front_left', 'mid_left', 'rear_left', 'front_right', 'mid_right', 'rear_right')
ROTORS = ('front_left', 'front_right', 'rear_left', 'rear_right')
EXTRINSIC_TOL_M = 1e-6


class ConfigError(ValueError):
    pass


Vec3 = typing.Tuple[float, float, float]


@dc.dataclass(frozen=True)
class Dimensions:
    width_m: float
    length_m: float
    height_m: float
    chassis_height_m: float
    wheel_radius_m: float
    wheel_width_m: float
    track_width_m: float
    wheelbase_m: float


@dc.dataclass(frozen=True)
class Drive:
    type: str
    wheels: typing.Tuple[str, ...]


@dc.dataclass(frozen=True)
class Power:
    battery_wh: float
    drive_w: float
    idle_w: float
    payload_w: float


@dc.dataclass(frozen=True)
class Dynamics:
    mode: str
    max_linear_mps: float
    max_angular_rps: float
    longitudinal_slip_coeff: float
    lateral_slip_coeff: float
    lookahead_m: float
    kp_linear: float
    kp_angular: float
    wheel_damping: float
    chassis_linear_damping: float
    chassis_angular_damping: float


@dc.dataclass(frozen=True)
class OdometryProfile:
    slip_scale: float      # multiplies dynamics.longitudinal_slip_coeff / lateral_slip_coeff
    gyr_bias: float        # initial z-gyro bias, rad/s
    gyr_bias_rw: float     # gyro bias random walk, rad/s/sqrt(s)
    encoder_noise: float   # relative 1-sigma noise on wheel-derived speed per step


@dc.dataclass(frozen=True)
class Odometry:
    profile: str
    nominal: OdometryProfile
    stressed: OdometryProfile


@dc.dataclass(frozen=True)
class Imu:
    frame_id: str
    xyz: Vec3
    rate_hz: float
    acc_noise: float
    gyr_noise: float


@dc.dataclass(frozen=True)
class Lidar:
    frame_id: str
    xyz: Vec3
    extrinsic_to_imu: Vec3
    config: str
    variant: str
    rate_hz: float
    range_min: float
    range_max: float
    range_noise: float


@dc.dataclass(frozen=True)
class Camera:
    frame_id: str
    xyz: Vec3
    width: int
    height: int
    focal_mm: float
    aperture_mm: float
    depth_min: float
    depth_max: float
    night_disable_rgb: bool


@dc.dataclass(frozen=True)
class Mount:
    frame_id: str
    xyz: Vec3


@dc.dataclass(frozen=True)
class Sensors:
    imu: Imu
    lidar: Lidar
    camera: Camera
    thermal: Mount
    gnss: Mount


@dc.dataclass(frozen=True)
class RobotRos2:
    domain_id: int
    localhost_only: bool
    publish_odom_tf: bool
    urdf_path: Path


@dc.dataclass(frozen=True)
class RobotConfig:
    name: str
    title: str
    asset: Path
    scale: float
    dimensions: Dimensions
    drive: Drive
    mass_kg: float
    power: Power
    dynamics: Dynamics
    odometry: Odometry
    sensors: Sensors
    ros2: RobotRos2


@dc.dataclass(frozen=True)
class UavDimensions:
    width_m: float
    length_m: float
    height_m: float
    chassis_height_m: float
    rotor_radius_m: float
    arm_length_m: float


@dc.dataclass(frozen=True)
class UavDrive:
    type: str
    rotors: typing.Tuple[str, ...]
    spin_dirs: typing.Tuple[int, ...]


@dc.dataclass(frozen=True)
class UavPower:
    battery_wh: float
    hover_w: float
    cruise_w: float
    idle_w: float
    payload_w: float


@dc.dataclass(frozen=True)
class UavDynamics:
    mode: str
    max_speed_mps: float
    cruise_speed_mps: float
    max_climb_mps: float
    max_yaw_rps: float
    max_tilt_deg: float
    thrust_to_weight: float
    drag_coeff: float
    min_altitude_m: float
    cruise_altitude_m: float
    max_altitude_m: float
    kp_pos: float
    kd_vel: float
    kp_att: float
    kd_rate: float


@dc.dataclass(frozen=True)
class UavImu:
    frame_id: str
    xyz: Vec3
    rate_hz: float
    acc_noise: float
    gyr_noise: float
    acc_bias_rw: float
    gyr_bias_rw: float


@dc.dataclass(frozen=True)
class UavCamera:
    frame_id: str
    xyz: Vec3
    pitch_deg: float
    width: int
    height: int
    rate_hz: float
    focal_mm: float
    aperture_mm: float
    depth_min: float
    depth_max: float
    night_disable_rgb: bool


@dc.dataclass(frozen=True)
class Altimeter:
    frame_id: str
    xyz: Vec3
    rate_hz: float
    range_min: float
    range_max: float
    range_noise: float


@dc.dataclass(frozen=True)
class UavLidar:
    frame_id: str
    xyz: Vec3
    rate_hz: float
    config: str      # Isaac Sim RTX lidar model and variant
    variant: str
    range_min: float
    range_max: float
    range_noise: float


@dc.dataclass(frozen=True)
class UavSensors:
    imu: UavImu
    lidar: UavLidar
    camera: UavCamera
    altimeter: Altimeter
    downward_camera: Mount
    gnss: Mount


@dc.dataclass(frozen=True)
class UavRobotConfig:
    name: str
    title: str
    asset: Path
    scale: float
    dimensions: UavDimensions
    drive: UavDrive
    mass_kg: float
    power: UavPower
    dynamics: UavDynamics
    sensors: UavSensors
    ros2: RobotRos2


@dc.dataclass(frozen=True)
class Runtime:
    headless: bool
    ros2_enabled: bool
    live_weather: bool
    night_mode: bool
    variable_speed: bool
    physics_mode: str


@dc.dataclass(frozen=True)
class Rendering:
    mode: str
    antialiasing_op: int
    dlss_exec_mode: int
    width: int
    height: int


@dc.dataclass(frozen=True)
class Localization:
    method: str
    lio_config: Path
    speed_mps: float
    step_m: float
    warmup_s: float
    voxel_res_m: float


@dc.dataclass(frozen=True)
class Scenario:
    map: str
    robot: str
    maps_config: Path
    runtime: Runtime
    rendering: Rendering
    localization: Localization


@dc.dataclass(frozen=True)
class SolarLabConfig:
    scenario_path: Path
    scenario: Scenario
    robot: typing.Union[RobotConfig, UavRobotConfig]
    map: dict  # the selected entry of maps.yaml `maps` (validated by maps/prepare.py, kept as-is)

    @property
    def map_name(self):
        return self.scenario.map

    @property
    def is_drone(self) -> bool:
        return isinstance(self.robot, UavRobotConfig)


# ---------- generic strict builder ----------

def _fail(where, msg):
    raise ConfigError(f'{where}: {msg}')


def _coerce(tp, value, where, base):
    origin = typing.get_origin(tp)
    if dc.is_dataclass(tp):
        return _build(tp, value, where, base)
    if tp is Path:
        if not isinstance(value, str) or not value:
            _fail(where, f'expected a path string, got {value!r}')
        p = Path(value)
        return p if p.is_absolute() else (base / p).resolve()
    if origin is tuple:
        args = typing.get_args(tp)
        if not isinstance(value, list):
            _fail(where, f'expected a list, got {value!r}')
        if args[-1] is Ellipsis:
            return tuple(_coerce(args[0], v, f'{where}[{i}]', base) for i, v in enumerate(value))
        if len(value) != len(args):
            _fail(where, f'expected {len(args)} items, got {len(value)}')
        return tuple(_coerce(a, v, f'{where}[{i}]', base) for i, (a, v) in enumerate(zip(args, value)))
    if tp is dict:
        if not isinstance(value, dict):
            _fail(where, f'expected a mapping, got {value!r}')
        return value
    if tp is bool:
        if not isinstance(value, bool):
            _fail(where, f'expected true/false, got {value!r}')
        return value
    if tp is int:
        if isinstance(value, bool) or not isinstance(value, int):
            _fail(where, f'expected an integer, got {value!r}')
        return value
    if tp is float:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            _fail(where, f'expected a number, got {value!r}')
        return float(value)
    if tp is str:
        if not isinstance(value, str) or not value:
            _fail(where, f'expected a non-empty string, got {value!r}')
        return value
    raise TypeError(f'{where}: unsupported schema type {tp!r}')


def _build(cls, data, where, base):
    if not isinstance(data, dict):
        _fail(where, f'expected a mapping, got {type(data).__name__}')
    hints = typing.get_type_hints(cls)
    names = [f.name for f in dc.fields(cls)]
    unknown = sorted(set(data) - set(names))
    missing = [n for n in names if n not in data]
    if unknown:
        _fail(where, f'unknown key(s) {unknown}; allowed: {names}')
    if missing:
        _fail(where, f'missing key(s) {missing}')
    return cls(**{n: _coerce(hints[n], data[n], f'{where}.{n}', base) for n in names})


def _read_yaml(path):
    path = Path(path)
    if not path.is_file():
        raise ConfigError(f'{path}: file not found')
    with path.open() as f:
        data = yaml.safe_load(f)
    if not isinstance(data, dict):
        raise ConfigError(f'{path}: top level must be a mapping')
    return data


def _apply_overrides(data, overrides, where):
    """Apply 'a.b.c=value' strings (value parsed as YAML) or a {dotted: value} mapping to raw YAML data."""
    items = overrides.items() if isinstance(overrides, dict) else [_split_override(o, where) for o in overrides]
    for dotted, value in items:
        *parents, leaf = dotted.split('.')
        node = data
        for k in parents:
            if not isinstance(node.get(k), dict):
                _fail(where, f'override {dotted!r}: {k!r} is not a section')
            node = node[k]
        if leaf not in node:
            _fail(where, f'override {dotted!r}: unknown key {leaf!r}')
        node[leaf] = value
    return data


def _split_override(item, where):
    if '=' not in item:
        _fail(where, f'override {item!r} must look like section.key=value')
    k, v = item.split('=', 1)
    return k.strip(), yaml.safe_load(v)


# ---------- semantic checks ----------

def _check(cond, where, msg):
    if not cond:
        _fail(where, msg)


def _positive(obj, where, *names):
    for n in names:
        _check(getattr(obj, n) > 0, f'{where}.{n}', f'must be > 0, got {getattr(obj, n)}')


def _nonneg(obj, where, *names):
    for n in names:
        _check(getattr(obj, n) >= 0, f'{where}.{n}', f'must be >= 0, got {getattr(obj, n)}')


def validate_robot(r: RobotConfig, where='robot'):
    d = r.dimensions
    _positive(r, where, 'scale', 'mass_kg')
    _positive(d, f'{where}.dimensions', *[f.name for f in dc.fields(d)])
    _check(d.track_width_m + d.wheel_width_m <= d.width_m + 1e-6, f'{where}.dimensions',
           'track_width_m + wheel_width_m exceeds width_m')
    _check(d.wheelbase_m + 2 * d.wheel_radius_m <= d.length_m + 0.3, f'{where}.dimensions',
           'wheelbase_m + wheel diameter is far longer than length_m')
    _check(r.drive.type == 'skid_steer', f'{where}.drive.type', f'only skid_steer is supported, got {r.drive.type!r}')
    _check(tuple(r.drive.wheels) == WHEELS, f'{where}.drive.wheels', f'must be {list(WHEELS)}')
    _positive(r.power, f'{where}.power', 'battery_wh')
    _nonneg(r.power, f'{where}.power', 'drive_w', 'idle_w', 'payload_w')
    y = r.dynamics
    _check(y.mode in ('physics', 'kinematic'), f'{where}.dynamics.mode', f'must be physics|kinematic, got {y.mode!r}')
    _positive(y, f'{where}.dynamics', 'max_linear_mps', 'max_angular_rps', 'lookahead_m', 'kp_linear', 'kp_angular')
    _nonneg(y, f'{where}.dynamics', 'wheel_damping', 'chassis_linear_damping', 'chassis_angular_damping')
    for n in ('longitudinal_slip_coeff', 'lateral_slip_coeff'):
        _check(0 <= getattr(y, n) < 1, f'{where}.dynamics.{n}', 'must be in [0, 1)')
    o = r.odometry
    _check(o.profile in ('nominal', 'stressed'), f'{where}.odometry.profile', f'must be nominal|stressed, got {o.profile!r}')
    for name in ('nominal', 'stressed'):
        pr = getattr(o, name)
        _nonneg(pr, f'{where}.odometry.{name}', 'slip_scale', 'gyr_bias_rw', 'encoder_noise')
        _check(abs(pr.gyr_bias) < 0.1, f'{where}.odometry.{name}.gyr_bias', 'must be |bias| < 0.1 rad/s')
        _check(pr.slip_scale * max(y.longitudinal_slip_coeff, y.lateral_slip_coeff) < 1,
               f'{where}.odometry.{name}.slip_scale', 'slip_scale * slip coefficient must stay below 1')
    s = r.sensors
    imu, lidar, cam = s.imu, s.lidar, s.camera
    _positive(imu, f'{where}.sensors.imu', 'rate_hz')
    _nonneg(imu, f'{where}.sensors.imu', 'acc_noise', 'gyr_noise')
    _positive(lidar, f'{where}.sensors.lidar', 'rate_hz', 'range_min')
    _nonneg(lidar, f'{where}.sensors.lidar', 'range_noise')
    _check(lidar.range_max > lidar.range_min, f'{where}.sensors.lidar', 'range_max must exceed range_min')
    delta = [a - b for a, b in zip(lidar.xyz, imu.xyz)]
    _check(all(abs(x - e) <= EXTRINSIC_TOL_M for x, e in zip(delta, lidar.extrinsic_to_imu)),
           f'{where}.sensors.lidar.extrinsic_to_imu',
           f'{list(lidar.extrinsic_to_imu)} != lidar.xyz - imu.xyz = {[round(x, 6) for x in delta]}')
    _positive(cam, f'{where}.sensors.camera', 'width', 'height', 'focal_mm', 'aperture_mm', 'depth_min')
    _check(cam.depth_max > cam.depth_min, f'{where}.sensors.camera', 'depth_max must exceed depth_min')
    frames = [imu.frame_id, lidar.frame_id, cam.frame_id, s.thermal.frame_id, s.gnss.frame_id]
    _check(len(set(frames)) == len(frames), f'{where}.sensors', f'duplicate frame_id in {frames}')
    _check(0 <= r.ros2.domain_id <= 232, f'{where}.ros2.domain_id', 'must be in [0, 232]')


def validate_uav_robot(r: UavRobotConfig, where='robot'):
    d = r.dimensions
    _positive(r, where, 'scale', 'mass_kg')
    _positive(d, f'{where}.dimensions', *[f.name for f in dc.fields(d)])
    _check(2 * (d.arm_length_m * 0.70710678 + d.rotor_radius_m) <= max(d.width_m, d.length_m) + 0.08,
           f'{where}.dimensions', 'propeller span exceeds overall width_m/length_m')
    _check(r.drive.type == 'quadrotor', f'{where}.drive.type', f'expected quadrotor, got {r.drive.type!r}')
    _check(tuple(r.drive.rotors) == ROTORS, f'{where}.drive.rotors', f'must be {list(ROTORS)}')
    _check(len(r.drive.spin_dirs) == 4 and all(v in (-1, 1) for v in r.drive.spin_dirs) and sum(r.drive.spin_dirs) == 0,
           f'{where}.drive.spin_dirs', 'must be 4 balanced +/-1 spin directions')
    _positive(r.power, f'{where}.power', 'battery_wh', 'hover_w', 'cruise_w')
    _nonneg(r.power, f'{where}.power', 'idle_w', 'payload_w')
    y = r.dynamics
    _check(y.mode in ('physics', 'kinematic'), f'{where}.dynamics.mode', f'must be physics|kinematic, got {y.mode!r}')
    _positive(y, f'{where}.dynamics', 'max_speed_mps', 'cruise_speed_mps', 'max_climb_mps', 'max_yaw_rps',
              'max_tilt_deg', 'thrust_to_weight', 'min_altitude_m', 'cruise_altitude_m', 'max_altitude_m',
              'kp_pos', 'kd_vel', 'kp_att', 'kd_rate')
    _nonneg(y, f'{where}.dynamics', 'drag_coeff')
    _check(y.cruise_speed_mps <= y.max_speed_mps, f'{where}.dynamics', 'cruise_speed_mps exceeds max_speed_mps')
    _check(0 < y.max_tilt_deg <= 60.0, f'{where}.dynamics.max_tilt_deg', 'must be in (0, 60]')
    _check(y.thrust_to_weight > 1.2, f'{where}.dynamics.thrust_to_weight', 'must exceed 1.2 to hover safely')
    _check(y.min_altitude_m <= y.cruise_altitude_m <= y.max_altitude_m, f'{where}.dynamics',
           'must satisfy min_altitude_m <= cruise_altitude_m <= max_altitude_m')
    s = r.sensors
    imu, lidar, cam, alt = s.imu, s.lidar, s.camera, s.altimeter
    _positive(lidar, f'{where}.sensors.lidar', 'rate_hz', 'range_min')
    _nonneg(lidar, f'{where}.sensors.lidar', 'range_noise')
    _check(lidar.range_max > lidar.range_min, f'{where}.sensors.lidar', 'range_max must exceed range_min')
    _positive(imu, f'{where}.sensors.imu', 'rate_hz')
    _nonneg(imu, f'{where}.sensors.imu', 'acc_noise', 'gyr_noise', 'acc_bias_rw', 'gyr_bias_rw')
    _positive(cam, f'{where}.sensors.camera', 'width', 'height', 'rate_hz', 'focal_mm', 'aperture_mm', 'depth_min')
    _check(cam.depth_max > cam.depth_min, f'{where}.sensors.camera', 'depth_max must exceed depth_min')
    _check(-85.0 <= cam.pitch_deg <= 45.0, f'{where}.sensors.camera.pitch_deg', 'must be in [-85, 45]')
    _positive(alt, f'{where}.sensors.altimeter', 'rate_hz', 'range_min')
    _nonneg(alt, f'{where}.sensors.altimeter', 'range_noise')
    _check(alt.range_max > alt.range_min, f'{where}.sensors.altimeter', 'range_max must exceed range_min')
    frames = [imu.frame_id, lidar.frame_id, cam.frame_id, alt.frame_id, s.downward_camera.frame_id, s.gnss.frame_id]
    _check(len(set(frames)) == len(frames), f'{where}.sensors', f'duplicate frame_id in {frames}')
    _check(0 <= r.ros2.domain_id <= 232, f'{where}.ros2.domain_id', 'must be in [0, 232]')


def validate_scenario(sc: Scenario, maps_yaml: dict, where='scenario'):
    maps = maps_yaml.get('maps')
    _check(isinstance(maps, dict) and sc.map in maps, f'{where}.map',
           f'{sc.map!r} not in {sc.maps_config} maps: {sorted(maps or {})}')
    _check(sc.runtime.physics_mode in ('physics', 'kinematic'), f'{where}.runtime.physics_mode',
           f'must be physics|kinematic, got {sc.runtime.physics_mode!r}')
    g = sc.rendering
    _check(g.mode in ('ray_tracing', 'path_tracing'), f'{where}.rendering.mode', f'must be ray_tracing|path_tracing, got {g.mode!r}')
    _check(g.antialiasing_op in (1, 3, 4), f'{where}.rendering.antialiasing_op',
           f'must be 1 (FXAA), 3 (DLSS) or 4 (DLAA), got {g.antialiasing_op}')
    _check(g.dlss_exec_mode in (0, 1, 2), f'{where}.rendering.dlss_exec_mode', f'must be 0, 1 or 2, got {g.dlss_exec_mode}')
    _check(64 <= g.width <= 7680 and 64 <= g.height <= 4320, f'{where}.rendering', f'resolution {g.width}x{g.height} out of range')
    loc = sc.localization
    _check(loc.method in ('fast_lio2', 'ground_truth'), f'{where}.localization.method',
           f'must be fast_lio2|ground_truth, got {loc.method!r}')
    _positive(loc, f'{where}.localization', 'speed_mps', 'step_m', 'voxel_res_m')
    _nonneg(loc, f'{where}.localization', 'warmup_s')


def _check_files(cfg: SolarLabConfig):
    for where, p in (('robot.ros2.urdf_path', cfg.robot.ros2.urdf_path),
                     ('robot.asset', cfg.robot.asset),
                     ('scenario.localization.lio_config', cfg.scenario.localization.lio_config)):
        _check(Path(p).is_file(), where, f'file not found: {p}')


# ---------- public API ----------

def load_config(scenario_path=DEFAULT_SCENARIO, robot_override=None, map_override=None,
                cli_overrides=None, check_assets=False) -> SolarLabConfig:
    """Compose + validate scenario, robot profile and map entry.

    cli_overrides: list of 'section.key=value' (or a {dotted: value} dict); a leading 'robot.' targets the
    robot profile (e.g. 'robot.dynamics.max_linear_mps=0.8'), everything else targets the scenario.
    check_assets: also require the URDF, robot USD asset and LIO config files to exist.
    """
    scenario_path = Path(scenario_path).resolve()
    raw = _read_yaml(scenario_path)
    if map_override is not None:
        raw['map'] = map_override
    if robot_override is not None:
        raw['robot'] = robot_override
    over = cli_overrides or []
    pairs = list(over.items()) if isinstance(over, dict) else [_split_override(o, str(scenario_path)) for o in over]
    scen_over = {k: v for k, v in pairs if not k.startswith('robot.')}
    robot_over = {k[len('robot.'):]: v for k, v in pairs if k.startswith('robot.')}
    _apply_overrides(raw, scen_over, str(scenario_path))
    scenario = _build(Scenario, raw, str(scenario_path), scenario_path.parent)

    rp = Path(scenario.robot)  # a profile name under configs/robots, or a .yaml path relative to the scenario
    robot_path = (scenario_path.parent / rp if rp.suffix in ('.yaml', '.yml') else ROBOTS_DIR / f'{rp}.yaml').resolve()
    robot_raw = _apply_overrides(_read_yaml(robot_path), robot_over, str(robot_path))
    is_quad = isinstance(robot_raw.get('drive'), dict) and robot_raw['drive'].get('type') == 'quadrotor'
    robot_cls = UavRobotConfig if is_quad else RobotConfig
    robot = _build(robot_cls, robot_raw, str(robot_path), robot_path.parent)
    # Scenario runtime.physics_mode is authoritative for the run.
    robot = dc.replace(robot, dynamics=dc.replace(robot.dynamics, mode=scenario.runtime.physics_mode))
    if is_quad:
        validate_uav_robot(robot, str(robot_path))
    else:
        validate_robot(robot, str(robot_path))

    maps_yaml = _read_yaml(scenario.maps_config)
    validate_scenario(scenario, maps_yaml, str(scenario_path))
    cfg = SolarLabConfig(scenario_path, scenario, robot, maps_yaml['maps'][scenario.map])
    if check_assets:
        _check_files(cfg)
    return cfg


def to_dict(obj):
    """Plain dict (paths as strings) for logging or dumping the resolved config."""
    if dc.is_dataclass(obj):
        return {f.name: to_dict(getattr(obj, f.name)) for f in dc.fields(obj)}
    if isinstance(obj, (tuple, list)):
        return [to_dict(v) for v in obj]
    if isinstance(obj, dict):
        return {k: to_dict(v) for k, v in obj.items()}
    return str(obj) if isinstance(obj, Path) else obj


if __name__ == '__main__':
    import argparse
    import json
    ap = argparse.ArgumentParser(description='Validate and print the resolved SolarLab config')
    ap.add_argument('config', nargs='?', default=str(DEFAULT_SCENARIO))
    ap.add_argument('--robot')
    ap.add_argument('--map')
    ap.add_argument('--set', action='append', default=[], help='section.key=value (repeatable)')
    ap.add_argument('--check-assets', action='store_true')
    a = ap.parse_args()
    print(json.dumps(to_dict(load_config(a.config, a.robot, a.map, a.set, a.check_assets)), indent=2))
