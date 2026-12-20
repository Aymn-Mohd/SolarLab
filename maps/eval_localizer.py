"""Offline benchmark & replay evaluator for maps/localizer.py (SolarParkLocalizer).

Two modes:
  --synthetic           Self-contained multi-corridor park (sand-like: 6 rows, 2 blocks, skids, buildings,
                        fence with gate), sphere-traced 2D LiDAR with noise/ground/clutter/dynamic obstacles,
                        noisy wheel+gyro odometry and a simulated aliasing VPR descriptor field. Runs on a Mac.
  RUN_DIR [...]         Captured SolarLab run(s) from maps/live_slam.py: reference.tum, odom.tum, optional
                        fastlio.tum, clouds.bin (uint32 count + 24-byte VELO_DTYPE points), frames.json.
                        Needs the site (data/maps/...) for the prior map and the start pose (or --init).

Reports ATE RMSE, RPE (10-step displacement RMSE, as paper_eval_slam), corridor accuracy, wrong-row rate,
target-row arrival error and runtime per frame, to a JSON file and a console table.

  PYTHONPATH=. python3 maps/eval_localizer.py --synthetic --out runs/localizer/synthetic.json
  PYTHONPATH=. python3 maps/eval_localizer.py runs/paper/slam/sand_clean --map sand --out runs/localizer/sand.json
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

import numpy as np
from scipy import ndimage as nd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from maps.localizer import (LIDAR_Z, VELO_DTYPE, OdomDelta, ParkStructureMap, RowGuardV2,  # noqa: E402
                            SolarParkLocalizer, wrap)
from maps.physx_rover import simulate_odometry  # noqa: E402

DRIFT_AT_M = (25, 50, 100, 150, 200)


def drift_growth(gt_xy, est_xy):
    """Unaligned position error of a dead-reckoned trajectory at travelled-distance checkpoints."""
    gt_xy, est_xy = np.asarray(gt_xy, float), np.asarray(est_xy, float)
    s = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(gt_xy, axis=0), axis=1))])
    err = np.linalg.norm(est_xy - gt_xy, axis=1)
    out = {f'{d}m': round(float(err[np.searchsorted(s, d)]), 3) for d in DRIFT_AT_M if s[-1] >= d}
    out.update(end_m=round(float(err[-1]), 3), path_m=round(float(s[-1]), 1),
               end_pct=round(float(100 * err[-1] / max(s[-1], 1e-6)), 3))
    return out


def profile_params(name):
    """RoverDynamicsParams for an odometry profile of the default robot config (configs/robots/*.yaml)."""
    from maps.config_schema import load_config
    from maps.physx_rover import odometry_params
    r = load_config().robot
    # same geometry live_slam.py uses, so simulated wheel rates match the live rover's
    return odometry_params(r, name, wheel_radius_m=r.dimensions.wheel_radius_m, track_width_m=r.dimensions.track_width_m)


def increments(dr):
    """(ds, dyaw) body-frame increments of a planar trajectory."""
    d = np.diff(dr[:, :2], axis=0)
    c, s = np.cos(dr[:-1, 2]), np.sin(dr[:-1, 2])
    return np.column_stack([c * d[:, 0] + s * d[:, 1], wrap(np.diff(dr[:, 2]))])

# ------------------------------------------------------------------------------- synthetic world
ROW_YS = [0.0, 6.2, 12.4, 18.6, 24.8, 31.0]
BLOCK_X0 = [0.0, 23.5]
MOD_PITCH, MODS = 1.16, 16


def synthetic_catalogue():
    """Sand-like layout.json catalogue: 6 rows x 2 blocks x 16 modules + asymmetric fixtures."""
    cat = []
    for r, ry in enumerate(ROW_YS):
        for b, bx in enumerate(BLOCK_X0):
            for c in range(MODS):
                mx = bx + (c + 0.5) * MOD_PITCH
                sup = [dict(xy=[mx, ry], section_m=0.12)] if c in (0, 5, 10, MODS - 1) else []
                cat.append(dict(id=f'r{r:03d}_p{b * MODS + c:03d}', kind='panel', row=r, center=[mx, ry, 1.13],
                                size=[1.134, 2.278, 0.04], yaw_deg=0.0, tilt_deg=25.0, supports=sup))
    fx = [('skid_a', 'inverter', 21.0, 6.2, [2.4, 1.6, 1.9]), ('skid_b', 'inverter', 21.0, 24.8, [2.4, 1.6, 1.9]),
          ('combiner_e', 'combiner', 47.5, 12.4, [0.6, 0.5, 1.2]),
          ('control_house', 'building', -14.0, 22.0, [8.0, 6.0, 3.8]),
          ('substation', 'inverter', -13.0, 3.0, [5.0, 3.6, 2.8]),
          ('fence_s', 'fence', 15.0, -7.0, [70.0, 0.22, 2.4]), ('fence_n', 'fence', 15.0, 38.0, [70.0, 0.22, 2.4]),
          ('fence_e', 'fence', 50.0, 15.5, [0.22, 45.0, 2.4]),
          ('fence_w_s', 'fence', -20.0, 0.5, [0.22, 15.0, 2.4]), ('fence_w_n', 'fence', -20.0, 25.0, [0.22, 26.0, 2.4]),
          ('road', 'road', 15.0, -4.0, [60.0, 4.0, 0.04])]
    for i, k, x, y, s in fx:
        cat.append(dict(id=i, kind=k, center=[x, y, s[2] / 2], size=s, yaw_deg=0.0))
    return cat


class World:
    """Ground-truth world: fine truth grid for the LiDAR simulator, coarse prior map for the localizer."""

    def __init__(self, catalogue=None, res_truth=0.05):
        cat = catalogue or synthetic_catalogue()
        self.catalogue = cat
        self.smap = ParkStructureMap.from_catalogue(cat, res=0.1)
        self.truth = ParkStructureMap.from_catalogue(cat, res=res_truth)

    def scan(self, pose, rng, n_beams=360, max_range=45.0, noise=0.02, ground=True, clutter=0, dynamic=None,
             dropout=0.05):
        """Sphere-traced 2D LiDAR from base pose (x, y, yaw); returns (N,3) points in the LiDAR frame."""
        t = self.truth
        a = np.linspace(-np.pi, np.pi, n_beams, endpoint=False) + rng.uniform(0, 2 * np.pi / n_beams)
        wa = a + pose[2]
        dx, dy = np.cos(wa), np.sin(wa)
        r = np.full(n_beams, 0.5)
        alive = np.ones(n_beams, bool)
        for _ in range(70):
            d = t.lookup(t.dist, pose[0] + r * dx, pose[1] + r * dy)
            alive &= (d > 0.03) & (r < max_range)
            if not alive.any():
                break
            r = np.where(alive, r + np.maximum(d, 0.04), r)
        hit = (~alive) & (r < max_range)
        hit &= rng.random(n_beams) > dropout
        rr = r[hit] + rng.normal(0, noise, hit.sum())
        pts = [np.column_stack([rr * np.cos(a[hit]), rr * np.sin(a[hit]), rng.uniform(0.35, 2.2, hit.sum()) - LIDAR_Z])]
        if ground:  # ground returns: must be removed by the localizer
            g = rng.uniform(1.0, 15.0, 120)
            ga = rng.uniform(-np.pi, np.pi, 120)
            pts.append(np.column_stack([g * np.cos(ga), g * np.sin(ga), rng.normal(-LIDAR_Z, 0.03, 120)]))
        if clutter:  # unmapped crops / grass tufts near the rover
            cr = rng.uniform(1.5, 6.0, clutter)
            ca = rng.uniform(-np.pi, np.pi, clutter)
            pts.append(np.column_stack([cr * np.cos(ca), cr * np.sin(ca), rng.uniform(0.4, 0.9, clutter) - LIDAR_Z]))
        if dynamic is not None:  # a person / vehicle given in world coords (not in the prior map)
            c, s = math.cos(pose[2]), math.sin(pose[2])
            wx, wy = dynamic[0] - pose[0], dynamic[1] - pose[1]
            bx, by = c * wx + s * wy, -s * wx + c * wy
            n = 40
            pts.append(np.column_stack([bx + rng.normal(0, 0.2, n), by + rng.normal(0, 0.2, n),
                                        rng.uniform(0.3, 1.7, n) - LIDAR_Z]))
        return np.concatenate(pts)


def serpentine(n_corr=3, x_w=-3.0, x_e=45.0, start_x=-6.0):
    ys = [(ROW_YS[i] + ROW_YS[i + 1]) / 2 for i in range(len(ROW_YS) - 1)][:n_corr]
    wp = [(start_x, ys[0])]
    for i, y in enumerate(ys):
        a, b = (x_w, x_e) if i % 2 == 0 else (x_e, x_w)
        if i:
            wp.append((a, y))
        wp.append((b, y))
    return np.array(wp, float)


def densify(wp, step=0.05, smooth_m=0.8):
    seg = np.linalg.norm(np.diff(wp, axis=0), axis=1)
    s0 = np.r_[0, np.cumsum(seg)]
    s = np.arange(0, s0[-1], step)
    xy = np.column_stack([np.interp(s, s0, wp[:, 0]), np.interp(s, s0, wp[:, 1])])
    sig = smooth_m / step
    sm = np.column_stack([nd.gaussian_filter1d(xy[:, 0], sig, mode='nearest'),
                          nd.gaussian_filter1d(xy[:, 1], sig, mode='nearest')])
    st = np.r_[0, np.cumsum(np.linalg.norm(np.diff(sm, axis=0), axis=1))]
    g = np.gradient(sm, axis=0)
    return st, sm, np.unwrap(np.arctan2(g[:, 1], g[:, 0]))


def speed_profile(kind, rng, n_max=100000, dt=0.1, v=0.5):
    """Arc-length increments per step for a speed profile (m)."""
    if kind == 'const':
        return np.full(n_max, v * dt)
    out, t = [], 0.0
    while len(out) < n_max:  # 'variable': random 0.2-0.9 m/s plateaus with ramps and 2 s stops
        tgt = rng.uniform(0.2, 0.9) if rng.random() > 0.15 else 0.0
        dur = rng.uniform(3, 8) if tgt else 2.0
        cur = out[-1] / dt if out else 0.0
        for k in range(int(dur / dt)):
            cur += np.clip(tgt - cur, -0.5 * dt, 0.5 * dt)  # 0.5 m/s^2 ramps
            out.append(max(cur, 0.0) * dt)
        t += dur
    return np.array(out[:n_max])


def drive(route, ds_steps, reverse_gear_at=None):
    """GT poses (N,3) following the route by arc-length increments; optional back-up manoeuvre."""
    st, xy, yaw = route
    s, out = 0.0, []
    for i, d in enumerate(ds_steps):
        out.append((np.interp(s, st, xy[:, 0]), np.interp(s, st, xy[:, 1]), np.interp(s, st, yaw)))
        if s >= st[-1]:
            break
        if reverse_gear_at is not None and reverse_gear_at[0] <= i < reverse_gear_at[1]:
            s = max(0.0, s - max(d, 0.03))  # back up along the path, still facing forward
        else:
            s = min(st[-1], s + d)
    g = np.array(out)
    g[:, 2] = wrap(g[:, 2])
    return g


def odometry(gt, rng, scale_bias=0.0, yaw_bias_per_m=0.0, sig_ds=0.01, sig_yaw=0.002):
    """Noisy wheel+gyro increments (ds, dyaw) and the dead-reckoned trajectory from gt[0]."""
    d = np.diff(gt[:, :2], axis=0)
    c, s = np.cos(gt[:-1, 2]), np.sin(gt[:-1, 2])
    ds = c * d[:, 0] + s * d[:, 1]
    dyaw = wrap(np.diff(gt[:, 2]))
    ds_m = ds * (1 + scale_bias) + rng.normal(0, 1, len(ds)) * sig_ds * np.abs(ds)
    dyaw_m = dyaw + yaw_bias_per_m * np.abs(ds) + rng.normal(0, sig_yaw, len(ds))
    dr = [gt[0].copy()]
    for a, b in zip(ds_m, dyaw_m):
        p = dr[-1]
        th = p[2] + b / 2
        dr.append(np.array([p[0] + a * math.cos(th), p[1] + a * math.sin(th), wrap(p[2] + b)]))
    return np.column_stack([ds_m, dyaw_m]), np.array(dr)


class VPRField:
    """Aliasing appearance field: rows look alike (shared x-pattern) plus a weaker row-unique pattern."""

    def __init__(self, seed=7, dim=64, beta=0.6, n_feat=24):
        r = np.random.default_rng(seed)
        self.dim, self.beta = dim, beta
        self.fA = {k: (r.normal(0, 0.35, n_feat), r.uniform(0, 2 * np.pi, n_feat), r.normal(0, 1, (n_feat, dim)))
                   for k in range(4)}
        self.fU = {k: (r.normal(0, 0.35, (n_feat, 2)), r.uniform(0, 2 * np.pi, n_feat), r.normal(0, 1, (n_feat, dim)))
                   for k in range(4)}
        self.haze_dir = r.normal(0, 1, dim)

    def __call__(self, pose, rng, noise=0.15, haze=0.0):
        x, y, yaw = pose
        k = int(np.round(wrap(yaw) / (np.pi / 2))) % 4  # view direction E/N/W/S
        w, ph, M = self.fA[k]
        along = x if k % 2 == 0 else y
        a = np.cos(w * along + ph) @ M
        w2, ph2, M2 = self.fU[k]
        u = np.cos(w2 @ np.array([x, y]) + ph2) @ M2
        d = a / np.linalg.norm(a) + self.beta * u / np.linalg.norm(u) + rng.normal(0, noise, self.dim)
        d /= np.linalg.norm(d)
        if haze > 0:  # veiling: common airlight component + sensor noise compress & shift cosine scores
            hz = self.haze_dir / np.linalg.norm(self.haze_dir)
            d = (1 - haze) * d + haze * 1.2 * hz + rng.normal(0, 0.12 * haze, self.dim)
            d /= np.linalg.norm(d)
        return d


def vpr_database(field_, gt, rng, spacing=0.5):
    keep = [0]
    for i in range(1, len(gt)):
        if np.hypot(*(gt[i, :2] - gt[keep[-1], :2])) >= spacing:
            keep.append(i)
    g = gt[keep]
    return np.array([field_(p, rng, noise=0.05) for p in g]), g


def raw_vpr(db_desc, q):
    return int(np.argmax(db_desc @ q))


# ------------------------------------------------------------------------------------- metrics
def metrics(gt_xy, est_xy, smap, runtimes=None, rpe_stride=10):
    gt_xy, est_xy = np.asarray(gt_xy, float), np.asarray(est_xy, float)
    err = np.linalg.norm(est_xy - gt_xy, axis=1)
    out = dict(n=int(len(err)), ate_rmse_m=float(np.sqrt(np.mean(err ** 2))), ate_max_m=float(err.max()))
    if len(err) > rpe_stride:
        de = (est_xy[rpe_stride:] - est_xy[:-rpe_stride]) - (gt_xy[rpe_stride:] - gt_xy[:-rpe_stride])
        out['rpe_m'] = float(np.sqrt(np.mean(np.sum(de ** 2, axis=1))))
    gc, ec = smap.corridor_id(gt_xy), smap.corridor_id(est_xy)
    inc = gc >= 0
    out['corridor_acc_pct'] = float(100 * np.mean(ec[inc] == gc[inc])) if inc.any() else None
    out['wrong_row_pct'] = float(100 * np.mean((ec[inc] >= 0) & (ec[inc] != gc[inc]))) if inc.any() else None
    if runtimes is not None and len(runtimes):
        out['ms_per_frame'] = float(np.mean(runtimes))
        out['ms_p95'] = float(np.percentile(runtimes, 95))
    return {k: (round(v, 4) if isinstance(v, float) else v) for k, v in out.items()}


# ---------------------------------------------------------------------------------- scenarios
def run_scenario(world, gt, rng, dt=0.1, night=False, field_=None, guard=None, haze=0.0, drift=(0.0, 0.0),
                 init_noise=(0.25, 0.25, math.radians(2.0)), clutter=0, dynamic=False, global_search=False,
                 n_beams=360, odom_params=None):
    """Replay a GT trajectory through simulated sensors into the localizer. GT only drives the simulators.
    `odom_params`: use WheelGyroOdometry with this error model instead of the simple (ds, dyaw) noise model."""
    if odom_params is not None:
        # shortcut: OdomDelta carries (ds, dyaw) only, so lateral slip reaches raw odometry but not the localizer
        dr = simulate_odometry(gt, dt, odom_params, rng)
        inc = increments(dr)
    else:
        inc, dr = odometry(gt, rng, scale_bias=drift[0], yaw_bias_per_m=drift[1])
    init = gt[0] + rng.normal(0, 1, 3) * np.array(init_noise)
    loc = SolarParkLocalizer(world.smap, init_pose=None if global_search else init, night_mode=night)
    if guard is not None:
        loc.attach_vpr(guard)
    est, ms, vpr_n, rev_n, conv_at = [], [], 0, 0, None
    est.append(loc.state())
    for i in range(1, len(gt)):
        dyn = None
        if dynamic and (i // 50) % 3 == 0:  # a person walking 3 m ahead every few seconds
            dyn = gt[i, :2] + 3.0 * np.array([math.cos(gt[i, 2]), math.sin(gt[i, 2])]) + rng.normal(0, 0.3, 2)
        pts = world.scan(gt[i], rng, n_beams=n_beams, clutter=clutter, dynamic=dyn)
        desc = luma = None
        if field_ is not None and not night:
            desc, luma = field_(gt[i], rng, haze=haze), 120.0
        elif night:
            luma = 0.0
        st = loc.step(OdomDelta(*inc[i - 1]), pts, rgb_desc=desc, rgb_luma=luma, dt=dt)
        est.append(st)
        ms.append(st.runtime_ms)
        vpr_n += st.vpr_used
        rev_n += st.reverse_vpr
        if conv_at is None and st.mode == 'track':
            conv_at = i
    exy = np.array([[e.x, e.y] for e in est])
    return dict(loc=loc, est=est, est_xy=exy, odom_xy=dr[:, :2], runtimes=np.array(ms), vpr_used=vpr_n,
                vpr_reverse=rev_n, converged_at=conv_at, inc=inc)


def drive_to_row(world, loc, gt_pose, target, rng, dt=0.1, max_steps=4000, tol=0.2, v_max=0.5):
    """Closed loop: unicycle controller steered only by localizer estimates; truth only moves the robot."""
    pose = np.array(gt_pose, float)
    est = loc.state()
    for _ in range(max_steps):
        nav = loc.navigate_to_row(target, est, tol=tol)
        if nav.reached:
            break
        wx, wy = nav.next_wp
        err = float(wrap(math.atan2(wy - est.y, wx - est.x) - est.yaw))
        dist = math.hypot(wx - est.x, wy - est.y)
        w = float(np.clip(1.8 * err, -0.8, 0.8))
        v = v_max * max(0.0, math.cos(err)) ** 3 * min(1.0, dist / 0.8 + 0.15) if abs(err) < 1.0 else 0.0
        ds_true, dyaw_true = v * dt, w * dt
        th = pose[2] + dyaw_true / 2
        pose = np.array([pose[0] + ds_true * math.cos(th), pose[1] + ds_true * math.sin(th), wrap(pose[2] + dyaw_true)])
        meas = OdomDelta(ds_true * (1 + rng.normal(0, 0.01)), dyaw_true + rng.normal(0, 0.002))
        est = loc.step(meas, world.scan(pose, rng), rgb_desc=None, rgb_luma=0.0, dt=dt)
    nav = loc.navigate_to_row(target, est, tol=tol)
    return dict(true_err_m=float(math.hypot(pose[0] - nav.x_goal, pose[1] - nav.y_goal)), reached=nav.reached,
                est_err_m=nav.dist_m, pose=pose)


def synthetic_suite(seed=0, n_corr=3, dt=0.1):
    rng = np.random.default_rng(seed)
    world = World()
    route = densify(serpentine(n_corr))
    gt = drive(route, speed_profile('const', rng, dt=dt, v=0.6))
    field_ = VPRField()
    db_desc, db_gt = vpr_database(field_, gt, rng)
    mk_guard = lambda: RowGuardV2(db_desc, db_gt[:, :2], db_gt[:, 2], world.smap.corridor_id(db_gt[:, :2]))
    res = {}

    def rec(name, r, gt_):
        m = metrics(gt_[:, :2], r['est_xy'], world.smap, r['runtimes'])
        m['raw_odom'] = metrics(gt_[:, :2], r['odom_xy'], world.smap)
        m['raw_odom']['drift'] = drift_growth(gt_[:, :2], r['odom_xy'])
        m['vpr_used_frames'] = int(r['vpr_used'])
        res[name] = m

    rec('day_vpr', run_scenario(world, gt, rng, dt, field_=field_, guard=mk_guard()), gt)
    rec('night_lidar_only', run_scenario(world, gt, rng, dt, night=True), gt)
    gv = drive(route, speed_profile('variable', rng, dt=dt), reverse_gear_at=(400, 440))
    rec('variable_speed_stops_backup', run_scenario(world, gv, rng, dt, night=True), gv)
    rev = drive(densify(serpentine(n_corr)[::-1]), speed_profile('const', rng, dt=dt, v=0.6))
    rr = run_scenario(world, rev, rng, dt, field_=field_, guard=mk_guard())
    rec('reverse_travel_oneway_vpr', rr, rev)
    rec('haze_vpr', run_scenario(world, gt, rng, dt, field_=field_, guard=mk_guard(), haze=0.6), gt)
    rec('drift_4pct_1p5degpm', run_scenario(world, gt, rng, dt, night=True, drift=(0.04, math.radians(1.5))), gt)
    rec('agri_clutter_dynamic', run_scenario(world, gt, rng, dt, night=True, clutter=60, dynamic=True), gt)
    for prof in ('nominal', 'stressed'):  # WheelGyroOdometry error profiles from the robot yaml
        rec(f'night_odom_{prof}', run_scenario(world, gt, rng, dt, night=True, odom_params=profile_params(prof)), gt)
    kid = run_scenario(world, gt[300:], rng, dt, night=True, global_search=True)
    m = metrics(gt[300:][kid['converged_at']:, :2], kid['est_xy'][kid['converged_at']:], world.smap, kid['runtimes'])
    m['converged_after_m'] = round(float(np.abs(kid['inc'][:kid['converged_at'], 0]).sum()), 2)
    res['kidnapped_global'] = m
    # night dispatch to a target corridor after localizing along the first corridor
    nr = run_scenario(world, gt[:350], rng, dt, night=True)
    nav = drive_to_row(world, nr['loc'], gt[349], target=2, rng=rng, dt=dt)
    res['night_navigate_to_row2'] = dict(arrival_err_m=round(nav['true_err_m'], 4), reached=bool(nav['reached']))
    return res


# ------------------------------------------------------------------------------ captured runs
def read_clouds(path):
    scans = []
    with open(path, 'rb') as f:
        while True:
            hdr = f.read(4)
            if len(hdr) < 4:
                break
            n = int.from_bytes(hdr, 'little')
            buf = f.read(n * VELO_DTYPE.itemsize)
            if len(buf) < n * VELO_DTYPE.itemsize:
                break
            scans.append(np.frombuffer(buf, dtype=VELO_DTYPE))
    return scans


def tum_xyyaw(tum):
    q = tum[:, 4:8]
    yaw = np.arctan2(2 * (q[:, 3] * q[:, 2] + q[:, 0] * q[:, 1]), 1 - 2 * (q[:, 1] ** 2 + q[:, 2] ** 2))
    return np.column_stack([tum[:, 1], tum[:, 2], yaw])


def to_world(p, origin):
    c, s = math.cos(origin[2]), math.sin(origin[2])
    return np.column_stack([origin[0] + c * p[:, 0] - s * p[:, 1], origin[1] + s * p[:, 0] + c * p[:, 1],
                            wrap(p[:, 2] + origin[2])])


def profile_odom_tum(ref, params, rng):
    """Odometry TUM rows simulated from reference.tum through WheelGyroOdometry with `params`."""
    g = tum_xyyaw(ref)
    dr = simulate_odometry(g, float(np.median(np.diff(ref[:, 0]))), params, rng)
    h = dr[:, 2] / 2
    z = np.zeros(len(dr))
    return np.column_stack([ref[:, 0], dr[:, 0], dr[:, 1], z, z, z, np.sin(h), np.cos(h)])


def evaluate_run(run_dir, smap, origin, rng, init_noise=(0.25, 0.25, math.radians(2.0)), odom_profile=None):
    """Replay a live_slam run. origin = world (x, y, yaw) of the camera_init frame (IMU at route start).
    `odom_profile`: None replays the recorded odom.tum; nominal/stressed re-simulates odometry from
    reference.tum through WheelGyroOdometry with that robot-yaml error profile."""
    run_dir = Path(run_dir)
    ref = np.loadtxt(run_dir / 'reference.tum')
    odom = np.loadtxt(run_dir / 'odom.tum') if odom_profile is None else profile_odom_tum(ref, profile_params(odom_profile), rng)
    scans = read_clouds(run_dir / 'clouds.bin')
    n = min(len(ref), len(odom))
    sidx = np.round(np.linspace(0, len(scans) - 1, n)).astype(int) if len(scans) != n else np.arange(n)
    gt_w = to_world(tum_xyyaw(ref[:n]), origin)
    od = tum_xyyaw(odom[:n])
    od_w = to_world(od, origin)
    out = dict(raw_odom=metrics(gt_w[:, :2], od_w[:, :2], smap))
    out['raw_odom']['drift'] = drift_growth(gt_w[:, :2], od_w[:, :2])
    if (run_dir / 'fastlio.tum').exists():
        lio = np.loadtxt(run_dir / 'fastlio.tum')
        if len(lio) > 10:
            lw = to_world(tum_xyyaw(lio), origin)
            lx = np.column_stack([np.interp(ref[:n, 0], lio[:, 0], lw[:, k]) for k in (0, 1)])
            out['fastlio2'] = metrics(gt_w[:, :2], lx, smap)

    def replay(order, deltas=None, name=''):
        init = gt_w[order[0]] + rng.normal(0, 1, 3) * np.array(init_noise)  # dock pose, not GT trajectory
        loc = SolarParkLocalizer(smap, init_pose=init, night_mode=True)
        est, ms = [loc.state()], []
        for j, i in enumerate(order[1:]):
            u = OdomDelta(*deltas[j]) if deltas is not None else odom[i, 1:8]
            if deltas is None and j == 0:
                loc.step(odom[order[0], 1:8], None)  # prime the absolute-odometry differencer
            st = loc.step(u, scans[sidx[i]], dt=0.1)
            est.append(st)
            ms.append(st.runtime_ms)
        exy = np.array([[e.x, e.y] for e in est])
        out[name] = metrics(gt_w[order, :2], exy, smap, ms)

    idx = np.arange(n)
    replay(idx, name='night_lidar_only')
    keep = np.cumsum(rng.integers(1, 5, n))  # variable speed: 1x-4x frame strides
    replay(idx[:1].tolist() + keep[keep < n].tolist(), name='variable_speed_resampled')
    # reverse: play the run backwards -> negative ds (rover backing along its path)
    inc = []
    for a, b in zip(idx[::-1][:-1], idx[::-1][1:]):
        c, s = math.cos(od[a, 2]), math.sin(od[a, 2])
        d = od[b, :2] - od[a, :2]
        inc.append((c * d[0] + s * d[1], float(wrap(od[b, 2] - od[a, 2]))))
    replay(idx[::-1], np.array(inc), name='reverse_travel')
    inc_f = []
    for a, b in zip(idx[:-1], idx[1:]):
        c, s = math.cos(od[a, 2]), math.sin(od[a, 2])
        d = od[b, :2] - od[a, :2]
        ds = c * d[0] + s * d[1]
        inc_f.append((ds * 1.04, float(wrap(od[b, 2] - od[a, 2])) + math.radians(1.5) * abs(ds)))
    replay(idx, np.array(inc_f), name='drift_4pct_1p5degpm')
    return out


# ------------------------------------------------------------------------------------- console
def table(res):
    cols = ('ate_rmse_m', 'rpe_m', 'corridor_acc_pct', 'wrong_row_pct', 'ms_per_frame')
    print(f"{'scenario':32s} " + ' '.join(f'{c:>16s}' for c in cols) + f" {'raw_odom_ate':>14s}")
    for k, m in res.items():
        if not isinstance(m, dict):
            continue
        if 'arrival_err_m' in m:
            print(f"{k:32s} arrival_err_m={m['arrival_err_m']} reached={m['reached']}")
            continue
        vals = ' '.join(f"{m.get(c) if m.get(c) is not None else '-':>16}" for c in cols)
        raw = m.get('raw_odom', {}).get('ate_rmse_m', '-') if isinstance(m.get('raw_odom'), dict) else '-'
        print(f'{k:32s} {vals} {raw:>14}')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('runs', nargs='*', type=Path)
    ap.add_argument('--synthetic', action='store_true')
    ap.add_argument('--map', default='sand', help='site key in configs/maps.yaml (run mode)')
    ap.add_argument('--pcd', type=Path, default=None, help='optional fastlio_map.pcd prior instead of catalogue')
    ap.add_argument('--init', type=float, nargs=3, default=None, metavar=('X', 'Y', 'YAW'),
                    help='world pose of the run start (default: maps.routes.Route(map).pose(0))')
    ap.add_argument('--corridors', type=int, default=3)
    ap.add_argument('--seed', type=int, default=0)
    ap.add_argument('--out', type=Path, default=None)
    ap.add_argument('--odom-profile', nargs='+', default=['recorded'], choices=['recorded', 'nominal', 'stressed'],
                    help='run mode: replay recorded odom.tum and/or re-simulate odometry with a robot-yaml error profile')
    a = ap.parse_args()
    t0 = time.time()
    if a.synthetic or not a.runs:
        res = synthetic_suite(a.seed, a.corridors)
    else:
        from maps.routes import Route  # needs site data + pxr; only in run mode
        route = Route(a.map)
        origin = a.init if a.init is not None else (float(route.xy[0, 0]), float(route.xy[0, 1]), float(route.yaw[0]))
        smap = ParkStructureMap.from_site(route.site, a.map, pcd_path=a.pcd, pcd_origin=origin)
        res = {f'{r}[{p}]': evaluate_run(r, smap, origin, np.random.default_rng(a.seed), odom_profile=None if p == 'recorded' else p)
               for r in a.runs for p in a.odom_profile}
    res = dict(results=res, meta=dict(wall_s=round(time.time() - t0, 1), seed=a.seed))
    for k, v in res['results'].items():
        if a.runs and not a.synthetic:
            print(f'== {k}')
            table(v)
    if a.synthetic or not a.runs:
        table(res['results'])
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(json.dumps(res, indent=2))
        print('wrote', a.out)


if __name__ == '__main__':
    main()
