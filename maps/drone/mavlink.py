"""MAVLink 2 endpoint for the simulated drone: telemetry out, commands and missions in.

This is SolarLab's own flight controller speaking MAVLink (like a generic autopilot), not PX4 or ArduPilot.
MAVLink has no authentication: keep the link on localhost unless the network is trusted.
"""
from __future__ import annotations

import math
import os

os.environ.setdefault('MAVLINK20', '1')
os.environ.setdefault('MAVLINK_DIALECT', 'common')
from pymavlink import mavutil  # noqa: E402
from pymavlink.dialects.v20 import common as mav  # noqa: E402

from maps.drone.flight import MODES  # noqa: E402

DEFAULT_URL = 'udpout:127.0.0.1:14550'  # where QGroundControl listens
M_PER_DEG = 111_320.0
PARAMS = {'MIS_TAKEOFF_ALT': 0.0, 'RTL_RETURN_ALT': 0.0}  # read-only; ground stations expect a parameter list


class MavlinkBridge:
    def __init__(self, drone, lat: float, lon: float, url: str = DEFAULT_URL, system_id: int = 1):
        self.drone, self.lat0, self.lon0 = drone, lat, lon
        self.link = mavutil.mavlink_connection(url, source_system=system_id, source_component=1, dialect='common')
        self.mav = self.link.mav
        self._due: dict = {}
        self._upload = None  # (count, items, sender)
        self._items: list = []  # raw MISSION_ITEM_INT, echoed back on download

    def close(self) -> None:
        self.link.close()

    # ---------- frames: the simulator is east-north-up, MAVLink is north-east-down ----------

    def _global(self, x: float, y: float):
        lat = self.lat0 + y / M_PER_DEG
        lon = self.lon0 + x / (M_PER_DEG * math.cos(math.radians(self.lat0)))
        return int(lat * 1e7), int(lon * 1e7)

    def _local(self, lat_e7: int, lon_e7: int):
        x = (lon_e7 * 1e-7 - self.lon0) * M_PER_DEG * math.cos(math.radians(self.lat0))
        return x, (lat_e7 * 1e-7 - self.lat0) * M_PER_DEG

    def _point(self, frame: int, x, y, z):
        """A commanded position as simulator (x, y, z above the pad), or None for an unsupported frame."""
        if frame in (mav.MAV_FRAME_GLOBAL_RELATIVE_ALT, mav.MAV_FRAME_GLOBAL_RELATIVE_ALT_INT):
            return (*self._local(x, y), float(z))
        if frame == mav.MAV_FRAME_LOCAL_NED:  # north, east, down from the pad
            return float(y) + self.drone.home[0], float(x) + self.drone.home[1], -float(z)
        return None

    # ---------- telemetry ----------

    def _every(self, key: str, period: float) -> bool:
        if self.drone.t + 1e-9 < self._due.get(key, 0.0):
            return False
        self._due[key] = self.drone.t + period
        return True

    def _telemetry(self) -> None:
        d, m = self.drone, self.mav
        ms = int(d.t * 1000)
        r = d.rotation
        roll, pitch = math.atan2(r[2, 1], r[2, 2]), -math.asin(max(-1.0, min(1.0, -r[2, 0])))  # FRD
        yaw = math.pi / 2 - d.heading
        yaw = math.atan2(math.sin(yaw), math.cos(yaw))
        north, east, down = d.pos[1] - d.home[1], d.pos[0] - d.home[0], -(d.pos[2] - d.home[2])
        vn, ve, vd = d.vel[1], d.vel[0], -d.vel[2]
        volts = 19.8 + 5.4 * d.battery_fraction  # 6S, 3.3 to 4.2 V per cell
        percent = int(100 * d.battery_fraction)
        hdg = int(math.degrees(yaw) % 360 * 100)
        if self._every('heartbeat', 1.0):
            base = mav.MAV_MODE_FLAG_CUSTOM_MODE_ENABLED | mav.MAV_MODE_FLAG_GUIDED_ENABLED
            base |= mav.MAV_MODE_FLAG_SAFETY_ARMED if d.armed else 0
            state = mav.MAV_STATE_CRITICAL if d.crashed else mav.MAV_STATE_ACTIVE if d.armed else mav.MAV_STATE_STANDBY
            m.heartbeat_send(mav.MAV_TYPE_QUADROTOR, mav.MAV_AUTOPILOT_GENERIC, base, MODES.index(d.mode), state)
        if self._every('status', 1.0):
            ok = (mav.MAV_SYS_STATUS_SENSOR_3D_GYRO | mav.MAV_SYS_STATUS_SENSOR_3D_ACCEL
                  | mav.MAV_SYS_STATUS_SENSOR_GPS | mav.MAV_SYS_STATUS_SENSOR_LASER_POSITION)
            m.sys_status_send(ok, ok, ok, 0, int(volts * 1000), -1, percent, 0, 0, 0, 0, 0, 0)
            m.battery_status_send(0, mav.MAV_BATTERY_FUNCTION_ALL, mav.MAV_BATTERY_TYPE_LIPO, 32767,
                                  [int(volts * 1000)] + [65535] * 9, -1, -1, -1, percent)
            m.home_position_send(*self._global(*d.home[:2]), 0, 0, 0, 0, [1, 0, 0, 0], 0, 0, 0)
            m.extended_sys_state_send(0, mav.MAV_LANDED_STATE_ON_GROUND if d.landed else mav.MAV_LANDED_STATE_IN_AIR)
            if self._items:
                m.mission_current_send(d.mission_index)
        if self._every('fast', 0.05):
            m.attitude_send(ms, roll, pitch, yaw, d.omega[0], -d.omega[1], -d.omega[2])
            m.local_position_ned_send(ms, north, east, down, vn, ve, vd)
        if self._every('gps', 0.2):
            lat, lon = self._global(*d.pos[:2])
            alt = int(-down * 1000)
            m.global_position_int_send(ms, lat, lon, alt, alt, int(vn * 100), int(ve * 100), int(vd * 100), hdg)
            m.gps_raw_int_send(int(d.t * 1e6), mav.GPS_FIX_TYPE_3D_FIX, lat, lon, alt, 80, 120,
                               int(math.hypot(vn, ve) * 100), 65535, 14)
            m.vfr_hud_send(math.hypot(vn, ve), math.hypot(vn, ve), hdg // 100,
                           int(50 if d.armed and not d.landed else 0), -down, -vd)
        while d.events:
            text = d.events.pop(0)
            severity = mav.MAV_SEVERITY_CRITICAL if 'CRASH' in text else mav.MAV_SEVERITY_INFO
            m.statustext_send(severity, text.encode()[:50])
            print(f'DRONE t={d.t:.2f}s {text}', flush=True)

    # ---------- commands ----------

    def _command(self, msg, frame=None) -> int:
        d, c = self.drone, msg.command
        ok = None
        if c == mav.MAV_CMD_COMPONENT_ARM_DISARM:
            ok = d.arm() if msg.param1 == 1 else d.disarm(force=msg.param2 == 21196)
        elif c == mav.MAV_CMD_NAV_TAKEOFF:
            z = msg.z if frame is not None else msg.param7
            ok = d.takeoff(z)
        elif c == mav.MAV_CMD_NAV_LAND:
            ok = d.land()
        elif c == mav.MAV_CMD_NAV_RETURN_TO_LAUNCH:
            ok = d.rtl()
        elif c == mav.MAV_CMD_MISSION_START:
            ok = d.start_mission()
        elif c == mav.MAV_CMD_DO_PAUSE_CONTINUE:
            ok = d.hold() if msg.param1 == 0 else d.start_mission()
        elif c == mav.MAV_CMD_DO_REPOSITION and frame is not None:
            point = self._point(frame, msg.x, msg.y, msg.z)
            ok = point is not None and d.goto(*point, yaw=math.pi / 2 - msg.param4 if math.isfinite(msg.param4) else None)
        elif c in (mav.MAV_CMD_REQUEST_MESSAGE, mav.MAV_CMD_REQUEST_AUTOPILOT_CAPABILITIES):
            wanted = msg.param1 if c == mav.MAV_CMD_REQUEST_MESSAGE else mav.MAVLINK_MSG_ID_AUTOPILOT_VERSION
            ok = wanted == mav.MAVLINK_MSG_ID_AUTOPILOT_VERSION
            if ok:
                caps = (mav.MAV_PROTOCOL_CAPABILITY_MAVLINK2 | mav.MAV_PROTOCOL_CAPABILITY_MISSION_INT
                        | mav.MAV_PROTOCOL_CAPABILITY_COMMAND_INT | mav.MAV_PROTOCOL_CAPABILITY_SET_POSITION_TARGET_LOCAL_NED)
                self.mav.autopilot_version_send(caps, 1, 0, 0, 0, [0] * 8, [0] * 8, [0] * 8, 0, 0, 0)
        else:
            return mav.MAV_RESULT_UNSUPPORTED
        return mav.MAV_RESULT_ACCEPTED if ok else mav.MAV_RESULT_DENIED

    def _setpoint(self, msg) -> None:
        """SET_POSITION_TARGET_LOCAL_NED: a position, or a velocity when the position bits are ignored."""
        yaw = None if msg.type_mask & 1024 else math.pi / 2 - msg.yaw
        if msg.type_mask & 7 == 0:
            point = self._point(mav.MAV_FRAME_LOCAL_NED, msg.x, msg.y, msg.z)
            if msg.coordinate_frame == mav.MAV_FRAME_LOCAL_NED:
                self.drone.goto(*point, yaw=yaw)
        elif msg.type_mask & 56 == 0:
            yaw_rate = 0.0 if msg.type_mask & 2048 else -msg.yaw_rate
            if msg.coordinate_frame == mav.MAV_FRAME_BODY_NED:  # forward, right, down
                self.drone.set_velocity(msg.vx, -msg.vy, -msg.vz, yaw_rate)
            elif msg.coordinate_frame == mav.MAV_FRAME_LOCAL_NED:
                self.drone.set_velocity(msg.vy, msg.vx, -msg.vz, yaw_rate, body=False)

    # ---------- missions ----------

    def _mission_entry(self, item):
        if item.command == mav.MAV_CMD_NAV_RETURN_TO_LAUNCH:
            return 'rtl'
        if item.command == mav.MAV_CMD_NAV_LAND:
            return 'land'
        if item.command in (mav.MAV_CMD_NAV_WAYPOINT, mav.MAV_CMD_NAV_TAKEOFF):
            x, y = item.x, item.y
            if item.frame == mav.MAV_FRAME_LOCAL_NED:
                x, y = item.x * 1e-4, item.y * 1e-4  # MISSION_ITEM_INT carries local metres * 1e4
            if item.command == mav.MAV_CMD_NAV_TAKEOFF and x == 0 and y == 0:
                return (float(self.drone.home[0]), float(self.drone.home[1]), float(item.z))
            return self._point(item.frame, x, y, item.z)
        return None

    def _mission(self, msg, kind: str) -> None:
        to = (msg.get_srcSystem(), msg.get_srcComponent())
        if getattr(msg, 'mission_type', 0) != 0:
            if kind == 'MISSION_REQUEST_LIST':
                self.mav.mission_count_send(*to, 0, mission_type=msg.mission_type)
            else:
                self.mav.mission_ack_send(*to, mav.MAV_MISSION_UNSUPPORTED, mission_type=msg.mission_type)
            return
        if kind == 'MISSION_COUNT':
            if not 0 < msg.count <= 500:
                self.mav.mission_ack_send(*to, mav.MAV_MISSION_NO_SPACE)
                return
            self._upload = (msg.count, [], to)
            self.mav.mission_request_int_send(*to, 0)
        elif kind == 'MISSION_ITEM_INT' and self._upload:
            count, items, _ = self._upload
            if msg.seq == len(items):
                items.append(msg)
            if len(items) < count:
                self.mav.mission_request_int_send(*to, len(items))
                return
            self._upload = None
            entries = [self._mission_entry(i) for i in items]
            if any(e is None for e in entries):
                self.mav.mission_ack_send(*to, mav.MAV_MISSION_UNSUPPORTED)
                return
            self._items, self.drone.mission, self.drone.mission_index = items, entries, 0
            self.mav.mission_ack_send(*to, mav.MAV_MISSION_ACCEPTED)
        elif kind == 'MISSION_REQUEST_LIST':
            self.mav.mission_count_send(*to, len(self._items))
        elif kind in ('MISSION_REQUEST_INT', 'MISSION_REQUEST') and msg.seq < len(self._items):
            i = self._items[msg.seq]
            self.mav.mission_item_int_send(*to, msg.seq, i.frame, i.command, int(msg.seq == self.drone.mission_index), 1,
                                           i.param1, i.param2, i.param3, i.param4, i.x, i.y, i.z)
        elif kind == 'MISSION_CLEAR_ALL':
            self._items, self.drone.mission = [], []
            self.mav.mission_ack_send(*to, mav.MAV_MISSION_ACCEPTED)

    def _param(self, name: str) -> None:
        names = list(PARAMS)
        self.mav.param_value_send(name.encode(), PARAMS[name], mav.MAV_PARAM_TYPE_REAL32, len(names), names.index(name))

    def update(self) -> None:
        """Call once per physics step: answer what arrived, send what is due."""
        for _ in range(50):
            try:
                msg = self.link.recv_match(blocking=False)
            except OSError:
                break  # nobody listening yet
            if msg is None:
                break
            kind = msg.get_type()
            if getattr(msg, 'target_system', self.mav.srcSystem) not in (0, self.mav.srcSystem):
                continue
            if kind in ('COMMAND_LONG', 'COMMAND_INT'):
                result = self._command(msg, msg.frame if kind == 'COMMAND_INT' else None)
                self.mav.command_ack_send(msg.command, result, 0, 0, msg.get_srcSystem(), msg.get_srcComponent())
            elif kind == 'SET_POSITION_TARGET_LOCAL_NED':
                self._setpoint(msg)
            elif kind.startswith('MISSION_'):
                self._mission(msg, kind)
            elif kind == 'PARAM_REQUEST_LIST':
                for name in PARAMS:
                    self._param(name)
            elif kind == 'PARAM_REQUEST_READ':
                name = msg.param_id if msg.param_index < 0 else (list(PARAMS) + [''] * 500)[msg.param_index]
                if name in PARAMS:
                    self._param(name)
        self._telemetry()
