"""PhysX drive on the converted farm: ram tests, a filmed lane and the full patrol. Nothing is replayed.

The rover is the v8 contact model (31 kg body, four driven wheels) with its 0.65 m sensor mast made solid.
"""
from pathlib import Path
import sys, json, math, time, argparse, traceback, os
import numpy as np
p = argparse.ArgumentParser()
p.add_argument('root', type=Path); p.add_argument('--out', type=Path, required=True); p.add_argument('--speed', type=float, default=1.2)
p.add_argument('--patrol', type=float, default=1e9, help='metres of patrol to drive')
p.add_argument('--map',choices=('sand','agri','europe'),default='europe')
args = p.parse_args(); args.out.mkdir(parents=True)
from isaacsim import SimulationApp
app = SimulationApp(dict(headless=True, width=960, height=540, multi_gpu=False, renderer='RaytracedLighting', anti_aliasing=1))
import omni.usd, omni.replicator.core as rep, carb
from PIL import Image
from pxr import UsdGeom as U, UsdPhysics as P, UsdShade as S, Gf
from isaacsim.core.api import World
from isaacsim.core.prims import Articulation
from scipy.spatial.transform import Rotation
from maps.farm import Farm, OCC
dt = 1 / 100


def rover(st):
    root = U.Xform.Define(st, '/World/Rover'); P.ArticulationRootAPI.Apply(root.GetPrim())
    mat = S.Material.Define(st, '/World/Tyre'); a = P.MaterialAPI.Apply(mat.GetPrim())
    a.CreateStaticFrictionAttr(.8); a.CreateDynamicFrictionAttr(.7); a.CreateRestitutionAttr(0.)
    def solid(o, colour, mass=None):
        o.CreateDisplayColorAttr([colour]); P.CollisionAPI.Apply(o.GetPrim())
        if mass:
            P.RigidBodyAPI.Apply(o.GetPrim()); P.MassAPI.Apply(o.GetPrim()).CreateMassAttr(mass)
    body = U.Cube.Define(st, '/World/Rover/body'); body.CreateSizeAttr(1)
    body.AddTranslateOp().Set((0, 0, .24)); body.AddScaleOp().Set((.7, .55, .22)); solid(body, (.94, .33, .045), 31.)
    mast = U.Cube.Define(st, '/World/Rover/body/mast'); mast.CreateSizeAttr(1)
    mast.AddTranslateOp().Set((0, 0, .26 / .22)); mast.AddScaleOp().Set((.06 / .7, .06 / .55, .30 / .22)); solid(mast, (.1, .1, .11))
    for j, (x, y) in enumerate([(-.22, -.34), (-.22, .34), (.22, -.34), (.22, .34)]):
        w = U.Cylinder.Define(st, f'/World/Rover/wheel{j}'); w.CreateAxisAttr('Y'); w.CreateHeightAttr(.09); w.CreateRadiusAttr(.13)
        w.AddTranslateOp().Set((x, y, .13)); solid(w, (.04, .04, .04), 1.)
        S.MaterialBindingAPI.Apply(w.GetPrim()).Bind(mat, materialPurpose='physics')
        J = P.RevoluteJoint.Define(st, f'/World/Rover/axle{j}'); J.CreateAxisAttr('Y')
        J.CreateBody0Rel().SetTargets([body.GetPath()]); J.CreateBody1Rel().SetTargets([w.GetPath()])
        J.CreateLocalPos0Attr(Gf.Vec3f(x / .7, y / .55, -.5)); J.CreateLocalPos1Attr(Gf.Vec3f(0))
        d = P.DriveAPI.Apply(J.GetPrim(), 'angular'); d.CreateTypeAttr('force'); d.CreateStiffnessAttr(0); d.CreateDampingAttr(.5); d.CreateMaxForceAttr(15.)
    return body


