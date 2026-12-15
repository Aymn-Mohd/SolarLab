"""PhysX obstacle-stop and full 4-corridor serpentine patrol verification on the rebuilt Al Maktoum Desert v2 map."""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
import traceback
from pathlib import Path

import numpy as np
from isaacsim import SimulationApp

p = argparse.ArgumentParser()
p.add_argument('stage', type=Path)
p.add_argument('--out', type=Path, required=True)
p.add_argument('--speed', type=float, default=1.2)
args = p.parse_args()
args.out.mkdir(parents=True, exist_ok=True)

app = SimulationApp(dict(headless=True, width=640, height=360, multi_gpu=False, renderer='RaytracedLighting', anti_aliasing=1))

import omni.usd
from isaacsim.core.api import World
from isaacsim.core.prims import Articulation
from pxr import Gf, UsdGeom as U, UsdPhysics as P, UsdShade as S
from scipy.spatial.transform import Rotation

from maps.routes import Route

DT = 1.0 / 100.0


def build_physx_rover(st):
    root = U.Xform.Define(st, '/World/Rover')
    P.ArticulationRootAPI.Apply(root.GetPrim())
    mat = S.Material.Define(st, '/World/Tyre')
    a = P.MaterialAPI.Apply(mat.GetPrim())
    a.CreateStaticFrictionAttr(0.8); a.CreateDynamicFrictionAttr(0.7); a.CreateRestitutionAttr(0.0)

    def solid(o, colour, mass=None):
        o.CreateDisplayColorAttr([colour])
        P.CollisionAPI.Apply(o.GetPrim())
        if mass:
            P.RigidBodyAPI.Apply(o.GetPrim())
            P.MassAPI.Apply(o.GetPrim()).CreateMassAttr(mass)

    body = U.Cube.Define(st, '/World/Rover/body')
    body.CreateSizeAttr(1.0)
    body.AddTranslateOp().Set((0, 0, 0.24))
    body.AddScaleOp().Set((0.7, 0.55, 0.22))
    solid(body, (0.94, 0.33, 0.045), 31.0)
    mast = U.Cube.Define(st, '/World/Rover/body/mast')
    mast.CreateSizeAttr(1.0)
    mast.AddTranslateOp().Set((0, 0, 0.26 / 0.22))
    mast.AddScaleOp().Set((0.06 / 0.7, 0.06 / 0.55, 0.30 / 0.22))
    solid(mast, (0.1, 0.1, 0.11))
    for j, (x, y) in enumerate([(-0.22, -0.34), (-0.22, 0.34), (0.22, -0.34), (0.22, 0.34)]):
        w = U.Cylinder.Define(st, f'/World/Rover/wheel{j}')
        w.CreateAxisAttr('Y'); w.CreateHeightAttr(0.09); w.CreateRadiusAttr(0.13)
        w.AddTranslateOp().Set((x, y, 0.13))
        solid(w, (0.04, 0.04, 0.04), 1.0)
        S.MaterialBindingAPI.Apply(w.GetPrim()).Bind(mat, materialPurpose='physics')
        J = P.RevoluteJoint.Define(st, f'/World/Rover/axle{j}')
        J.CreateAxisAttr('Y')
        J.CreateBody0Rel().SetTargets([body.GetPath()])
        J.CreateBody1Rel().SetTargets([w.GetPath()])
        J.CreateLocalPos0Attr(Gf.Vec3f(x / 0.7, y / 0.55, -0.5))
        J.CreateLocalPos1Attr(Gf.Vec3f(0))
        d = P.DriveAPI.Apply(J.GetPrim(), 'angular')
        d.CreateTypeAttr('force'); d.CreateStiffnessAttr(0.0); d.CreateDampingAttr(0.5); d.CreateMaxForceAttr(15.0)
    return body


