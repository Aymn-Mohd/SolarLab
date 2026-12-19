"""SolarParkLocalizer verification on the synthetic multi-corridor park (maps/eval_localizer.py)."""
import inspect
import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from maps import localizer as L  # noqa: E402
from maps.eval_localizer import (VPRField, World, densify, drive, drive_to_row, metrics, odometry,  # noqa: E402
                                 run_scenario, serpentine, speed_profile, vpr_database)

DT = 0.1


@pytest.fixture(scope='module')
def world():
    return World()


@pytest.fixture(scope='module')
def gt():
    return drive(densify(serpentine(3)), speed_profile('const', np.random.default_rng(1), dt=DT, v=0.6))


@pytest.fixture(scope='module')
def vpr(world, gt):
    f = VPRField()
    db, dbg = vpr_database(f, gt, np.random.default_rng(2))
    return f, db, dbg, world.smap.corridor_id(dbg[:, :2])


def guard_for(world, vpr):
    f, db, dbg, dbc = vpr
    return L.RowGuardV2(db, dbg[:, :2], dbg[:, 2], dbc, one_way=True)


@pytest.fixture(scope='module')
def night(world, gt):
    return run_scenario(world, gt, np.random.default_rng(3), DT, night=True)


def score(world, gt, r):
    return metrics(gt[:, :2], r['est_xy'], world.smap, r['runtimes'])


# ------------------------------------------------------------------------------------------ map
def test_structure_map_corridors(world):
    m = world.smap
    np.testing.assert_allclose(m.corridor_ys, [3.1, 9.3, 15.5, 21.7, 27.9], atol=1e-6)
    assert m.row_pitch == pytest.approx(6.2)
    assert m.corridor_x_bounds[0, 0] == pytest.approx(0.0, abs=0.05)
    assert m.corridor_x_bounds[0, 1] == pytest.approx(42.06, abs=0.05)
    assert m.corridor_id(np.array([10.0, 9.0])) == 1
    assert m.corridor_id(np.array([-3.0, 9.3])) == -1  # headland
    assert {lm['kind'] for lm in m.landmarks} >= {'inverter', 'building', 'fence'}
    # distance field: inside a panel footprint is 0, corridor centre ~ half the free gap
    assert m.lookup(m.dist, np.array([5.0]), np.array([6.2]))[0] == 0.0
    assert m.lookup(m.dist, np.array([5.0]), np.array([3.1]))[0] == pytest.approx((6.2 - 2.065) / 2, abs=0.15)


def test_map_from_points_and_pcd_roundtrip(world, tmp_path):
    occ = world.truth.occ
    iy, ix = np.nonzero(occ)
    xyz = np.column_stack([world.truth.x0 + (ix + 0.5) * world.truth.res, world.truth.y0 + (iy + 0.5) * world.truth.res,
                           np.full(len(ix), 1.0)])
    pcd = tmp_path / 'map.pcd'
    hdr = ('VERSION 0.7\nFIELDS x y z intensity\nSIZE 4 4 4 4\nTYPE F F F F\nCOUNT 1 1 1 1\n'
           f'WIDTH {len(xyz)}\nHEIGHT 1\nVIEWPOINT 0 0 0 1 0 0 0\nPOINTS {len(xyz)}\nDATA binary\n')
    pcd.write_bytes(hdr.encode() + np.column_stack([xyz, np.ones(len(xyz))]).astype('<f4').tobytes())
    back = L.read_pcd(pcd)
    np.testing.assert_allclose(back, xyz, atol=1e-4)
    m2 = L.ParkStructureMap.from_points(back, res=0.1, min_hits=1, rows=world.smap.rows)
    np.testing.assert_allclose(m2.corridor_ys, world.smap.corridor_ys)
    probe = np.array([[5.0, 3.1], [20.0, 9.3], [-3.0, 15.0]])
    np.testing.assert_allclose(m2.lookup(m2.dist, probe[:, 0], probe[:, 1]),
                               world.smap.lookup(world.smap.dist, probe[:, 0], probe[:, 1]), atol=0.15)


