"""Quadrotor physics, flight controller and flight modes.

The controller flies on the simulator's true state: there is no state estimator in the loop.
The noisy IMU, GNSS and altimeter readings are outputs for the programs that consume them.
"""
from __future__ import annotations

import math

import numpy as np
from scipy.spatial.transform import Rotation

GRAVITY = 9.80665
DT = 0.005                 # 200 Hz physics and control
REST_Z = 0.08              # body centre above the ground when parked
LAND_SPEED = 0.6
VELOCITY_TIMEOUT_S = 0.5   # an offboard velocity stream that stops makes the drone hold
MODES = ('IDLE', 'HOLD', 'TAKEOFF', 'GOTO', 'VELOCITY', 'MISSION', 'RTL', 'LAND')


class Drone:
    def __init__(self, cfg, world, seed: int = 100, wind=(0.4, -0.2, 0.0)):
        self.cfg, self.world = cfg, world
        self.rng = np.random.default_rng(seed)
        self.wind = np.asarray(wind, dtype=float)
        self.gyr_bias = self.rng.normal(0.0, 0.008, 3)
        self.acc_bias = self.rng.normal(0.0, 0.06, 3)
        self.radius = 0.5 * cfg.dimensions.width_m
        self.half_height = 0.5 * cfg.dimensions.height_m
        self.home = np.array([*world.pad_xy, REST_Z])
        self.pos = self.home.copy()
        self.vel = np.zeros(3)
        self.acc = np.zeros(3)
        self.quat = np.array([0.0, 0.0, 0.0, 1.0])
        self.omega = np.zeros(3)
        self.t = 0.0
        self.armed = False
        self.landed = True
        self.crashed = ''
        self.mode = 'IDLE'
        self.target = self.pos.copy()
        self.yaw = 0.0
        self.velocity = np.zeros(3)
        self._yaw_rate = 0.0
        self._velocity_t = 0.0
        self.mission: list = []        # [(x, y, z) or 'land' or 'rtl']
        self.mission_index = 0
        self.battery_wh = float(cfg.power.battery_wh)
        self.events: list = []         # text for the operator, drained by the caller
        self._low_battery = False

    # ---------- commands: each returns False when the drone cannot accept it ----------

    @property
    def safe_altitude(self) -> float:
        """Cruise height that clears the tallest panel (Agri's stand 5 m high)."""
        d = self.cfg.dynamics
        return min(max(d.cruise_altitude_m, self.world.top + 1.5), d.max_altitude_m - 0.5)

    def _say(self, text: str) -> None:
        self.events.append(text)

    def arm(self) -> bool:
        if self.crashed or not self.landed or self.battery_fraction < 0.2:
            return False
        if not self.armed:
            self.armed, self.mode = True, 'IDLE'
            self._say('armed')
        return True

    def disarm(self, force: bool = False) -> bool:
        if not (self.landed or force):
            return False
        if self.armed:
            self.armed, self.mode = False, 'IDLE'
            self._say('disarmed')
        return True

    def takeoff(self, altitude: float | None = None) -> bool:
        if not self.armed or not self.landed:
            return False
        z = self.safe_altitude if altitude is None or not math.isfinite(altitude) or altitude <= 0 else altitude
        self.target = np.array([self.pos[0], self.pos[1], self._clip_z(self.world.ground(*self.pos[:2]) + z)])
        self.mode = 'TAKEOFF'
        self._say(f'takeoff to {self.target[2]:.1f} m')
        return True

    def _clip_z(self, z: float) -> float:
        return float(np.clip(z, REST_Z, self.cfg.dynamics.max_altitude_m))

    def _airborne_ready(self) -> bool:
        return self.armed and not self.landed and not self.crashed

    def _fenced(self, x: float, y: float, z: float) -> np.ndarray:
        x0, y0, x1, y1 = self.world.bounds
        return np.array([np.clip(x, x0, x1), np.clip(y, y0, y1), self._clip_z(z)])

    def goto(self, x: float, y: float, z: float, yaw: float | None = None) -> bool:
        """Straight line to the point. There is no obstacle avoidance: stay above the panels."""
        if not self._airborne_ready() or not all(map(math.isfinite, (x, y, z))):
            return False
        self.target = self._fenced(x, y, z)
        if yaw is not None and math.isfinite(yaw):
            self.yaw = yaw
        elif np.linalg.norm(self.target[:2] - self.pos[:2]) > 0.6:
            self.yaw = math.atan2(self.target[1] - self.pos[1], self.target[0] - self.pos[0])
        self.mode = 'GOTO'
        return True

    def set_velocity(self, vx: float, vy: float, vz: float, yaw_rate: float = 0.0, body: bool = True) -> bool:
        if not self._airborne_ready() or not all(map(math.isfinite, (vx, vy, vz, yaw_rate))):
            return False
        if body:  # x forward, y left, rotated by the heading
            c, s = math.cos(self.heading), math.sin(self.heading)
            vx, vy = c * vx - s * vy, s * vx + c * vy
        self.velocity = np.array([vx, vy, vz], dtype=float)
        speed = np.linalg.norm(self.velocity)
        if speed > self.cfg.dynamics.max_speed_mps:
            self.velocity *= self.cfg.dynamics.max_speed_mps / speed
        self._yaw_rate = float(np.clip(yaw_rate, -self.cfg.dynamics.max_yaw_rps, self.cfg.dynamics.max_yaw_rps))
        self._velocity_t, self.mode = self.t, 'VELOCITY'
        return True

    def hold(self) -> bool:
        if not self._airborne_ready():
            return False
        self.target, self.yaw, self.mode = self.pos.copy(), self.heading, 'HOLD'
        return True

    def land(self) -> bool:
        if not self._airborne_ready():
            return False
        self.target, self.mode = self.pos.copy(), 'LAND'
        self._say('landing')
        return True

    def rtl(self) -> bool:
        if not self._airborne_ready():
            return False
        self.mode = 'RTL'
        self._say('returning to launch')
        return True

    def start_mission(self, items=None) -> bool:
        items = self.mission if items is None else list(items)
        if not items or not self.armed or self.crashed:
            return False
        self.mission, self.mission_index = items, 0
        if self.landed and not self.takeoff():
            return False
        if self.mode != 'TAKEOFF':
            self.mode = 'MISSION'
        self._after_takeoff = 'MISSION'
        self._say(f'mission of {len(items)} items started')
        return True

    _after_takeoff = 'HOLD'

    def survey(self, lane_m: float = 6.0) -> list:
        """Lawnmower over the panels at the safe altitude, then return to launch."""
        x0, x1 = self.world.lo[:, 0].min(), self.world.hi[:, 0].max()
        y0, y1 = self.world.lo[:, 1].min(), self.world.hi[:, 1].max()
        items = []
        for i, y in enumerate(np.linspace(y0, y1, max(2, int(math.ceil((y1 - y0) / lane_m)) + 1))):
            items += [(x, float(y), self.safe_altitude) for x in ((x0, x1) if i % 2 == 0 else (x1, x0))]
        return items + ['rtl']

    # ---------- state ----------

    @property
    def rotation(self) -> np.ndarray:
        return Rotation.from_quat(self.quat).as_matrix()

    @property
    def heading(self) -> float:
        r = self.rotation
        return math.atan2(r[1, 0], r[0, 0])

    @property
    def battery_fraction(self) -> float:
        return self.battery_wh / self.cfg.power.battery_wh

    def imu(self):
        """(specific force, angular rate) in the body frame, with bias and noise."""
        n = self.cfg.sensors.imu
        force = self.rotation.T @ (self.acc + [0.0, 0.0, GRAVITY])
        return (force + self.acc_bias + self.rng.normal(0.0, n.acc_noise, 3),
                self.omega + self.gyr_bias + self.rng.normal(0.0, n.gyr_noise, 3))

    def gnss(self, noise_xy: float = 0.4, noise_z: float = 0.8) -> np.ndarray:
        return self.pos + self.rng.normal(0.0, [noise_xy, noise_xy, noise_z])

    def altimeter(self):
        """Downward range in metres, or None out of the sensor's range."""
        a = self.cfg.sensors.altimeter
        r = (self.pos[2] - self.world.surface_below(self.pos)) / max(0.25, self.rotation[2, 2])
        return float(r + self.rng.normal(0.0, a.range_noise)) if a.range_min <= r <= a.range_max else None

    # ---------- 200 Hz update ----------

    def _velocity_setpoint(self) -> np.ndarray:
        d = self.cfg.dynamics
        if self.mode == 'VELOCITY':
            if self.t - self._velocity_t > VELOCITY_TIMEOUT_S:
                self.hold()
            else:
                self.yaw += self._yaw_rate * DT
                return self.velocity
        if self.mode == 'MISSION':
            item = self.mission[self.mission_index]
            if item == 'land':
                self.land()
            elif item == 'rtl':
                self.rtl()
            else:
                self.target = self._fenced(*item)
                delta = self.target[:2] - self.pos[:2]
                if np.linalg.norm(delta) > 0.8:
                    self.yaw = math.atan2(delta[1], delta[0])
                if np.linalg.norm(self.target - self.pos) < 0.5:
                    self._say(f'reached waypoint {self.mission_index + 1}')
                    if self.mission_index + 1 < len(self.mission):
                        self.mission_index += 1
                    else:
                        self.hold()
        if self.mode == 'TAKEOFF' and abs(self.pos[2] - self.target[2]) < 0.25 and np.linalg.norm(self.vel) < 0.6:
            self.mode, self._after_takeoff = self._after_takeoff, 'HOLD'
        if self.mode == 'RTL':
            z = self.world.ground(*self.pos[:2]) + self.safe_altitude
            away = np.linalg.norm(self.pos[:2] - self.home[:2]) > 0.3
            # Climb first, cross at a height that clears the panels, then come down.
            if away and self.pos[2] < z - 0.4:
                self.target = np.array([self.pos[0], self.pos[1], self._clip_z(z)])
            else:
                self.target = self._fenced(self.home[0], self.home[1], z)
                if away:
                    self.yaw = math.atan2(self.home[1] - self.pos[1], self.home[0] - self.pos[0])
                elif np.linalg.norm(self.vel[:2]) < 0.3:
                    self.target, self.mode = self.home.copy(), 'LAND'
        error = self.target - self.pos
        if self.mode == 'LAND':
            v = np.clip(1.6 * error, -0.8, 0.8)
            v[2] = -min(LAND_SPEED, 0.15 + 0.6 * max(0.0, self.pos[2] - self.world.surface_below(self.pos) - REST_Z))
            return v
        v = d.kp_pos * error
        speed = np.linalg.norm(v[:2])
        if speed > d.cruise_speed_mps:
            v[:2] *= d.cruise_speed_mps / speed
        v[2] = np.clip(v[2], -d.max_climb_mps, d.max_climb_mps)
        return v

    def _control(self):
        """Velocity setpoint -> tilt-limited acceleration -> (thrust, body rates)."""
        d, m = self.cfg.dynamics, self.cfg.mass_kg
        acc = d.kd_vel * (self._velocity_setpoint() - self.vel) + [0.0, 0.0, GRAVITY]
        acc[2] = max(3.5, acc[2])
        limit = acc[2] * math.tan(math.radians(max(5.0, d.max_tilt_deg - 2.0)))
        horizontal = np.linalg.norm(acc[:2])
        if horizontal > limit:
            acc[:2] *= limit / horizontal
        r = self.rotation
        up, want = r[:, 2], acc / np.linalg.norm(acc)
        axis = np.cross(up, want)
        sin = np.linalg.norm(axis)
        tilt_error = r.T @ (axis / sin * math.atan2(sin, up @ want)) if sin > 1e-9 else np.zeros(3)
        yaw_error = math.atan2(math.sin(self.yaw - self.heading), math.cos(self.yaw - self.heading))
        rates = d.kp_att * tilt_error
        rates[2] = np.clip(2.0 * yaw_error, -d.max_yaw_rps, d.max_yaw_rps)
        thrust = float(np.clip(m * (acc @ up), 0.0, m * GRAVITY * d.thrust_to_weight))
        return thrust, np.clip(rates, -6.0, 6.0)

    def step(self) -> None:
        d, p, m = self.cfg.dynamics, self.cfg.power, self.cfg.mass_kg
        powered = self.armed and self.mode != 'IDLE' and not self.crashed and self.battery_wh > 0
        thrust, rates = self._control() if powered else (0.0, np.zeros(3))
        self.omega += min(1.0, DT / 0.035) * (rates - self.omega)  # inner-loop rate response
        self.quat = (Rotation.from_quat(self.quat) * Rotation.from_rotvec(self.omega * DT)).as_quat()
        rest = self.world.surface_below(self.pos) + REST_Z
        air = self.vel - self.wind
        lift = self.rotation[:, 2] * thrust
        acc = lift / m + [0.0, 0.0, -GRAVITY] - d.drag_coeff * air * (0.4 + 0.12 * np.linalg.norm(air)) / m
        if self.landed and lift[2] <= m * GRAVITY:
            acc = np.zeros(3)
        else:
            self.landed = False
        self.acc = acc
        self.vel += acc * DT
        self.pos = self.pos + self.vel * DT
        if not self.landed and not self.crashed and self.vel[2] <= 0 and self.pos[2] <= rest:
            gentle = -self.vel[2] <= 0.9 and np.linalg.norm(self.vel[:2]) <= 0.9
            on_ground = rest - REST_Z <= self.world.ground(*self.pos[:2]) + 1e-6
            self.pos[2] = rest
            if gentle and on_ground:
                self.landed, self.vel, self.acc, self.omega = True, np.zeros(3), np.zeros(3), np.zeros(3)
                self.quat = Rotation.from_euler('z', self.heading).as_quat()
                if self.mode == 'LAND':
                    self._say('landed')
                    self.disarm()
            else:
                self._crash('hard_landing' if on_ground else 'panel_collision')
        if not self.landed and not self.crashed:
            hit = self.world.collision(self.pos, self.radius, self.half_height)
            if hit:
                self._crash(hit)
        if self.landed:
            power = p.idle_w + p.payload_w
        else:
            speed = min(1.5, (np.linalg.norm(self.vel) / d.cruise_speed_mps) ** 2)
            power = p.hover_w * max(0.2, thrust / (m * GRAVITY)) ** 1.45 + (p.cruise_w - p.hover_w) * speed + p.payload_w
        self.battery_wh = max(0.0, self.battery_wh - power * DT / 3600.0)
        if self.battery_fraction < 0.25 and not self._low_battery and self._airborne_ready():
            self._low_battery = True
            self._say('low battery')
            self.rtl()
        self.t += DT

    def _crash(self, reason: str) -> None:
        self.crashed, self.vel, self.acc, self.omega = reason, np.zeros(3), np.zeros(3), np.zeros(3)
        self.armed, self.mode = False, 'IDLE'
        self._say(f'CRASH: {reason}')

    @property
    def rotor_speeds(self) -> np.ndarray:
        """rad/s, for joint states and the spinning propellers."""
        if not self.armed:
            return np.zeros(4)
        return np.full(4, 700.0 if self.landed else 1800.0)
