"""Sanity-check the SolarLab ORB-SLAM3 pipeline on one public TUM RGB-D sequence.

Uses the same tracker binary, ORB settings (camera.yaml template) and scoring (run_orbslam3) as
maps/paper_eval_slam.py. Only the camera intrinsics/distortion, frame rate and depth factor are the dataset's.

  PYTHONPATH=. .local/v8/bin/python maps/orb_public_check.py ~/datasets/public_slam_check/tum_fr1_xyz/rgbd_dataset_freiburg1_xyz runs/orb_study/tum_fr1_xyz
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from maps.paper_eval_slam import run_orbslam3

# TUM fr1 (Freiburg 1) calibration from the dataset's documentation
FR1 = dict(K=[517.3, 0.0, 318.6, 0.0, 516.5, 255.3, 0.0, 0.0, 1.0],
           dist=dict(k1=0.2624, k2=-0.9531, p1=-0.0054, p2=0.0026, k3=1.1633))


def read_list(p: Path):
    rows = [ln.split() for ln in p.read_text().splitlines() if ln and not ln.startswith('#')]
    return np.array([float(r[0]) for r in rows]), [r[1:] for r in rows]


def build(seq: Path, out: Path, max_dt: float = 0.02) -> dict:
    out.mkdir(parents=True, exist_ok=False)
    nav = out / 'nav'
    (nav / 'depth').mkdir(parents=True)
    (nav / 'rgb').mkdir()
    t_rgb, f_rgb = read_list(seq / 'rgb.txt')
    t_dep, f_dep = read_list(seq / 'depth.txt')
    t_gt, gt = read_list(seq / 'groundtruth.txt')
    gt = np.array(gt, float)
    rgb_lines, gt_lines, xyz = [], [], []
    for t, f in zip(t_rgb, f_rgb):
        j = int(np.abs(t_dep - t).argmin())
        if abs(t_dep[j] - t) > max_dt or not (t_gt[0] <= t <= t_gt[-1]):
            continue
        stamp = f'{t:.6f}'
        (nav / 'rgb' / f'{stamp}.png').symlink_to((seq / f[0]).resolve())
        rgb_lines.append(f'{stamp} rgb/{stamp}.png\n')
        (nav / 'depth' / f'{stamp}.png').symlink_to((seq / f_dep[j][0]).resolve())
        p = [np.interp(t, t_gt, gt[:, k]) for k in range(7)]
        gt_lines.append(f'{stamp} ' + ' '.join(f'{v:.6f}' for v in p) + '\n')
        xyz.append(p[:3])
    (nav / 'rgb.txt').write_text(''.join(rgb_lines))
    (nav / 'groundtruth.txt').write_text(''.join(gt_lines))
    xyz = np.array(xyz)
    done = dict(dataset=seq.name, camera_K=FR1['K'], width=640, height=480, depth_map_factor=5000.0,
                route_length_m=float(np.linalg.norm(np.diff(xyz, axis=0), axis=1).sum()), rgb_frames=len(rgb_lines))
    (out / 'done.json').write_text(json.dumps(done, indent=1))
    return done


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('seq', type=Path)
    ap.add_argument('out', type=Path)
    a = ap.parse_args()
    done = build(a.seq, a.out)
    cam = dict(fps=30, **FR1['dist'])
    res = {f"{m}{'' if lc else '_nolc'}": run_orbslam3(a.out, m, done, loop_closing=lc, camera=cam)
           for m in ('rgbd', 'mono') for lc in (True, False)}
    (a.out / 'orb_public_check.json').write_text(json.dumps(dict(done=done, results=res), indent=1))
    for k, v in res.items():
        print(k, v['status'], 'tracked', v['tracked_pct'], 'ATE', v['ate_rmse_m'], 'per-map', v['segments'] and v['segments']['per_map_ate_rms_m'])


if __name__ == '__main__':
    main()