# ---------------------------------------------------------------------------------- leakage
def test_zero_ground_truth_leakage(world, gt):
    params = set(inspect.signature(L.SolarParkLocalizer.step).parameters)
    assert params == {'self', 'odom_pose_or_delta', 'lidar_points_body', 'imu_gyr_z', 'rgb_desc', 'rgb_luma', 'dt',
                      'lidar_frame'}
    src = inspect.getsource(L)
    for bad in ('reference.tum', 'groundtruth', 'ground_truth', 'frames.json'):
        assert bad not in src
    g = gt[:400].copy()
    rng = np.random.default_rng(11)
    inc, _ = odometry(g, rng)
    scans = [world.scan(p, rng) for p in g]
    init = g[0] + [0.2, -0.15, 0.02]

    def replay():
        loc = L.SolarParkLocalizer(world.smap, init_pose=init, night_mode=True, seed=0)
        return np.array([[s.x, s.y, s.yaw] for s in
                         (loc.step(L.OdomDelta(*inc[i - 1]), scans[i], rgb_luma=0.0) for i in range(1, len(g)))]), loc

    a, loc = replay()
    truth = g.copy()
    g[:] = np.nan  # destroy GT: sensors already sampled, localizer output must be unchanged
    b, _ = replay()
    np.testing.assert_array_equal(a, b)
    assert np.isfinite(b).all()
    assert np.sqrt(np.mean(np.sum((b[:, :2] - truth[1:, :2]) ** 2, axis=1))) < 0.15
    for v in vars(loc).values():  # no GT-shaped array stored anywhere in the localizer
        assert not (isinstance(v, np.ndarray) and v.shape == truth.shape)


# --------------------------------------------------------------------------------- accuracy
def test_daytime_with_vpr(world, gt, vpr):
    r = run_scenario(world, gt, np.random.default_rng(4), DT, field_=vpr[0], guard=guard_for(world, vpr))
    m = score(world, gt, r)
    assert m['ate_rmse_m'] < 0.15, m
    assert m['wrong_row_pct'] == 0.0, m
    assert r['vpr_used'] > 100  # VPR actually fused in clear daylight


def test_pitch_black_night_and_dispatch(world, gt, night, vpr):
    m = score(world, gt, night)
    assert m['ate_rmse_m'] < 0.20, m
    assert m['wrong_row_pct'] == 0.0, m
    assert not any(e.vpr_used for e in night['est'])
    # a dark RGB frame (luma < 12) forces zero visual weight even if a descriptor is supplied
    g = guard_for(world, vpr)
    assert g.update(vpr[1][10], vpr[2][10, :2], vpr[2][10, 2], np.eye(2) * 0.01, 0.1, luma=3.0).reason == 'dark'
    # autonomous night dispatch: localize along corridor 0, then drive (on estimates only) into corridor 2
    rng = np.random.default_rng(5)
    r = run_scenario(world, gt[:350], rng, DT, night=True)
    nav = drive_to_row(world, r['loc'], gt[349], target=2, rng=rng, dt=DT)
    assert nav['reached'] and nav['true_err_m'] < 0.35, nav


def test_variable_speed_stops_backup_and_sparse_lidar(world):
    rng = np.random.default_rng(6)
    ds = speed_profile('variable', rng, dt=DT)
    g = drive(densify(serpentine(3)), ds, reverse_gear_at=(400, 440))
    v = np.linalg.norm(np.diff(g[:, :2], axis=0), axis=1) / DT
    assert v.max() > 0.8 and (v < 1e-6).sum() > 20 and np.percentile(v[v > 0.05], 10) < 0.35
    r = run_scenario(world, g, rng, DT, night=True)
    assert (r['inc'][:, 0] < -0.01).sum() > 20  # the rover really reversed
    m = score(world, g, r)
    assert m['ate_rmse_m'] < 0.20, m
    assert m['wrong_row_pct'] == 0.0, m
    # LiDAR dropouts: 3 s blackouts every 10 s must degrade gracefully, never jump rows
    loc = L.SolarParkLocalizer(world.smap, init_pose=g[0], night_mode=True)
    inc, _ = odometry(g, rng)
    est = [loc.state()]
    for i in range(1, len(g)):
        pts = None if (i % 100) < 30 else world.scan(g[i], rng)
        est.append(loc.step(L.OdomDelta(*inc[i - 1]), pts, dt=DT))
    m2 = metrics(g[:, :2], np.array([[e.x, e.y] for e in est]), world.smap)
    assert m2['wrong_row_pct'] == 0.0 and m2['ate_rmse_m'] < 0.25, m2


