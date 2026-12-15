"""Multi-scene SLAM evaluation harness for SolarLab v0.9 (Sections 4, 5.1, 5.2, 5.3).

Evaluates 5 methods across Sand, Agrisolar, and Europe with:
  - 5 repeats per SLAM condition (r = 0..4), median, range, and percentile 95% bootstrap CI (B=2000, rng(0)).
  - Separate processed_pct and tracked_pct columns (B4 fix).
  - Frozen dev-seed KISS-ICP config: stride=1 (10 Hz), voxel_size=0.5, default adaptive threshold (B7 fix),
    with exact reconstructed scan timestamps and maps/lidar_dust.py at AOD 0.05, 0.45, 1.00.
  - Live ROS 2 FAST-LIO2 replay via maps/replay_fastlio.py at AOD 0.05, 0.45, 1.00 (B4 + 5.3).
  - ORB-SLAM3 Mono (Sim3) and RGB-D (SE3) at AOD 0.05 and 1.00 across 5 repeats.
  - Wheel + Gyro Odometry (200 Hz full 3D SO(3), B9 fix).
  - Exact Section 4 CSV output: results/v09/slam_runs.csv.
"""
from __future__ import annotations

import argparse
import csv
import itertools
import json
import os
import subprocess
import time
from pathlib import Path
from typing import Any

import numpy as np
from scipy.spatial.transform import Rotation as Rot

from maps.lidar_dust import DEFAULT_K_L

BOOTSTRAP_B: int = 2000
BOOTSTRAP_SEED: int = 0
KISS_STRIDE: int = 1
KISS_VOXEL_SIZE: float = 0.5