def run():
    ctx = omni.usd.get_context(); assert ctx.open_stage(str(args.root.resolve()))
    for _ in range(12): app.update()
    st = ctx.get_stage(); st.SetEditTarget(st.GetSessionLayer())
    top = st.GetPrimAtPath('/World'); top.GetVariantSet('map').SetVariantSelection(args.map)
    for _ in range(12): app.update()
    root=top.GetCustomDataByKey('solarlab:sites')[args.map]
    if args.map=='europe':farm=Farm(root)
    else:
        from v88.site import Site
        farm=Site(root)
        farm.s=np.linspace(0,farm.length,201)
        farm.route=farm.start+farm.direction*farm.s[:,None]
        farm.yaw_at=np.full(201,farm.yaw)
    carb.settings.get_settings().set('/rtx/post/histogram/enabled', False)
    rover(st)
    world = World(stage_units_in_meters=1., physics_dt=dt, rendering_dt=.05)
    bot = world.scene.add(Articulation('/World/Rover', name='rover')); world.reset()
    side = np.array([1 if n[-1] in '02' else -1 for n in bot.dof_names])  # right wheels run faster in a left turn
    height = lambda x, y: float(farm.height(x, y))
    result = dict(speed_mps=args.speed, physics_dt=dt, start=time.time())

    def put(x, y, yaw):
        n = np.array(farm.normal(x, y), float).ravel(); n /= np.linalg.norm(n)
        left = np.cross(n, [math.cos(yaw), math.sin(yaw), 0]); left /= np.linalg.norm(left)
        q = Rotation.from_matrix(np.stack([np.cross(left, n), left, n], 1)).as_quat()
        c = np.array([x, y, height(x, y)]) + n * .27
        bot.set_world_poses(np.array([c]), np.array([[q[3], *q[:3]]])); bot.set_velocities(np.zeros((1, 6)))
        bot.set_joint_velocities(np.zeros((1, 4)))
        drive(0, 0)
        for _ in range(60): world.step(render=False)

    def drive(v, w):
        bot.set_joint_velocity_targets(((v + side * w * .34 * 1.6) / .13)[None].astype('f4'))  # 1.6: skid loss in turns

    def state():
        x, q = bot.get_world_poses(); x = x[0]; R = Rotation.from_quat(q[0][[1, 2, 3, 0]]).as_matrix()
        return x, math.atan2(R[1, 0], R[0, 0]), R[2, 2]

    # 1. Full speed straight at solid things for 10 s each.
    if args.map!='europe':
        fence=max((p for p in farm.catalogue if p['kind']=='fence'),key=lambda p:p['size'][0])
        f=np.array(fence['center'][:2]);a=math.radians(fence.get('yaw_deg',0))
        u=np.array([-math.sin(a),math.cos(a)])
        if u@(farm.start-f)<0:u=-u
        tests=[('fence',f+u*1.5,math.atan2(-u[1],-u[0]),-u,f)]
    else:
        T = farm.layout['tables']
        t = min(T, key=lambda t: np.hypot(t['center'][0] - 45, t['center'][1] - 30)); a = math.radians(t['yaw_deg'])
        e, u, c = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)]), np.array(t['center'])
        fence = [p for p in farm.layout['fixtures'] if p['kind'] == 'fence'][20]; f = np.array(fence['center'][:2])
        roof = farm.layout['report']['roofs_ignored']
        tests = [('panel row, from the low side', c - u * 3.2, a + math.pi / 2, u, c + u * t['size'][1] / 2),
                 ('panel row, from the high side', c + u * 3.2, a - math.pi / 2, -u, c - u * t['size'][1] / 2),
                 ('under a table, lengthways', c + e * (t['size'][0] / 2 + 2), a + math.pi, -e, c - e * t['size'][0] / 2),
                 ('fence', f + [-1.9, 0], 0., np.array([1., 0]), f + [.1, 0]),
                 ('cabin', np.array(roof[0]['center']) - [0, 4.], math.pi / 2, np.array([0, 1.]), np.array(roof[0]['center'])),
                 ('green container', np.array(roof[2]['center']) + [2.2, 5.], -math.pi / 2, np.array([0, -1.]), np.array(roof[2]['center']))]
    result['ram'] = []
    for name, start, yaw, along, limit in tests:
        put(*start, yaw); low = 9.
        for k in range(1000):
            drive(args.speed, 0); world.step(render=False)
            if k % 10 == 0:
                x, *_ = state(); low = min(low, x[2] - height(*x[:2]))
        x, _, up = state(); beyond = float((x[:2] - limit) @ along); moved = float(np.linalg.norm(x[:2] - start))
        result['ram'].append(dict(target=name, free_run_would_be_m=args.speed * 10, moved_m=round(moved, 2), stopped=moved < .9 * args.speed * 10,crossed=beyond > 0, short_of_far_side_m=round(-beyond, 2), lowest_body_height_m=round(low, 3)))
        print('RAM', json.dumps(result['ram'][-1]), flush=True)

    # 2. Follow the patrol, then film one lane.
    R, s = farm.route, farm.s
    ahead = .65
    def follow(d, v):
        x, yaw, up = state()
        k = np.searchsorted(s, [d - .5, d + 3.]); k = np.arange(k[0], max(k[1], k[0] + 1)).clip(0, len(s) - 1)
        d = max(d, float(s[k[np.argmin(np.hypot(*(R[k] - x[:2]).T))]]))
        goal = np.array([np.interp(d + ahead, s, R[:, j]) for j in (0, 1)])
        err = (math.atan2(*(goal - x[:2])[::-1]) - yaw + math.pi) % (2 * math.pi) - math.pi
        drive(v * max(0., math.cos(err)) ** 4, max(-2., min(2., 3.5 * err)))
        return d, x, up, float(np.hypot(*(np.array([np.interp(d, s, R[:, j]) for j in (0, 1)]) - x[:2])))

    put(*R[0], float(farm.yaw_at[0])); d = 0.; log = []; wall = time.time(); n = 0; last = (0, 0.)
    goal = min(args.patrol, farm.length - 1.)
    while d < goal:
        d, x, up, off = follow(d, args.speed); world.step(render=False); n += 1
        if n % 10 == 0:
            if args.map=='europe':
                i = np.floor((x[:2] - farm.lo) / OCC).astype(int)
                inside=bool(farm.free[i[1],i[0]])
            else:inside=off<.35
            log.append([n * dt, d, *x, x[2] - height(*x[:2]), up, off, inside])
        if n % 3000 == 0:
            if d - last[1] < 1.: print('STUCK', d, x, up, off, flush=True); break
            last = (n, d)
            if n % 30000 == 0 or n == 3000: print('PATROL', 'speed', round(float(np.linalg.norm(bot.get_linear_velocities()[0])), 2), 'off', round(off, 2), round(d), 'm', round(time.time() - wall), 's wall', flush=True)
            if Path('runs/usage-hold/PAUSED').exists(): break
    L = np.array(log, float); np.save(args.out / 'patrol.npy', L)
    result['patrol'] = dict(completed=bool(d >= goal), driven_m=round(d, 1), of_m=round(farm.length, 1), sim_s=round(n * dt), wall_s=round(time.time() - wall),
                            body_height_above_ground_m=[round(float(v), 3) for v in (L[:, 5].min(), L[:, 5].max())], min_upright=round(float(L[:, 6].min()), 3),
                            off_route_m=dict(p95=round(float(np.percentile(L[:, 7], 95)), 3), max=round(float(L[:, 7].max()), 3)), in_clear_lane=round(float(L[:, 8].mean()), 4))
    if args.map!='europe':
        result['map']=args.map
        (args.out/'result.json').write_text(json.dumps(result,indent=1))
        print('RESULT',json.dumps(result),flush=True)
        assert result['patrol']['completed'] and min(L[:,6])>.9 and L[:,7].max()<.35
        assert all(q['stopped'] and not q['crossed'] for q in result['ram'])
        return
    cam = U.Camera.Define(st, '/World/Film'); cam.CreateFocalLengthAttr(13.); cam.CreateHorizontalApertureAttr(20); cam.CreateVerticalApertureAttr(11.25)
    cam.CreateClippingRangeAttr((.05, 3000.)); op = cam.AddTransformOp()
    rp = rep.create.render_product('/World/Film', (1280, 720)); rgb = rep.AnnotatorRegistry.get_annotator('rgb'); rgb.attach(rp)
    (args.out / 'film').mkdir()
    heading = np.abs(np.sin(farm.yaw_at)); lane = next(i for i in range(800, len(s)) if (heading[i:i + 120] < .06).all() and abs(R[i, 0] - 40) < 12)
    d = float(s[lane]); put(*R[lane], float(farm.yaw_at[lane])); eye = None
    for k in range(300):
        for _ in range(5):
            d, x, up, off = follow(d, args.speed); world.step(render=False)
        yaw = state()[1]; fw = np.array([math.cos(yaw), math.sin(yaw), 0]); lf = np.array([-fw[1], fw[0], 0])
        want = x - fw * 2.8 + lf * .7 + [0, 0, 1.15]; eye = want if eye is None else eye + .12 * (want - eye)
        op.Set(Gf.Matrix4d().SetLookAt(Gf.Vec3d(*map(float, eye)), Gf.Vec3d(*map(float, x + fw * 2.5 + [0, 0, .1])), Gf.Vec3d(0, 0, 1)).GetInverse())
        for _ in range(16 if k == 0 else 1): world.render()
        img = rgb.get_data()[:, :, :3]
        Image.fromarray(img).save(args.out / 'film' / f'{k:04}.jpg', quality=92)
    print('FILM', k + 1, 'from', R[lane].round(1).tolist(), 'to', x.round(2).tolist(), flush=True)
    (args.out / 'result.json').write_text(json.dumps(result, indent=1)); print('RESULT', json.dumps(result), flush=True)


try:
    run()
except BaseException:
    traceback.print_exc(); sys.stderr.flush(); os._exit(1)
app.close()
