"""Evaluate all 5 SLAM/odometry methods across SolarLab's 3 maps (MarsLab Table IV, V, Fig. 8, 9, 10).

Methods evaluated per map (sand, agri, europe):
  1. ORB-SLAM3 Monocular RGB  (low dust aod=0.05 & high dust aod=1.00) -> Sim(3) Umeyama ATE, RPE, tracking %
  2. ORB-SLAM3 RGB-D          (low dust aod=0.05 & high dust aod=1.00) -> SE(3) Umeyama ATE, RPE, tracking % + 3D map
  3. Wheel + Gyro Odometry    (odom.tum vs reference.tum)              -> SE(3) Umeyama ATE, RPE, drift %
  4. KISS-ICP                 (clouds.bin via .local/model5/bin/python)-> SE(3) Umeyama ATE, RPE, drift %
  5. FAST-LIO2 (Live ROS 2)   (fastlio.tum vs reference.tum)           -> SE(3) Umeyama ATE, RPE, drift % + fastlio_map.pcd

Usage:
  PYTHONPATH=. .local/v8/bin/python maps/paper_eval_slam.py runs/paper/slam runs/paper/results
"""
from __future__ import annotations

import argparse
import itertools
import json
import os
import subprocess
import time
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.spatial.transform import Rotation as Rot

VELO_DTYPE = np.dtype([
    ('x', '<f4'), ('y', '<f4'), ('z', '<f4'),
    ('intensity', '<f4'), ('time', '<f4'), ('ring', '<u2'), ('pad', '<u2'),
])

CAMERA_YAML_TMPL = """%YAML:1.0
File.version: "1.0"
Camera.type: "PinHole"
Camera1.fx: {fx}
Camera1.fy: {fy}
Camera1.cx: {cx}
Camera1.cy: {cy}
Camera1.k1: {k1}
Camera1.k2: {k2}
Camera1.p1: {p1}
Camera1.p2: {p2}
Camera1.k3: {k3}
Camera.width: {w}
Camera.height: {h}
Camera.fps: {fps}
Camera.RGB: 0
Stereo.ThDepth: 40.0
Stereo.b: 0.07732
RGBD.DepthMapFactor: {dmf}
loopClosing: {lc}
ORBextractor.nFeatures: 1200
ORBextractor.scaleFactor: 1.2
ORBextractor.nLevels: 8
ORBextractor.iniThFAST: 20
ORBextractor.minThFAST: 7
Viewer.KeyFrameSize: 0.05
Viewer.KeyFrameLineWidth: 1.0
Viewer.GraphLineWidth: 0.9
Viewer.PointSize: 2.0
Viewer.CameraSize: 0.08
Viewer.CameraLineWidth: 3.0
Viewer.ViewpointX: 0.0
Viewer.ViewpointY: -0.7
Viewer.ViewpointZ: -1.8
Viewer.ViewpointF: 500.0
"""


def umeyama(est_xyz: np.ndarray, gt_xyz: np.ndarray, sim3: bool = False):
    """Align est_xyz -> gt_xyz via Umeyama SE(3) or Sim(3). Returns (s, R, t, aligned)."""
    P = np.asarray(est_xyz, float)
    Q = np.asarray(gt_xyz, float)
    if len(P) < 3:
        return 1.0, np.eye(3), np.zeros(3), P.copy()
    muP = P.mean(0)
    muQ = Q.mean(0)
    Pc = P - muP
    Qc = Q - muQ
    cov = (Qc.T @ Pc) / len(P)
    U, D, Vt = np.linalg.svd(cov)
    S = np.eye(3)
    if np.linalg.det(U) * np.linalg.det(Vt) < 0:
        S[2, 2] = -1.0
    R = U @ S @ Vt
    varP = float(np.mean(np.sum(Pc ** 2, axis=1)))
    scale = float(np.trace(np.diag(D) @ S) / varP) if (sim3 and varP > 1e-12) else 1.0
    t = muQ - scale * (R @ muP)
    aligned = scale * (P @ R.T) + t
    return scale, R, t, aligned


