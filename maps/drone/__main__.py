"""Fly the drone without Isaac Sim, on the synthetic farm, in real time with a MAVLink link.

    python3 -m maps.drone                 # connect QGroundControl (UDP 14550) and fly
    python3 -m maps.drone --survey --fast # fly the built-in survey once and print the result
"""
from __future__ import annotations

import argparse
import json
import time

from maps.config_schema import load_config
from maps.drone.flight import DT, Drone
from maps.drone.world import from_farm
from maps.live_weather import SITES


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--config', default='configs/solarlab_drone.yaml')
    ap.add_argument('--mavlink', default=None, help="pymavlink URL (default udpout:127.0.0.1:14550), or 'off'")
    ap.add_argument('--survey', action='store_true', help='Arm and fly the survey mission')
    ap.add_argument('--fast', action='store_true', help='Do not pace to the wall clock; stop when the survey ends')
    ap.add_argument('--seed', type=int, default=100)
    args = ap.parse_args(argv)
    cfg = load_config(args.config)
    drone = Drone(cfg.robot, from_farm(args.seed), seed=args.seed)
    link = None
    if args.mavlink != 'off' and not args.fast:
        from maps.drone.mavlink import DEFAULT_URL, MavlinkBridge

        link = MavlinkBridge(drone, SITES[cfg.map_name]['lat'], SITES[cfg.map_name]['lon'], args.mavlink or DEFAULT_URL)
    if args.survey:
        drone.arm()
        drone.start_mission(drone.survey())
    start, ticks = time.monotonic(), 0
    try:
        while not (args.fast and (drone.crashed or not drone.armed or drone.t > 600)):
            drone.step()
            ticks += 1
            if link:
                link.update()
            else:
                drone.events.clear()
            if not args.fast:
                time.sleep(max(0.0, start + ticks * DT - time.monotonic()))
    except KeyboardInterrupt:
        pass
    print(json.dumps(dict(time_s=round(drone.t, 1), landed=drone.landed, crashed=drone.crashed,
                          waypoint=drone.mission_index + 1, waypoints=len(drone.mission),
                          battery_percent=round(100 * drone.battery_fraction))))
    return 1 if drone.crashed else 0


if __name__ == '__main__':
    raise SystemExit(main())