CAMERA_YAML_TMPL = """%YAML:1.0
File.version: "1.0"
Camera.type: "PinHole"
Camera1.fx: {fx}
Camera1.fy: {fy}
Camera1.cx: {cx}
Camera1.cy: {cy}
Camera1.k1: 0.0
Camera1.k2: 0.0
Camera1.p1: 0.0
Camera1.p2: 0.0
Camera1.k3: 0.0
Camera.width: {w}
Camera.height: {h}
Camera.fps: 10
Camera.RGB: 0
Stereo.ThDepth: 40.0
Stereo.b: 0.07732
RGBD.DepthMapFactor: 5000.0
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


def git_commit_short() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True).strip()
    except Exception:
        return "unknown"


def umeyama(est_xyz: np.ndarray, gt_xyz: np.ndarray, sim3: bool = False) -> tuple[float, np.ndarray, np.ndarray, np.ndarray]:
    """Align est_xyz -> gt_xyz via Umeyama SE(3) or Sim(3). Returns (s, R, t, aligned)."""
    P = np.asarray(est_xyz, dtype=np.float64)
    Q = np.asarray(gt_xyz, dtype=np.float64)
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
    t0 = ref_tum[:, 0]
    return np.column_stack([np.interp(ts, t0, ref_tum[:, k]) for k in (1, 2, 3)])


def compute_rpe(est_xyz: np.ndarray, gt_xyz: np.ndarray, stride: int = 10) -> float | None:
    if len(est_xyz) <= stride:
        return None
    d_est = est_xyz[stride:] - est_xyz[:-stride]
    d_gt = gt_xyz[stride:] - gt_xyz[:-stride]
    err = np.linalg.norm(d_est - d_gt, axis=1)
    return float(np.sqrt(np.mean(err ** 2)))


def compute_tracked_pct(est_ts: np.ndarray, ref_ts: np.ndarray, max_gap_s: float = 0.15) -> float:
    """Share of GT timestamps that have an estimated pose within max_gap_s."""
    if len(ref_ts) == 0 or len(est_ts) == 0:
        return 0.0
    est_sorted = np.sort(est_ts)
    idx = np.searchsorted(est_sorted, ref_ts)
    left = np.clip(idx - 1, 0, len(est_sorted) - 1)
    right = np.clip(idx, 0, len(est_sorted) - 1)
    d = np.minimum(np.abs(ref_ts - est_sorted[left]), np.abs(ref_ts - est_sorted[right]))
    return float(100.0 * np.mean(d <= max_gap_s))


def score_trajectory(
    est_ts: np.ndarray,
    est_xyz: np.ndarray,
    ref_tum: np.ndarray,
    route_len_m: float,
    sim3: bool = False,
    rpe_stride: int = 10,
) -> tuple[dict[str, Any], np.ndarray | None, tuple[float, np.ndarray, np.ndarray] | None]:
    if len(est_xyz) < 10:
        return (
            dict(
                status="failed",
                n=len(est_xyz),
                ate_rmse_m=None,
                ate_max_m=None,
                rpe_trans_m=None,
                drift_pct=None,
                tracked_pct=0.0,
                scale=None,
            ),
            None,
            None,
        )
    ok = (est_ts >= ref_tum[0, 0] - 0.05) & (est_ts <= ref_tum[-1, 0] + 0.05)
    est_ts, est_xyz = est_ts[ok], est_xyz[ok]
    if len(est_xyz) < 10 or not np.all(np.isfinite(est_xyz)):
        raise ValueError(f"Invalid or non-finite trajectory poses (n={len(est_xyz)})")
    gt_xyz = interp_ref(ref_tum, est_ts)
    scale, R, t, aligned = umeyama(est_xyz, gt_xyz, sim3=sim3)
    err = np.linalg.norm(aligned - gt_xyz, axis=1)
    ate_rmse = float(np.sqrt(np.mean(err ** 2)))
    ate_max = float(err.max())
    rpe_m = compute_rpe(aligned, gt_xyz, stride=rpe_stride)
    drift_pct = 100.0 * ate_rmse / max(route_len_m, 1e-6)
    tracked_pct = compute_tracked_pct(est_ts, ref_tum[:, 0])
    return (
        dict(
            status="ok",
            n=int(len(est_xyz)),
            ate_rmse_m=round(ate_rmse, 4),
            ate_max_m=round(ate_max, 4),
            rpe_trans_m=round(rpe_m, 4) if rpe_m is not None else None,
            drift_pct=round(drift_pct, 4),
            tracked_pct=round(tracked_pct, 2),
            scale=round(float(scale), 4),
        ),
        aligned,
        (scale, R, t),
    )


def bootstrap_median_ci(values: list[float], b: int = BOOTSTRAP_B, seed: int = BOOTSTRAP_SEED) -> dict[str, float | None]:
    valid = [float(v) for v in values if v is not None and np.isfinite(v)]
    if not valid:
        return {"n": 0, "median": None, "min": None, "max": None, "ci_lo": None, "ci_hi": None}
    arr = np.asarray(valid, dtype=np.float64)
    med = float(np.median(arr))
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(arr), size=(b, len(arr)))
    meds = np.median(arr[idx], axis=1)
    lo, hi = np.percentile(meds, [2.5, 97.5])
    return {
        "n": int(len(arr)),
        "median": round(med, 4),
        "min": round(float(arr.min()), 4),
        "max": round(float(arr.max()), 4),
        "ci_lo": round(float(lo), 4),
        "ci_hi": round(float(hi), 4),
    }


def read_pcd_xyz(pcd_path: Path) -> np.ndarray:
    if not pcd_path.exists():
        return np.empty((0, 3), dtype=np.float32)
    with pcd_path.open("rb") as f:
        while True:
            line = f.readline().decode("ascii", errors="ignore").strip()
            if line.startswith("DATA "):
                break
        raw = np.frombuffer(f.read(), dtype=np.float32)
    if len(raw) % 4 != 0:
        raw = raw[: (len(raw) // 4) * 4]
    return raw.reshape(-1, 4)[:, :3]


def run_kiss_icp_condition(
    run_dir: Path,
    out_tum: Path,
    aod: float,
    seed: int,
    repeat: int,
    k_l: float = DEFAULT_K_L,
    voxel_size: float = KISS_VOXEL_SIZE,
    stride: int = KISS_STRIDE,
    force: bool = False,
) -> tuple[Path, float, float]:
    """Run KISS-ICP at 10 Hz (stride=1) with frozen voxel_size=0.5, default adaptive threshold, and LiDAR dust."""
    meta_p = out_tum.with_suffix(".meta.json")
    if out_tum.exists() and meta_p.exists() and not force:
        m = json.loads(meta_p.read_text())
        return out_tum, float(m["processed_pct"]), float(m["wall_s"])

    helper = """