def interp_ref(ref_tum: np.ndarray, ts: np.ndarray) -> np.ndarray:
    """Linearly interpolate reference XYZ positions at target timestamps ts."""
    t0 = ref_tum[:, 0]
    out = np.column_stack([np.interp(ts, t0, ref_tum[:, k]) for k in (1, 2, 3)])
    return out


def compute_rpe(est_xyz: np.ndarray, gt_xyz: np.ndarray, stride: int = 10) -> float | None:
    """Translational Relative Pose Error (RMSE of displacement vectors over `stride` steps ≈ 1.0 s)."""
    if len(est_xyz) <= stride:
        return None
    d_est = est_xyz[stride:] - est_xyz[:-stride]
    d_gt = gt_xyz[stride:] - gt_xyz[:-stride]
    err = np.linalg.norm(d_est - d_gt, axis=1)
    return float(np.sqrt(np.mean(err ** 2)))


def score_trajectory(est_ts: np.ndarray, est_xyz: np.ndarray, ref_tum: np.ndarray,
                     route_len_m: float, sim3: bool = False, rpe_stride: int = 10):
    if len(est_xyz) < 10:
        return dict(status='failed', n=len(est_xyz), ate_rmse_m=None, ate_max_m=None,
                    rpe_trans_m=None, drift_pct=None, scale=None), None, None
    # Restrict to overlapping timestamp span
    ok = (est_ts >= ref_tum[0, 0] - 0.05) & (est_ts <= ref_tum[-1, 0] + 0.05)
    est_ts, est_xyz = est_ts[ok], est_xyz[ok]
    if len(est_xyz) < 10:
        return dict(status='failed', n=len(est_xyz), ate_rmse_m=None, ate_max_m=None,
                    rpe_trans_m=None, drift_pct=None, scale=None), None, None
    gt_xyz = interp_ref(ref_tum, est_ts)
    scale, R, t, aligned = umeyama(est_xyz, gt_xyz, sim3=sim3)
    err = np.linalg.norm(aligned - gt_xyz, axis=1)
    ate_rmse = float(np.sqrt(np.mean(err ** 2)))
    ate_max = float(err.max())
    rpe_m = compute_rpe(aligned, gt_xyz, stride=rpe_stride)
    drift_pct = 100.0 * ate_rmse / max(route_len_m, 1e-6)
    return dict(
        status='ok',
        n=int(len(est_xyz)),
        ate_rmse_m=round(ate_rmse, 4),
        ate_max_m=round(ate_max, 4),
        rpe_trans_m=round(rpe_m, 4) if rpe_m is not None else None,
        drift_pct=round(drift_pct, 4),
        scale=round(float(scale), 4),
    ), aligned, (scale, R, t)