def test_reverse_travel_on_one_way_vpr_database(world, vpr):
    f, db, dbg, dbc = vpr
    rng = np.random.default_rng(7)
    rev = drive(densify(serpentine(3)[::-1]), speed_profile('const', rng, dt=DT, v=0.6))
    gc = world.smap.corridor_id(rev[:, :2])
    q = [(i, f(rev[i], rng)) for i in range(0, len(rev), 3) if gc[i] >= 0]
    raw = np.mean([dbc[int(np.argmax(db @ d))] not in (-1, gc[i]) for i, d in q])
    assert raw > 0.5  # raw VPR catastrophically aliases rows when driving against the database
    r = run_scenario(world, rev, rng, DT, field_=f, guard=guard_for(world, vpr))
    m = score(world, rev, r)
    assert m['wrong_row_pct'] < 2.0, m
    assert m['ate_rmse_m'] < 0.20, m
    assert r['vpr_used'] == 0 and r['vpr_reverse'] > 0.8 * len(rev)  # guard detected reverse and abstained


def test_clear_to_haze_adaptive_margin(world, gt, vpr):
    f, db, dbg, dbc = vpr
    rng = np.random.default_rng(8)
    gc = world.smap.corridor_id(gt[:, :2])
    clear_cos = [float(np.max(db @ f(gt[i], rng))) for i in range(0, len(gt), 5)]
    thr = float(np.median(clear_cos))  # fixed threshold tuned on clear weather (accepts ~50%)
    g = guard_for(world, vpr)
    raw_w = fix_acc = acc = acc_w = n = 0
    for i in range(1, len(gt), 2):
        if gc[i] < 0:
            continue
        d = f(gt[i], rng, haze=0.6)
        sims = db @ d
        j = int(np.argmax(sims))
        n += 1
        raw_w += dbc[j] not in (-1, gc[i])
        fix_acc += sims[j] > thr
        est = gt[i] + rng.normal(0, [0.05, 0.05, 0.01])
        dec = g.update(d, est[:2], est[2], np.eye(2) * 0.01, ds=0.12, luma=120.0)
        acc += dec.used
        acc_w += dec.used and dec.corridor not in (-1, gc[i])
    assert raw_w / n > 0.2  # haze makes raw VPR alias rows
    assert fix_acc == 0  # clear-tuned cosine threshold goes blind in haze
    assert acc > 0.02 * n  # z-score/ratio guard still uses VPR without retuning...
    assert acc_w / max(acc, 1) <= 0.02  # ...and keeps the wrong-row rate of accepted matches <= 2%
    r = run_scenario(world, gt, rng, DT, field_=f, guard=guard_for(world, vpr), haze=0.6)
    m = score(world, gt, r)
    assert m['wrong_row_pct'] == 0.0 and m['ate_rmse_m'] < 0.15, m


def test_high_wheel_drift_snaps_back(world, gt):
    r = run_scenario(world, gt, np.random.default_rng(9), DT, night=True, drift=(0.04, math.radians(1.5)))
    m = score(world, gt, r)
    raw = metrics(gt[:, :2], r['odom_xy'], world.smap)
    assert m['ate_rmse_m'] < 0.5 * raw['ate_rmse_m'], (m, raw)
    assert m['ate_rmse_m'] < 0.20 and m['wrong_row_pct'] == 0.0, m


def test_clutter_and_dynamic_obstacles(world, gt):
    r = run_scenario(world, gt, np.random.default_rng(10), DT, night=True, clutter=60, dynamic=True)
    m = score(world, gt, r)
    assert m['ate_rmse_m'] < 0.20 and m['wrong_row_pct'] == 0.0, m


def test_kidnapped_global_relocalization(world, gt):
    g = gt[1000:]
    r = run_scenario(world, g, np.random.default_rng(12), DT, night=True, global_search=True)
    c = r['converged_at']
    assert c is not None and np.abs(r['inc'][:c, 0]).sum() < 40.0
    m = metrics(g[c:, :2], r['est_xy'][c:], world.smap)
    assert m['ate_rmse_m'] < 0.20 and m['wrong_row_pct'] == 0.0, m


def test_realtime_latency(world, gt, night):
    assert np.mean(night['runtimes']) < 25.0
    # worst case: dense raw scan (360 beams + ground + clutter + dynamic object) every frame
    loc = L.SolarParkLocalizer(world.smap, init_pose=gt[0], night_mode=True)
    rng = np.random.default_rng(13)
    inc, _ = odometry(gt[:300], rng)
    ms = [loc.step(L.OdomDelta(*inc[i - 1]), world.scan(gt[i], rng, n_beams=720, clutter=80, dynamic=gt[i, :2] + 3),
                   dt=DT).runtime_ms for i in range(1, 300)]
    assert np.mean(ms) < 25.0, np.mean(ms)