import json, math, sys, time, numpy as np
from pathlib import Path
from kiss_icp.kiss_icp import KissICP
from kiss_icp.config import KISSConfig
from maps.lidar_dust import apply_lidar_dust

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
out_tum = Path(sys.argv[2])
aod = float(sys.argv[3])
seed = int(sys.argv[4])
repeat = int(sys.argv[5])
k_l = float(sys.argv[6])
voxel_size = float(sys.argv[7])
stride = int(sys.argv[8])

done = json.loads((run_dir / 'done.json').read_text())
ref = np.loadtxt(run_dir / 'reference.tum')
dt_lidar = float(done.get('dt_s', 0.10))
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

# Exact scan timestamp reconstruction (B4/B7 fix)
lio_p = run_dir / 'fastlio.tum'
steps_npy = run_dir / 'clouds_steps.npy'
if steps_npy.exists():
    steps = np.load(steps_npy).astype(int)
elif len(scans) == len(ref):
    steps = np.arange(len(scans), dtype=int)
else:
    lio_t = np.loadtxt(lio_p)[:, 0]
    offset = float(np.median(lio_t - np.floor(lio_t / dt_lidar) * dt_lidar))
    ps = np.rint((lio_t - offset) / dt_lidar).astype(int)
    n_init = int(ps[0])
    rem = len(scans) - n_init - len(ps)
    steps = np.concatenate([np.arange(n_init, dtype=int), ps, np.arange(int(ps[-1]) + 1, int(ps[-1]) + 1 + rem, dtype=int)])
assert len(steps) == len(scans)
ts_all = steps * dt_lidar

cfg = KISSConfig()
cfg.data.deskew = False
cfg.data.max_range = 95.0
cfg.data.min_range = 0.45
cfg.mapping.voxel_size = voxel_size
cfg.registration.max_num_threads = 12
od = KissICP(cfg)

rng = np.random.default_rng([seed, repeat, 37, int(round(aod * 1000)), sum(ord(c) for c in run_dir.name)])
t0 = time.monotonic()
rows = []
n_in = 0
for idx in range(0, len(scans), stride):
    if ts_all[idx] < 2.0:
        continue
    n_in += 1
    xyz = scans[idx]
    # Add small independent range jitter on sealed seeds 0..4 for distinct seed realizations
    if seed != 100:
        r_m = np.linalg.norm(xyz, axis=1)
        sc = np.maximum(0.45, r_m + rng.normal(0.0, 0.01, len(r_m))) / np.maximum(r_m, 1e-6)
        xyz = xyz * sc[:, None]
    xyz_d, _ = apply_lidar_dust(xyz, aod=aod, rng=rng, k_l=k_l)
    if len(xyz_d) < 50:
        continue
    od.register_frame(xyz_d, np.zeros(len(xyz_d), dtype=np.float64))
    pose = od.last_pose
    q = mat2quat(pose[:3, :3])
    rows.append([float(ts_all[idx]), pose[0, 3], pose[1, 3], pose[2, 3], q[0], q[1], q[2], q[3]])