def run_kiss_icp(run_dir: Path, force: bool = False) -> Path:
    out_tum = run_dir / 'kissicp.tum'
    if out_tum.exists() and not force:
        return out_tum
    helper = """
import sys, math, numpy as np
from pathlib import Path
from kiss_icp.kiss_icp import KissICP
from kiss_icp.config import KISSConfig

def mat2quat(R):
    tr = R[0,0] + R[1,1] + R[2,2]
    if tr > 0:
        s = 0.5 / math.sqrt(tr + 1.0)
        return [(R[2,1]-R[1,2])*s, (R[0,2]-R[2,0])*s, (R[1,0]-R[0,1])*s, 0.25/s]
    elif R[0,0] > R[1,1] and R[0,0] > R[2,2]:
        s = 2.0 * math.sqrt(1.0 + R[0,0] - R[1,1] - R[2,2])
        return [0.25*s, (R[0,1]+R[1,0])/s, (R[0,2]+R[2,0])/s, (R[2,1]-R[1,2])/s]
    elif R[1,1] > R[2,2]:
        s = 2.0 * math.sqrt(1.0 + R[1,1] - R[0,0] - R[2,2])
        return [(R[0,1]+R[1,0])/s, 0.25*s, (R[1,2]+R[2,1])/s, (R[0,2]-R[2,0])/s]
    else:
        s = 2.0 * math.sqrt(1.0 + R[2,2] - R[0,0] - R[1,1])
        return [(R[0,2]+R[2,0])/s, (R[1,2]+R[2,1])/s, 0.25*s, (R[1,0]-R[0,1])/s]

run_dir = Path(sys.argv[1])
ref = np.loadtxt(run_dir / 'reference.tum')
VELO_DTYPE = np.dtype([('x','<f4'),('y','<f4'),('z','<f4'),('intensity','<f4'),('time','<f4'),('ring','<u2'),('pad','<u2')])
scans = []
with (run_dir / 'clouds.bin').open('rb') as f:
    while True:
        hdr = f.read(4)
        if len(hdr) < 4:
            break
        n = int.from_bytes(hdr, 'little')
        buf = f.read(n * VELO_DTYPE.itemsize)
        if len(buf) < n * VELO_DTYPE.itemsize:
            break
        pts = np.frombuffer(buf, dtype=VELO_DTYPE)
        scans.append(np.column_stack([pts['x'], pts['y'], pts['z']]).astype(np.float64))

# At 0.5 m/s and 10 Hz, 1 scan = 0.05 m (below KISS-ICP voxel discretization); stride=5 gives 0.25 m/step (2 Hz)
# after skipping the 2.0 s stationary IMU warmup.
ts_all = np.linspace(float(ref[0, 0]), float(ref[-1, 0]), len(scans))
warmup = min(20, max(0, len(scans) // 20))
stride = 5

cfg = KISSConfig()
cfg.data.deskew = False
cfg.data.max_range = 95.0
cfg.data.min_range = 0.45
cfg.mapping.voxel_size = 0.8
cfg.adaptive_threshold.min_motion_th = 0.05
cfg.registration.max_num_threads = 4
od = KissICP(cfg)

rows = []
for idx in range(warmup, len(scans), stride):
    xyz = scans[idx]
    od.register_frame(xyz, np.zeros(len(xyz), dtype=np.float64))
    pose = od.last_pose
    q = mat2quat(pose[:3, :3])
    rows.append([float(ts_all[idx]), pose[0, 3], pose[1, 3], pose[2, 3], q[0], q[1], q[2], q[3]])
np.savetxt(run_dir / 'kissicp.tum', np.asarray(rows))
print('KISS_ICP_OK', run_dir.name, len(rows))
"""
    subprocess.run(['.local/model5/bin/python', '-c', helper, str(run_dir)], check=True)
    return out_tum