def test_odometry_input_forms_agree(world, gt):
    """(ds, dyaw) deltas, absolute (x, y, yaw), 4x4 and TUM rows give the same prediction."""
    g = gt[:50]
    outs = []
    for form in ('delta', 'xyyaw', 'mat', 'tum'):
        loc = L.SolarParkLocalizer(world.smap, init_pose=g[0], night_mode=True)
        if form != 'delta':
            loc.step(_form(g[0], form))
        for i in range(1, len(g)):
            if form == 'delta':
                d = g[i, :2] - g[i - 1, :2]
                u = (math.cos(g[i - 1, 2]) * d[0] + math.sin(g[i - 1, 2]) * d[1], float(L.wrap(g[i, 2] - g[i - 1, 2])))
            else:
                u = _form(g[i], form)
            st = loc.step(u)
        outs.append([st.x, st.y, st.yaw])
    np.testing.assert_allclose(outs, np.repeat([outs[0]], 4, axis=0), atol=2e-3)
    np.testing.assert_allclose(outs[0][:2], g[-1, :2], atol=0.02)


def _form(p, form):
    x, y, a = p
    if form == 'xyyaw':
        return np.array([x, y, a])
    if form == 'mat':
        T = np.eye(4)
        T[:2, :2] = [[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]]
        T[:2, 3] = x, y
        return T
    return np.array([x, y, 0.0, 0.0, 0.0, math.sin(a / 2), math.cos(a / 2)])


def test_replay_captured_run_directory(world, gt, tmp_path):
    """evaluate_run on a run dir written in live_slam.py's format (camera_init TUM + clouds.bin)."""
    from maps.eval_localizer import evaluate_run
    from scipy.spatial.transform import Rotation as Rot
    g = gt[:500]
    rng = np.random.default_rng(14)
    origin = g[0].copy()
    c, s = math.cos(-origin[2]), math.sin(-origin[2])

    def rel(p):  # world -> camera_init (start pose) frame
        d = p[:, :2] - origin[:2]
        return np.column_stack([c * d[:, 0] - s * d[:, 1], s * d[:, 0] + c * d[:, 1], L.wrap(p[:, 2] - origin[2])])

    def tum(p):
        q = Rot.from_euler('z', p[:, 2:3]).as_quat()
        return np.column_stack([np.arange(len(p)) * DT, p[:, 0], p[:, 1], np.full(len(p), 0.0), q])

    _, dr = odometry(g, rng)
    np.savetxt(tmp_path / 'reference.tum', tum(rel(g)))
    np.savetxt(tmp_path / 'odom.tum', tum(rel(dr)))
    np.savetxt(tmp_path / 'fastlio.tum', tum(rel(g + rng.normal(0, 0.03, g.shape))))
    with open(tmp_path / 'clouds.bin', 'wb') as f:
        for p in g:
            pts = world.scan(p, rng)
            arr = np.zeros(len(pts), L.VELO_DTYPE)
            arr['x'], arr['y'], arr['z'] = pts.T
            f.write(len(arr).to_bytes(4, 'little'))
            f.write(arr.tobytes())
    out = evaluate_run(tmp_path, world.smap, origin, np.random.default_rng(0))
    for k in ('night_lidar_only', 'variable_speed_resampled', 'reverse_travel', 'drift_4pct_1p5degpm'):
        assert out[k]['ate_rmse_m'] < 0.20 and out[k]['wrong_row_pct'] == 0.0, (k, out[k])
    assert out['fastlio2']['ate_rmse_m'] < 0.1
    assert out['drift_4pct_1p5degpm']['ate_rmse_m'] < out['raw_odom']['ate_rmse_m']


def test_wheel_spin_while_stalled_does_not_drag_estimate(world, gt):
    """Live PhysX regression: skid-steer wheels report ~0.4 m/s while the rover is stuck in a headland turn."""
    rng = np.random.default_rng(13)
    g = np.vstack([gt[:300], np.repeat(gt[299:300], 80, axis=0), gt[300:420]])
    inc, _ = odometry(g, rng)
    inc[299:379, 0] = 0.04  # 3.2 m of phantom wheel travel
    loc = L.SolarParkLocalizer(world.smap, init_pose=g[0], night_mode=True)
    err = []
    for i in range(1, len(g)):
        st = loc.step(L.OdomDelta(*inc[i - 1]), world.scan(g[i], rng), dt=DT)
        err.append(math.hypot(st.x - g[i, 0], st.y - g[i, 1]))
    assert max(err) < 1.0 and err[-1] < 0.2, (max(err), err[-1])