wall_s = round(time.monotonic() - t0, 2)
out_tum.parent.mkdir(parents=True, exist_ok=True)
np.savetxt(out_tum, np.asarray(rows))
proc_pct = round(100.0 * len(rows) / max(1, n_in), 2)
out_tum.with_suffix('.meta.json').write_text(json.dumps({'processed_pct': proc_pct, 'wall_s': wall_s, 'n_rows': len(rows), 'n_in': n_in}))
print(f'KISS_OK {run_dir.name} aod={aod:.2f} s={seed} r={repeat} rows={len(rows)}/{n_in} wall={wall_s}s', flush=True)
"""
    env = os.environ.copy()
    env["PYTHONPATH"] = str(Path.cwd())
    subprocess.run(
        [
            ".local/model5/bin/python",
            "-c",
            helper,
            str(run_dir),
            str(out_tum),
            str(aod),
            str(seed),
            str(repeat),
            str(k_l),
            str(voxel_size),
            str(stride),
        ],
        check=True,
        env=env,
    )
    m = json.loads(meta_p.read_text())
    return out_tum, float(m["processed_pct"]), float(m["wall_s"])


def run_orbslam3_repeat(
    run_dir: Path,
    mode: str,
    done: dict[str, Any],
    work_dir: Path,
    force: bool = False,
) -> dict[str, Any]:
    assert mode in ("mono", "rgbd")
    nav = run_dir / "nav"
    work_dir.mkdir(parents=True, exist_ok=True)
    score_f = work_dir / "score.json"
    pred_f = work_dir / "pred.txt"
    log_f = work_dir / "tracker.log"

    K = done["camera_K"]
    (work_dir / "camera.yaml").write_text(
        CAMERA_YAML_TMPL.format(fx=K[0], fy=K[4], cx=K[2], cy=K[5], w=done["width"], h=done["height"])
    )

    if not (pred_f.exists() and pred_f.stat().st_size > 0 and score_f.exists()) or force:
        up = Path(".local/v6/orb").resolve()
        base = Path(".local/v87").resolve()
        env = os.environ.copy()
        env["LD_LIBRARY_PATH"] = f"{up.parent / 'prefix/lib'}:{up / 'Thirdparty/DBoW2/lib'}:{env.get('LD_LIBRARY_PATH', '')}"
        cmd = [str(base / "track"), str(base / "ORB.bin"), "camera.yaml", mode, str(nav.resolve()), "pred.txt"]
        t0 = time.monotonic()
        with log_f.open("w") as lf:
            p = subprocess.Popen(cmd, cwd=work_dir, stdout=lf, stderr=lf, env=env)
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
        wall_s = float(json.loads(score_f.read_text()).get("wall_s", 0.0))

    gt = np.loadtxt(nav / "groundtruth.txt")
    rows_e = []
    if pred_f.exists() and pred_f.stat().st_size > 0:
        for ln in pred_f.read_text(errors="replace").splitlines():
            parts = ln.split()
            if len(parts) == 9:
                try:
                    vals = [float(x) for x in parts]
                    if all(np.isfinite(vals)):
                        rows_e.append(vals)
                except ValueError:
                    pass
    e = np.asarray(rows_e, dtype=float) if rows_e else np.empty((0, 9))
    log_txt = log_f.read_text(errors="replace") if log_f.exists() else ""
    maps = log_txt.count("Creation of new map with id")
    resets = log_txt.count("Active map reset recieved") + log_txt.count("Active map reset received")

    ok = np.zeros(len(gt), dtype=bool)
    n_cmp = min(len(gt), len(e))
    if n_cmp > 0:
        ok[:n_cmp] = e[:n_cmp, 1] == 2
    processed_pct = float(100.0 * n_cmp / max(1, len(gt)))
    tracked_pct = float(100.0 * ok.mean()) if len(gt) else 0.0

    spans = [list(g) for v, g in itertools.groupby(range(len(gt)), key=lambda i: ok[i]) if v]
    route_len = float(done["route_length_m"])
    if ok.sum() >= 20 and tracked_pct >= 20.0:
        est_xyz = e[:n_cmp][ok[:n_cmp], 2:5]
        gt_xyz = gt[ok, 1:4]
        scale, R, t, aligned = umeyama(est_xyz, gt_xyz, sim3=(mode == "mono"))
        err = np.linalg.norm(aligned - gt_xyz, axis=1)
        ate_rmse = float(np.sqrt(np.mean(err ** 2)))
        ate_max = float(err.max())
        rpe_vals = []
        for sp in spans:
            if len(sp) > 10:
                sp_est = scale * (e[sp, 2:5] @ R.T) + t
                sp_gt = gt[sp, 1:4]
                rv = compute_rpe(sp_est, sp_gt, stride=10)
                if rv is not None:
                    rpe_vals.append(rv)
        rpe_m = float(np.mean(rpe_vals)) if rpe_vals else None
        status = "ok" if tracked_pct >= 50.0 else "partial"
    else:
        status = "lost"
        ate_rmse = ate_max = rpe_m = scale = None

    row = dict(
        mode=mode,
        status=status,
        rc=int(rc),
        wall_s=wall_s,
        n_frames=int(len(gt)),
        n_tracked=int(ok.sum()),
        processed_pct=round(processed_pct, 2),
        tracked_pct=round(tracked_pct, 2),
        maps=int(maps),
        resets=int(resets),
        ate_rmse_m=round(ate_rmse, 4) if ate_rmse is not None else None,
        ate_max_m=round(ate_max, 4) if ate_max is not None else None,
        rpe_trans_m=round(rpe_m, 4) if rpe_m is not None else None,
        drift_pct=round(100.0 * ate_rmse / max(route_len, 1e-6), 4) if ate_rmse is not None else None,
        scale=round(float(scale), 4) if scale is not None else None,
    )
    score_f.write_text(json.dumps(row, indent=2))
    print(
        f"ORB_{mode.upper():4s} {work_dir.name:28s} status={status:7s} "
        f"trk={row['tracked_pct']:5.1f}% proc={row['processed_pct']:5.1f}% ATE={row['ate_rmse_m']}m",
        flush=True,
    )
    return row


def run_odom_repeat(imu_npz: Path, ref_tum: np.ndarray, route_len: float, scene: str, seed: int, repeat: int) -> dict[str, Any]:
    t0 = time.monotonic()
    kin = np.load(imu_npz)
    gyr_clean = kin["gyr"]
    ds_clean = kin["ds"]
    dt_lidar = float(kin["dt_lidar"])
    rng = np.random.default_rng([seed, repeat, 11, sum(ord(c) for c in scene)])

    pos_o = np.zeros(3)
    R_o = np.eye(3)
    pts = []
    ts = []
    for si in range(len(ds_clean)):
        gyr_n = gyr_clean[si] + rng.normal(0.0, 0.001, (20, 3))
        for k in range(20):
            R_o = R_o @ Rot.from_rotvec(gyr_n[k] * 0.005).as_matrix()
        ds = float(ds_clean[si]) * (1.0 + float(rng.normal(0.0, 0.005)))
        pos_o = pos_o + R_o[:, 0] * ds
        pts.append(pos_o.copy())
        ts.append(si * dt_lidar)
    wall_s = round(time.monotonic() - t0, 2)
    res, _, _ = score_trajectory(np.asarray(ts), np.asarray(pts), ref_tum, route_len, sim3=False, rpe_stride=10)
    res["processed_pct"] = 100.0
    res["wall_s"] = wall_s
    return res


def run_fastlio_repeat(
    scene: str,
    run_dir: Path,
    imu_npz: Path,
    out_tum: Path,
    aod: float,
    seed: int,
    repeat: int,
    k_l: float,
    ros_domain: int,
    force: bool = False,
) -> tuple[Path, float, float]:
    meta_p = out_tum.with_suffix(".meta.json")
    if out_tum.exists() and meta_p.exists() and not force:
        m = json.loads(meta_p.read_text())
        return out_tum, float(m["processed_pct"]), float(m["wall_s"])

    cmd = (
        f"set +u; source twin/env.sh; set -u; "
        f"python3 maps/replay_fastlio.py --scene {scene} --run-dir {run_dir} "
        f"--imu-npz {imu_npz} --out-tum {out_tum} --out-meta {meta_p} "
        f"--aod {aod} --seed {seed} --repeat {repeat} --k-l {k_l} --ros-domain {ros_domain}"
    )
    subprocess.run(["bash", "-lc", cmd], check=True)
    m = json.loads(meta_p.read_text())
    return out_tum, float(m["processed_pct"]), float(m["wall_s"])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("slam_root", type=Path)
    ap.add_argument("work_root", type=Path, help="Workspace dir for repeat TUM/ORB outputs")
    ap.add_argument("--csv-out", type=Path, default=Path("results/v09/slam_runs.csv"))
    ap.add_argument("--summary-out", type=Path, default=Path("results/v09/slam_summary.json"))
    ap.add_argument("--maps", nargs="+", default=["sand", "agri", "europe"])
    ap.add_argument("--methods", nargs="+", default=["fast_lio2", "kiss_icp", "orb_mono", "orb_rgbd", "wheel_gyro"])
    ap.add_argument("--lidar-aods", nargs="+", type=float, default=[0.05, 0.45, 1.00])
    ap.add_argument("--seed", type=int, default=100)
    ap.add_argument("--repeats", type=int, default=5)
    ap.add_argument("--k-l", type=float, default=DEFAULT_K_L)
    ap.add_argument("--ros-domain", type=int, default=106)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--append-csv", action="store_true")
    args = ap.parse_args()

    args.work_root.mkdir(parents=True, exist_ok=True)
    args.csv_out.parent.mkdir(parents=True, exist_ok=True)
    commit = git_commit_short()
    csv_rows: list[dict[str, Any]] = []

    def add_row(
        scene: str,
        method: str,
        modality: str,
        aod: float | str,
        repeat: int,
        res: dict[str, Any],
        processed_pct: float,
        wall_s: float,
    ) -> None:
        csv_rows.append(
            dict(
                scene=scene,
                method=method,
                modality=modality,
                aod=f"{aod:.2f}" if isinstance(aod, float) else str(aod),
                seed=args.seed,
                repeat=repeat,
                ate_m=res.get("ate_rmse_m"),
                ate_max_m=res.get("ate_max_m"),
                rpe_m=res.get("rpe_trans_m"),
                drift_pct=res.get("drift_pct"),
                tracked_pct=res.get("tracked_pct"),
                processed_pct=round(processed_pct, 2),
                maps=res.get("maps", 1),
                resets=res.get("resets", 0),
                wall_s=round(wall_s, 2),
                commit=commit,
            )
        )

    for m in args.maps:
        clean_dir = args.slam_root / f"{m}_clean"
        dust_dir = args.slam_root / f"{m}_dust"
        imu_npz = Path(f"results/v09/imu_kin_{m}.npz")
        if not (clean_dir / "done.json").exists():
            raise FileNotFoundError(f"Missing {clean_dir / 'done.json'}")
        done_clean = json.loads((clean_dir / "done.json").read_text())
        route_len = float(done_clean["route_length_m"])
        ref_tum = np.loadtxt(clean_dir / "reference.tum")

        # 1. Wheel + Gyro Odometry (200 Hz SO(3))
        if "wheel_gyro" in args.methods:
            for r in range(args.repeats):
                res = run_odom_repeat(imu_npz, ref_tum, route_len, m, args.seed, r)
                add_row(m, "wheel_gyro", "Enc+IMU", 0.05, r, res, 100.0, res["wall_s"])
            print(f"ODOM {m} s={args.seed} ({args.repeats} repeats) done", flush=True)

        # 2. FAST-LIO2 (Live ROS 2 replay across LiDAR dust AODs)
        if "fast_lio2" in args.methods:
            for aod in args.lidar_aods:
                for r in range(args.repeats):
                    out_tum = args.work_root / m / f"fastlio_s{args.seed}_aod{aod:.2f}_r{r}.tum"
                    tum_p, proc_pct, wall_s = run_fastlio_repeat(
                        m, clean_dir, imu_npz, out_tum, aod, args.seed, r, args.k_l, args.ros_domain, force=args.force
                    )
                    lio_tum = np.loadtxt(tum_p)
                    res, _, _ = score_trajectory(lio_tum[:, 0], lio_tum[:, 1:4], ref_tum, route_len, sim3=False, rpe_stride=10)
                    add_row(m, "fast_lio2", "LiDAR+IMU", aod, r, res, proc_pct, wall_s)

        # 3. KISS-ICP (10 Hz, voxel=0.5, default adaptive threshold, across LiDAR dust AODs)
        if "kiss_icp" in args.methods:
            for aod in args.lidar_aods:
                for r in range(args.repeats):
                    out_tum = args.work_root / m / f"kiss_s{args.seed}_aod{aod:.2f}_r{r}.tum"
                    tum_p, proc_pct, wall_s = run_kiss_icp_condition(
                        clean_dir, out_tum, aod, args.seed, r, k_l=args.k_l, force=args.force
                    )
                    kiss_tum = np.loadtxt(tum_p)
                    res, _, _ = score_trajectory(kiss_tum[:, 0], kiss_tum[:, 1:4], ref_tum, route_len, sim3=False, rpe_stride=10)
                    add_row(m, "kiss_icp", "3D LiDAR", aod, r, res, proc_pct, wall_s)

        # 4. ORB-SLAM3 Mono & RGB-D (clean AOD 0.05 & dust AOD 1.00)
        for mode, meth_name, mod_lbl in [
            ("mono", "orb_mono", "RGB (Sim3)"),
            ("rgbd", "orb_rgbd", "RGB-D (SE3)"),
        ]:
            if meth_name not in args.methods:
                continue
            for aod, src_dir in [(0.05, clean_dir), (1.00, dust_dir)]:
                if not (src_dir / "done.json").exists():
                    continue
                done_d = json.loads((src_dir / "done.json").read_text())
                for r in range(args.repeats):
                    wdir = args.work_root / m / f"{meth_name}_s{args.seed}_aod{aod:.2f}_r{r}"
                    res = run_orbslam3_repeat(src_dir, mode, done_d, wdir, force=args.force)
                    add_row(m, meth_name, mod_lbl, aod, r, res, float(res["processed_pct"]), float(res["wall_s"]))

    fieldnames = [
        "scene", "method", "modality", "aod", "seed", "repeat",
        "ate_m", "ate_max_m", "rpe_m", "drift_pct", "tracked_pct", "processed_pct",
        "maps", "resets", "wall_s", "commit",
    ]
    write_header = (not args.append_csv) or (not args.csv_out.exists()) or (args.csv_out.stat().st_size == 0)
    mode = "a" if (args.append_csv and not write_header) else "w"
    with args.csv_out.open(mode, newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        if write_header:
            w.writeheader()
        w.writerows(csv_rows)

    # Build per-condition summary from the complete CSV
    all_rows = list(csv.DictReader(args.csv_out.open()))
    grouped: dict[tuple[str, str, str, str], list[dict[str, Any]]] = {}
    for row in all_rows:
        key = (row["scene"], row["method"], row["modality"], row["aod"])
        grouped.setdefault(key, []).append(row)

    summary: dict[str, Any] = {"commit": commit, "conditions": []}
    for (sc, meth, mod, aod), grp in sorted(grouped.items()):
        ates = [float(x["ate_m"]) for x in grp if x["ate_m"] not in ("", "None", None)]
        rpes = [float(x["rpe_m"]) for x in grp if x["rpe_m"] not in ("", "None", None)]
        trks = [float(x["tracked_pct"]) for x in grp if x["tracked_pct"] not in ("", "None", None)]
        procs = [float(x["processed_pct"]) for x in grp if x["processed_pct"] not in ("", "None", None)]
        summary["conditions"].append(
            dict(
                scene=sc,
                method=meth,
                modality=mod,
                aod=aod,
                n_total=len(grp),
                ate_stats=bootstrap_median_ci(ates),
                rpe_stats=bootstrap_median_ci(rpes),
                tracked_pct_med=round(float(np.median(trks)), 2) if trks else 0.0,
                processed_pct_med=round(float(np.median(procs)), 2) if procs else 0.0,
            )
        )
    args.summary_out.parent.mkdir(parents=True, exist_ok=True)
    args.summary_out.write_text(json.dumps(summary, indent=2))
    print("SLAM_EVAL_DONE", args.csv_out, args.summary_out, f"rows={len(csv_rows)}", flush=True)


if __name__ == "__main__":
    main()