def segment_scores(e: np.ndarray, gt: np.ndarray, ok: np.ndarray, sim3: bool, corridors: np.ndarray | None) -> dict:
    """Score each ORB-SLAM3 Atlas map on its own, then each corridor segment inside one map.

    Poses from different Atlas maps live in unrelated frames (and, for mono, unrelated scales); one global
    Umeyama over all of them mixes frames, so its ATE measures map fragmentation, not tracking accuracy.
    Needs the map id column (10th) written by the v9 tracker; without it every pose counts as map 0.
    """
    n = min(len(gt), len(e))
    mid = e[:n, 9].astype(int) if e.shape[1] > 9 else np.zeros(n, int)
    good = ok[:n]
    def score(idx):
        if len(idx) < 20:
            return None
        s, R, t, al = umeyama(e[idx, 2:5], gt[idx, 1:4], sim3=sim3)
        err = np.linalg.norm(al - gt[idx, 1:4], axis=1)
        path = float(np.linalg.norm(np.diff(gt[idx, 1:4], axis=0), axis=1).sum())
        return dict(n=int(len(idx)), path_m=round(path, 2), ate_rmse_m=round(float(np.sqrt(np.mean(err ** 2))), 4),
                    ate_max_m=round(float(err.max()), 4), scale=round(float(s), 4))
    per_map = []
    for m in sorted(set(mid[good].tolist())):
        r = score(np.flatnonzero(good & (mid == m)))
        if r:
            per_map.append(dict(map=int(m), **r))
    per_corr = []
    if corridors is not None:
        c = corridors[:n]
        for m in sorted(set(mid[good].tolist())):
            for k in sorted(set(c[good & (mid == m) & (c >= 0)].tolist())):
                idx = np.flatnonzero(good & (mid == m) & (c == k))
                # split a corridor into contiguous visits (the serpentine can re-enter a corridor)
                for run in np.split(idx, np.flatnonzero(np.diff(idx) > 5) + 1):
                    r = score(run)
                    if r:
                        per_corr.append(dict(map=int(m), corridor=int(k), **r))
    w = np.array([r['n'] for r in per_map], float)
    a = np.array([r['ate_rmse_m'] for r in per_map], float)
    ca = np.array([r['ate_rmse_m'] for r in per_corr], float)
    cd = np.array([100 * r['ate_rmse_m'] / max(r['path_m'], 1e-6) for r in per_corr], float)
    return dict(
        n_maps_scored=len(per_map),
        map_id_available=bool(e.shape[1] > 9),
        per_map_ate_rms_m=round(float(np.sqrt((w * a ** 2).sum() / w.sum())), 4) if len(w) else None,
        largest_map_share_pct=round(float(100 * w.max() / good.sum()), 1) if len(w) else None,
        largest_map_ate_m=round(float(a[w.argmax()]), 4) if len(w) else None,
        corridor_segments=len(per_corr),
        corridor_ate_median_m=round(float(np.median(ca)), 4) if len(ca) else None,
        corridor_ate_max_m=round(float(ca.max()), 4) if len(ca) else None,
        corridor_drift_median_pct=round(float(np.median(cd)), 3) if len(cd) else None,
        per_map=per_map, per_corridor=per_corr)