def run():
    ctx = omni.usd.get_context()
    assert ctx.open_stage(str(args.stage.resolve()))
    st = ctx.get_stage()
    st.SetEditTarget(st.GetSessionLayer())
    st.GetPrimAtPath('/World').GetVariantSet('map').SetVariantSelection('sand')
    for _ in range(10):
        app.update()

    route = Route('sand')
    build_physx_rover(st)
    world = World(stage_units_in_meters=1.0, physics_dt=DT, rendering_dt=0.05)
    bot = world.scene.add(Articulation('/World/Rover', name='rover'))
    world.reset()
    side = np.array([1 if n[-1] in '02' else -1 for n in bot.dof_names])

    def drive(v, w):
        bot.set_joint_velocity_targets(((v + side * w * 0.34 * 1.6) / 0.13)[None].astype('f4'))

    def state():
        x, q = bot.get_world_poses()
        x = x[0]
        R = Rotation.from_quat(q[0][[1, 2, 3, 0]]).as_matrix()
        return x, math.atan2(R[1, 0], R[0, 0]), float(R[2, 2])

    def put(x, y, yaw):
        gz = float(route.site.height(x, y))
        q = Rotation.from_euler('z', yaw).as_quat()
        bot.set_world_poses(np.array([[x, y, gz + 0.28]]), np.array([[q[3], q[0], q[1], q[2]]]))
        bot.set_velocities(np.zeros((1, 6)))
        bot.set_joint_velocities(np.zeros((1, 4)))
        drive(0, 0)
        for _ in range(50):
            world.step(render=False)

    # 1. Obstacle-stop ram tests (drive straight at full speed for 6 s -> free run would be 7.2 m)
    ram_tests = [
        ('perimeter_fence_east',  (73.0, 24.6),   0.0,         np.array([1.0, 0.0]),  np.array([75.5, 24.6])),
        ('pv_row0_from_south',    (6.38, 3.0),    math.pi/2,   np.array([0.0, 1.0]),  np.array([6.38, 6.0])),
        ('pv_row0_steel_post',    (6.38, 8.8),    -math.pi/2,  np.array([0.0, -1.0]), np.array([6.38, 6.0])),
        ('inverter_skid_south_b0',(16.23, 24.2),  -math.pi/2,  np.array([0.0, -1.0]), np.array([16.23, 21.0])),
        ('dewa_nas_battery_1',    (-9.5, 48.0),   math.pi,     np.array([-1.0, 0.0]), np.array([-16.0, 48.0])),
    ]
    ram_out = []
    for name, start, yaw, along, target in ram_tests:
        put(start[0], start[1], yaw)
        low_clr = 9.0
        for k in range(600):
            drive(args.speed, 0.0)
            world.step(render=False)
            if k % 10 == 0:
                x, _, _ = state()
                low_clr = min(low_clr, float(x[2] - route.site.height(float(x[0]), float(x[1]))))
        x, _, up = state()
        moved = float(np.linalg.norm(x[:2] - np.array(start)))
        crossed = float((x[:2] - target) @ along) > 0.25
        stopped = moved < 0.75 * (args.speed * 6.0) and not crossed
        row = dict(target=name, moved_m=round(moved, 2), stopped=bool(stopped), crossed=bool(crossed),
                   lowest_z_clr_m=round(low_clr, 3), upright=round(up, 3))
        ram_out.append(row)
        print('RAM', json.dumps(row), flush=True)
        assert stopped, f'Ram test failed: {row}'

    # 2. Full 231.2 m 4-corridor serpentine PhysX patrol across South & Central Al Maktoum blocks
    t0 = time.monotonic()
    A0 = route.pose(0.0)
    put(float(A0[0, 3]), float(A0[1, 3]), float(route.yaw[0]))
    prog = 0.0
    max_off = 0.0
    min_up = 1.0
    min_clr = 9.0
    traj = []
    max_steps = int(route.length / max(0.3, args.speed) * 2.5 / DT)
    for k in range(max_steps):
        x, yaw, up = state()
        clr = float(x[2] - route.site.height(float(x[0]), float(x[1])))
        min_up = min(min_up, up)
        min_clr = min(min_clr, clr)
        lo_i = max(0, int(prog / 0.10) - 20)
        hi_i = min(len(route.xy), lo_i + 150)
        d2 = np.linalg.norm(route.xy[lo_i:hi_i] - x[:2], axis=1)
        j = lo_i + int(np.argmin(d2))
        prog = max(prog, float(route.s[j]))
        max_off = max(max_off, float(d2.min()))
        if prog >= route.length - 0.6:
            break
        la_d = min(route.length, prog + 1.2)
        tx = float(np.interp(la_d, route.s, route.xy[:, 0]))
        ty = float(np.interp(la_d, route.s, route.xy[:, 1]))
        ang_err = math.atan2(ty - x[1], tx - x[0]) - yaw
        ang_err = (ang_err + math.pi) % (2.0 * math.pi) - math.pi
        v_cmd = args.speed * max(0.35, math.cos(ang_err))
        w_cmd = np.clip(2.2 * ang_err, -1.8, 1.8)
        drive(v_cmd, w_cmd)
        world.step(render=False)
        if k % 10 == 0:
            traj.append([round(k * DT, 2), round(float(x[0]), 3), round(float(x[1]), 3), round(float(x[2]), 3), round(prog, 2)])

    patrol_res = dict(
        map='desert_v2',
        route_length_m=round(route.length, 2),
        completed_m=round(prog, 2),
        finished=bool(prog >= route.length - 0.6),
        sim_s=round(k * DT, 1),
        wall_s=round(time.monotonic() - t0, 1),
        max_off_route_m=round(max_off, 3),
        min_upright_cos=round(min_up, 4),
        min_body_clr_m=round(min_clr, 3),
        rollover=bool(min_up < 0.7),
        fell_through_ground=bool(min_clr < 0.12),
        ram=ram_out,
    )
    (args.out / 'result.json').write_text(json.dumps(patrol_res, indent=2))
    np.save(args.out / 'patrol.npy', np.asarray(traj, dtype=np.float32))
    print('PHYSX_PATROL_OK', json.dumps(patrol_res), flush=True)
    assert patrol_res['finished'] and not patrol_res['rollover'] and not patrol_res['fell_through_ground']


try:
    run()
except BaseException:
    traceback.print_exc()
    sys.stderr.flush()
    os._exit(1)
app.close()