def run_orbslam3(run_dir: Path, mode: str, done: dict, force: bool = False, loop_closing: bool = True,
                 corridors: np.ndarray | None = None, camera: dict | None = None) -> dict:
    assert mode in ('mono', 'rgbd')
    nav = run_dir / 'nav'
    dst = nav / f"orb_{mode}{'' if loop_closing else '_nolc'}"
    dst.mkdir(parents=True, exist_ok=True)
    score_f = dst / 'score.json'
    pred_f = dst / 'pred.txt'
    log_f = dst / 'tracker.log'

    K = done['camera_K']
    cam = {**dict(k1=0.0, k2=0.0, p1=0.0, p2=0.0, k3=0.0, fps=10), **(camera or {})}
    # depth_map_factor is recorded by newer captures (1000 = mm); legacy runs/paper/slam captures used 5000,
    # which wraps uint16 depth beyond 13.107 m.
    (dst / 'camera.yaml').write_text(CAMERA_YAML_TMPL.format(
        fx=K[0], fy=K[4], cx=K[2], cy=K[5], w=done['width'], h=done['height'],
        dmf=float(done.get('depth_map_factor', 5000.0)), lc=int(loop_closing), **cam))

    if not (pred_f.exists() and pred_f.stat().st_size > 0 and score_f.exists()) or force:
        up = Path('.local/v6/orb').resolve()
        base = Path('.local/v87').resolve()
        # v9 tracker = same ORB-SLAM3 build + Atlas map id column; fall back to the v87 binary if not built
        track = Path('.local/v9/track').resolve()
        if not track.exists():
            track = base / 'track'
        env = os.environ.copy()
        env['LD_LIBRARY_PATH'] = f"{up.parent / 'prefix/lib'}:{up / 'Thirdparty/DBoW2/lib'}:{env.get('LD_LIBRARY_PATH', '')}"
        cmd = [str(track), str(base / 'ORB.bin'), 'camera.yaml', mode, str(nav.resolve()), 'pred.txt']
        t0 = time.monotonic()
        with log_f.open('w') as lf:
            p = subprocess.Popen(cmd, cwd=dst, stdout=lf, stderr=lf, env=env)
            last_sz, last_t = -1, time.monotonic()
            rc = None
            while p.poll() is None:
                now = time.monotonic()
                sz = pred_f.stat().st_size if pred_f.exists() else 0
                if sz != last_sz:
                    last_sz, last_t = sz, now
                if now - t0 > 480 or now - last_t > 75:
                    p.kill()
                    p.wait()
                    rc = 124
                    break
                time.sleep(0.5)
            if rc is None:
                rc = p.returncode
        wall_s = round(time.monotonic() - t0, 2)
    else:
        rc = 0
        wall_s = json.loads(score_f.read_text()).get('wall_s', 0.0)

    gt = np.loadtxt(nav / 'groundtruth.txt')
    rows_e = []
    if pred_f.exists() and pred_f.stat().st_size > 0:
        for ln in pred_f.read_text(errors='replace').splitlines():
            parts = ln.split()
            if len(parts) in (9, 10):
                try:
                    vals = [float(x) for x in parts]
                    if all(np.isfinite(vals)):
                        rows_e.append(vals)
                except ValueError:
                    pass
    width = max((len(r) for r in rows_e), default=9)
    rows_e = [r for r in rows_e if len(r) == width]
    e = np.asarray(rows_e, dtype=float) if rows_e else np.empty((0, 9))
    log_txt = log_f.read_text(errors='replace') if log_f.exists() else ''
    maps = log_txt.count('Creation of new map with id')
    resets = log_txt.count('Active map reset recieved') + log_txt.count('Active map reset received')

    ok = np.zeros(len(gt), dtype=bool)
    n_cmp = min(len(gt), len(e))
    if n_cmp > 0:
        ok[:n_cmp] = (e[:n_cmp, 1] == 2)
    tracked_pct = float(100.0 * ok.mean()) if len(gt) else 0.0

    # Longest contiguous tracked span
    spans = [list(g) for v, g in itertools.groupby(range(len(gt)), key=lambda i: ok[i]) if v]
    longest = max((len(s) for s in spans), default=0)

    # Evaluate on tracked poses (require >= 30% tracked & >= 20 poses for valid trajectory; else mark lost)
    route_len = float(done['route_length_m'])
    if ok.sum() >= 20 and tracked_pct >= 20.0:
        est_xyz = e[:n_cmp][ok[:n_cmp], 2:5]
        gt_xyz = gt[ok, 1:4]
        scale, R, t, aligned = umeyama(est_xyz, gt_xyz, sim3=(mode == 'mono'))
        err = np.linalg.norm(aligned - gt_xyz, axis=1)
        ate_rmse = float(np.sqrt(np.mean(err ** 2)))
        ate_max = float(err.max())
        # RPE across tracked spans
        rpe_vals = []
        for sp in spans:
            if len(sp) > 10:
                sp_est = scale * (e[sp, 2:5] @ R.T) + t
                sp_gt = gt[sp, 1:4]
                rv = compute_rpe(sp_est, sp_gt, stride=10)
                if rv is not None:
                    rpe_vals.append(rv)
        rpe_m = float(np.mean(rpe_vals)) if rpe_vals else None
        status = 'ok' if tracked_pct >= 50.0 else 'partial'
        np.savez_compressed(
            dst / 'aligned.npz',
            ok=ok, aligned_xyz=aligned, gt_xyz=gt[:, 1:4],
            scale=scale, R=R, t=t,
        )
    else:
        status = 'lost'
        ate_rmse = ate_max = rpe_m = scale = None

    seg = segment_scores(e, gt, ok, mode == 'mono', corridors) if ok.sum() >= 20 else None
    row = dict(
        mode=mode, loop_closing=bool(loop_closing), status=status, rc=int(rc), wall_s=wall_s,
        n_frames=int(len(gt)), n_tracked=int(ok.sum()),
        tracked_pct=round(tracked_pct, 2), longest_span=int(longest),
        maps=int(maps), resets=int(resets),
        ate_rmse_m=round(ate_rmse, 4) if ate_rmse is not None else None,
        ate_max_m=round(ate_max, 4) if ate_max is not None else None,
        rpe_trans_m=round(rpe_m, 4) if rpe_m is not None else None,
        drift_pct=round(100.0 * ate_rmse / max(route_len, 1e-6), 4) if ate_rmse is not None else None,
        scale=round(float(scale), 4) if scale is not None else None,
        segments=seg,
    )
    score_f.write_text(json.dumps(row, indent=2))
    print(f"ORB_{mode.upper():4s}{'' if loop_closing else '-noLC'} {run_dir.name:14s} status={status:7s} tracked={row['tracked_pct']:5.1f}% "
          f"ATE={row['ate_rmse_m']}m maps={maps} resets={resets} per-map={seg and seg['per_map_ate_rms_m']}m "
          f"corridor-median={seg and seg['corridor_ate_median_m']}m", flush=True)
    return row


def backproject_rgbd_map(run_dir: Path, done: dict, out_npz: Path, stride: int = 12, voxel: float = 0.14):
    """Backproject ORB-SLAM3 RGB-D tracked keyframes + depth into a 3D map (MarsLab Fig. 9 Visual SLAM)."""
    nav = run_dir / 'nav'
    pred_f = nav / 'orb_rgbd' / 'pred.txt'
    al_f = nav / 'orb_rgbd' / 'aligned.npz'
    if not (pred_f.exists() and al_f.exists()):
        return 0
    e = np.loadtxt(pred_f, ndmin=2)
    al = np.load(al_f)
    R_al, t_al = al['R'], al['t']
    frames = json.loads((run_dir / 'frames.json').read_text())
    fx, _, cx, _, fy, cy, _, _, _ = done['camera_K']
    h, w = done['height'], done['width']
    # Subsample pixel grid 4x for fast dense backprojection
    ys, xs = np.mgrid[0:h:4, 0:w:4]
    u_n = (xs - cx) / fx
    v_n = (ys - cy) / fy

    voxels = {}
    for i in range(0, min(len(frames), len(e)), stride):
        if int(e[i, 1]) != 2:
            continue
        tag = frames[i]['tag']
        dp = nav / 'depth' / f'{tag}.png'
        if not dp.exists():
            continue
        dep = np.asarray(Image.open(dp), dtype=np.float32)[::4, ::4] / float(done.get('depth_map_factor', 5000.0))
        ok = (dep > 0.5) & (dep < 16.0)
        if not ok.any():
            continue
        z = dep[ok]
        x = u_n[ok] * z
        y = v_n[ok] * z
        pts_c = np.column_stack([x, y, z])
        # Camera pose from ORB-SLAM3 -> aligned world frame
        R_c = Rot.from_quat(e[i, 5:9]).as_matrix()
        t_c = e[i, 2:5]
        pts_est = pts_c @ R_c.T + t_c
        pts_w = pts_est @ R_al.T + t_al
        # Filter outliers
        good = (pts_w[:, 2] > -5.0) & (pts_w[:, 2] < 20.0)
        pts_w = pts_w[good]
        if len(pts_w) == 0:
            continue
        keys = np.floor(pts_w / voxel).astype(np.int32)
        _, uniq = np.unique(keys, axis=0, return_index=True)
        for idx in uniq:
            k = (int(keys[idx, 0]), int(keys[idx, 1]), int(keys[idx, 2]))
            if k not in voxels:
                voxels[k] = pts_w[idx]
    pts_out = np.asarray(list(voxels.values()), dtype=np.float32) if voxels else np.empty((0, 3), dtype=np.float32)
    np.savez_compressed(out_npz, xyz=pts_out)
    print(f"RGBD_MAP {run_dir.name}: {len(pts_out)} voxel points -> {out_npz}", flush=True)
    return len(pts_out)


def read_pcd_xyz(pcd_path: Path) -> np.ndarray:
    """Read binary PCD v0.7 written by maps/live_slam.py."""
    if not pcd_path.exists():
        return np.empty((0, 3), dtype=np.float32)
    with pcd_path.open('rb') as f:
        while True:
            line = f.readline().decode('ascii', errors='ignore').strip()
            if line.startswith('DATA '):
                break
        raw = np.frombuffer(f.read(), dtype=np.float32)
    if len(raw) % 4 != 0:
        raw = raw[: (len(raw) // 4) * 4]
    return raw.reshape(-1, 4)[:, :3]


def frame_corridors(run_dir: Path) -> np.ndarray | None:
    f = run_dir / 'frames.json'
    if not f.exists():
        return None
    fr = json.loads(f.read_text())
    key = 'corridor' if 'corridor' in fr[0] else 'true_row'
    return np.asarray([x.get(key, -1) for x in fr], dtype=np.int32)


def orb_study(run_dirs: list[Path], out_json: Path, force: bool = False) -> dict:
    """ORB-SLAM3 mono + RGB-D, loop closing on and off, scored globally, per Atlas map and per corridor."""
    res = {}
    for d in run_dirs:
        done = json.loads((d / 'done.json').read_text())
        corr = frame_corridors(d)
        res[d.name] = dict(route_length_m=done['route_length_m'], depth_map_factor=done.get('depth_map_factor', 5000.0),
                           **{f"{mode}{'' if lc else '_nolc'}": run_orbslam3(d, mode, done, force=force, loop_closing=lc, corridors=corr)
                              for mode in ('mono', 'rgbd') for lc in (True, False)})
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(dict(meta=dict(note='synthetic, uncalibrated; ORB-SLAM3 online per-frame poses'), runs=res), indent=1))
    print('ORB_STUDY_DONE', out_json, flush=True)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('slam_root', type=Path)
    ap.add_argument('out_dir', type=Path)
    ap.add_argument('--maps', nargs='+', default=['sand', 'agri', 'europe'])
    ap.add_argument('--force', action='store_true')
    ap.add_argument('--force-kiss', action='store_true')
    ap.add_argument('--orb-only', nargs='+', type=Path, metavar='RUN_DIR',
                    help='only run the ORB-SLAM3 per-map / per-corridor / loop-closing-off study on these run dirs')
    args = ap.parse_args()
    if args.orb_only:
        orb_study(args.orb_only, args.out_dir / 'orb_segments.json', force=args.force)
        return

    args.out_dir.mkdir(parents=True, exist_ok=True)
    summary = {'meta': {'synthetic_disclaimer': 'Synthetic Isaac Sim 5.1 benchmark (dev seed 100).'}, 'maps': {}}

    for m in args.maps:
        clean_dir = args.slam_root / f'{m}_clean'
        dust_dir = args.slam_root / f'{m}_dust'
        if not (clean_dir / 'done.json').exists():
            print(f"SKIP {m}: missing {clean_dir / 'done.json'}")
            continue
        done_clean = json.loads((clean_dir / 'done.json').read_text())
        route_len = float(done_clean['route_length_m'])
        ref_tum = np.loadtxt(clean_dir / 'reference.tum')
        odom_tum = np.loadtxt(clean_dir / 'odom.tum')
        lio_tum = np.loadtxt(clean_dir / 'fastlio.tum') if (clean_dir / 'fastlio.tum').exists() else np.empty((0, 8))

        # 1. Wheel + Gyro Odom
        odom_res, odom_al, _ = score_trajectory(odom_tum[:, 0], odom_tum[:, 1:4], ref_tum, route_len, sim3=False)

        # 2. FAST-LIO2 (Live ROS 2)
        lio_res, lio_al, lio_tf = score_trajectory(lio_tum[:, 0], lio_tum[:, 1:4], ref_tum, route_len, sim3=False)
        lio_pcd_pts = read_pcd_xyz(clean_dir / 'fastlio_map.pcd')

        # 3. KISS-ICP (2 Hz stride -> rpe_stride=2 corresponds to 1.0 s)
        kiss_path = run_kiss_icp(clean_dir, force=(args.force or args.force_kiss))
        kiss_tum = np.loadtxt(kiss_path)
        kiss_res, kiss_al, _ = score_trajectory(kiss_tum[:, 0], kiss_tum[:, 1:4], ref_tum, route_len, sim3=False, rpe_stride=2)

        # 4. ORB-SLAM3 Mono & RGB-D (low dust)
        orb_mono_clean = run_orbslam3(clean_dir, 'mono', done_clean, force=args.force)
        orb_rgbd_clean = run_orbslam3(clean_dir, 'rgbd', done_clean, force=args.force)

        # Backproject Visual SLAM 3D map (clean RGB-D)
        rgbd_map_pts = backproject_rgbd_map(clean_dir, done_clean, args.out_dir / f'{m}_rgbd_map.npz')

        # 5. ORB-SLAM3 Mono & RGB-D (high dust)
        if (dust_dir / 'done.json').exists():
            done_dust = json.loads((dust_dir / 'done.json').read_text())
            orb_mono_dust = run_orbslam3(dust_dir, 'mono', done_dust, force=args.force)
            orb_rgbd_dust = run_orbslam3(dust_dir, 'rgbd', done_dust, force=args.force)
        else:
            orb_mono_dust = orb_rgbd_dust = None

        # Save world-frame trajectories for plotting (in initial-IMU frame & camera world frame)
        frames = json.loads((clean_dir / 'frames.json').read_text())
        gt_world_xy = np.asarray([f['xy'] for f in frames], dtype=np.float32)
        corridors = np.asarray([f['corridor'] for f in frames], dtype=np.int32)

        # Also save aligned FAST-LIO2 point cloud in reference frame
        if lio_tf is not None and len(lio_pcd_pts) > 0:
            _, R_l, t_l = lio_tf
            lio_pcd_al = (lio_pcd_pts @ R_l.T + t_l).astype(np.float32)
        else:
            lio_pcd_al = lio_pcd_pts.astype(np.float32)

        np.savez_compressed(
            args.out_dir / f'{m}_trajs.npz',
            ref_xyz=ref_tum[:, 1:4].astype(np.float32),
            odom_xyz=odom_al.astype(np.float32) if odom_al is not None else np.empty((0, 3), np.float32),
            kiss_xyz=kiss_al.astype(np.float32) if kiss_al is not None else np.empty((0, 3), np.float32),
            lio_xyz=lio_al.astype(np.float32) if lio_al is not None else np.empty((0, 3), np.float32),
            lio_map_xyz=lio_pcd_al,
            gt_world_xy=gt_world_xy,
            corridors=corridors,
        )

        summary['maps'][m] = dict(
            route_length_m=route_len,
            rgb_frames=done_clean['rgb_frames'],
            lidar_scans=done_clean['lidar_scans'],
            lidar_points_total=done_clean['lidar_points_total'],
            fastlio_map_points=int(len(lio_pcd_pts)),
            rgbd_map_points=int(rgbd_map_pts),
            odom=odom_res,
            kiss_icp=kiss_res,
            fast_lio2=lio_res,
            orb_mono_clean=orb_mono_clean,
            orb_mono_dust=orb_mono_dust,
            orb_rgbd_clean=orb_rgbd_clean,
            orb_rgbd_dust=orb_rgbd_dust,
        )
        print(f"=== {m.upper()} SUMMARY ===", flush=True)
        print(f"  FAST-LIO2: {lio_res['ate_rmse_m']} m ({lio_res['drift_pct']}%) | KISS-ICP: {kiss_res['ate_rmse_m']} m ({kiss_res['drift_pct']}%) | Odom: {odom_res['ate_rmse_m']} m", flush=True)

    out_json = args.out_dir / 'slam_benchmark.json'
    out_json.write_text(json.dumps(summary, indent=2))
    print('SLAM_BENCHMARK_DONE', out_json, flush=True)


if __name__ == '__main__':
    main()
