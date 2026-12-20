"""Visual Place Recognition (VPR) benchmark across SolarLab's 3 maps (MarsLab Table VI & Fig. 11).

Evaluates NetVLAD, MixVPR, BoQ, and Thumbnail baseline (reusing v6/vpr.py weights) on:
  - Protocol 1 (Day / Low-Sun): hour=12 clean queries vs hour=17 clean database
  - Protocol 2 (Dust: Clean -> Dusty): aod=0.05 clean queries vs aod=1.00 dusty+haze database

Reports:
  - MarsLab strict 2.0 m radius Recall@1, Recall@5, Recall@10 (%)
  - SolarLab Wrong-Row Rate (WRR %) on corridor frames vs uniform corridor chance baseline
  - Top-1 median localization error (m)
  - Qualitative Query vs Top-1 Retrieved frame indices for MarsLab Fig. 11.

Run with:
  PYTHONPATH=. .local/v6/cuda/bin/python maps/paper_eval_vpr.py runs/paper/slam runs/paper/results
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import cv2
import numpy as np
import torch
from torch.nn import functional as F

from v6.vpr import encode, model as load_vpr_model

METHODS = ('netvlad', 'mixvpr', 'boq', 'thumb')


def read_rgb(path: Path) -> np.ndarray:
    im = cv2.imread(str(path))
    assert im is not None, f'Failed to read {path}'
    return im[:, :, ::-1].copy()


def encode_thumb(paths: list[Path]) -> torch.Tensor:
    vecs = []
    for p in paths:
        im = read_rgb(p)
        sm = cv2.resize(im, (32, 24), interpolation=cv2.INTER_AREA).astype(np.float32).ravel()
        sm = sm - sm.mean()
        nrm = float(np.linalg.norm(sm)) + 1e-8
        vecs.append(sm / nrm)
    return torch.from_numpy(np.stack(vecs))


def encode_dataset(name: str, net, paths: list[Path], device: str, batch_size: int = 8) -> torch.Tensor:
    if name == 'thumb':
        return encode_thumb(paths)
    chunks = []
    for j in range(0, len(paths), batch_size):
        imgs = [read_rgb(p) for p in paths[j:j + batch_size]]
        chunks.append(encode(net, 'mix' if name == 'mixvpr' else name, imgs, device))
    f = torch.cat(chunks, dim=0)
    assert torch.isfinite(f).all(), f'Non-finite descriptors for {name}'
    return F.normalize(f, p=2, dim=1)


def score_vpr(sim: np.ndarray, q_xy: np.ndarray, db_xy: np.ndarray,
              q_corr: np.ndarray, db_corr: np.ndarray, radius_m: float = 2.0):
    """Compute MarsLab Recall@1/5/10 (2m radius) + SolarLab WRR (%) + median Top-1 error."""
    top10 = np.argsort(-sim, axis=1)[:, :10]
    dists = np.linalg.norm(db_xy[top10] - q_xy[:, None, :], axis=2)  # (Nq, 10)
    r1 = float(100.0 * np.mean(dists[:, 0] <= radius_m))
    r5 = float(100.0 * np.mean(np.min(dists[:, :5], axis=1) <= radius_m))
    r10 = float(100.0 * np.mean(np.min(dists[:, :10], axis=1) <= radius_m))
    med_err = float(np.median(dists[:, 0]))

    # Wrong-Row Rate (WRR %) on corridor queries (corridor >= 0):
    # Count a retrieval as wrong-row only when it lands inside a different corridor (pred_corr >= 0 and != q_corr),
    # so 0.1 m headland-boundary matches are not miscounted as cross-corridor aliasing.
    in_corr = q_corr >= 0
    if in_corr.any():
        pred_corr = db_corr[top10[in_corr, 0]]
        wrr = float(100.0 * np.mean((pred_corr >= 0) & (pred_corr != q_corr[in_corr])))
        # Empirical corridor chance baseline (random uniform draw over DB corridor frames)
        db_in = db_corr[db_corr >= 0]
        uniq, cnts = np.unique(db_in, return_counts=True)
        n_corrs = len(uniq)
        probs = cnts / max(1, cnts.sum())
        chance_emp = float(100.0 * (1.0 - np.sum(probs ** 2)))
        chance_unif = float(100.0 * (1.0 - 1.0 / max(1, n_corrs)))
    else:
        wrr = chance_emp = chance_unif = 0.0
        n_corrs = 0

    return dict(
        n_queries=int(len(q_xy)),
        n_database=int(len(db_xy)),
        n_corridor_queries=int(in_corr.sum()),
        n_corridors=int(n_corrs),
        recall_at_1=round(r1, 2),
        recall_at_5=round(r5, 2),
        recall_at_10=round(r10, 2),
        median_err_m=round(med_err, 3),
        wrr_pct=round(wrr, 2),
        wrr_chance_uniform_pct=round(chance_unif, 2),
        wrr_chance_empirical_pct=round(chance_emp, 2),
    ), top10[:, 0], dists[:, 0]


def load_frames(run_dir: Path, stride: int = 2):
    frames = json.loads((run_dir / 'frames.json').read_text())[::stride]
    paths = [run_dir / 'nav' / 'rgb' / f"{f['tag']}.png" for f in frames]
    xy = np.asarray([f['xy'] for f in frames], dtype=np.float64)
    corr = np.asarray([f['corridor'] for f in frames], dtype=np.int32)
    return frames, paths, xy, corr


TWO_WAY_QUERIES = {
    'clean_q_rev_off05': 'reverse-direction queries, 12:00 clean, +0.5 m lateral / half-step offset',
    'lowsun_q_rev_off05': 'reverse-direction queries, 17:00 low sun',
    'dust_q_rev_off05': 'reverse-direction queries, AOD 1.00 dust',
    'clean_q_fwd_off05': 'control: forward-direction queries, 12:00 clean',
}


def load_pass(d: Path):
    fr = json.loads((d / 'frames.json').read_text())
    return ([d / 'rgb' / f['file'] for f in fr], np.asarray([f['xy'] for f in fr], float),
            np.asarray([f['true_row'] for f in fr], np.int32))


def two_way(layouts: list[Path], out_dir: Path, nets: dict, device: str) -> dict:
    """One-way vs two-way reference database at an equal image budget.

    one-way: the forward pass only (clean_fwd, 0.5 m step). two-way: every other forward frame plus the
    existing reverse pass (clean_rev, 1.0 m step), so both databases hold the same number of images.
    Queries are separate recordings, offset 0.5 m laterally and half a step along the row.
    """
    res = {}
    for lay in layouts:
        fwd, rev = load_pass(lay / 'clean_fwd'), load_pass(lay / 'clean_rev')
        n_rev = len(fwd[0]) - len(fwd[0][::2])  # odd-length passes: drop the last reverse frame to keep budgets equal
        rev = tuple(x[:n_rev] for x in rev)
        dbs = {'one_way': fwd,
               'two_way': tuple(np.concatenate([a[::2], b]) if isinstance(a, np.ndarray) else a[::2] + b
                                for a, b in zip(fwd, rev))}
        assert len(dbs['one_way'][0]) == len(dbs['two_way'][0]), 'databases must have equal image budgets'
        res[lay.name] = {}
        for meth in METHODS:
            enc = {}
            def feats(paths):
                key = str(paths[0].parent.parent)
                if key not in enc:
                    enc[key] = encode_dataset(meth, nets[meth], paths, device)
                return enc[key]
            f_fwd, f_rev = feats(fwd[0]), feats(rev[0])
            fdb = {'one_way': f_fwd, 'two_way': torch.cat([f_fwd[::2], f_rev])}
            for q in TWO_WAY_QUERIES:
                qp, qxy, qc = load_pass(lay / q)
                fq = feats(qp)
                for db, (dp, dxy, dc) in dbs.items():
                    r, _, _ = score_vpr((fq @ fdb[db].T).numpy(), qxy, dxy, qc, dc, radius_m=2.0)
                    res[lay.name].setdefault(q, {}).setdefault(meth, {})[db] = r
            r = res[lay.name]['clean_q_rev_off05'][meth]
            print(f"VPR2 {lay.name:10s} {meth:7s} rev-query R@1 one-way={r['one_way']['recall_at_1']:5.1f}% "
                  f"two-way={r['two_way']['recall_at_1']:5.1f}% | WRR {r['one_way']['wrr_pct']:5.1f}% -> {r['two_way']['wrr_pct']:5.1f}%", flush=True)
    summary = {}
    for q in TWO_WAY_QUERIES:
        for meth in METHODS:
            for db in ('one_way', 'two_way'):
                for site in sorted({l.split('_')[0] for l in res}) + ['all']:
                    v = [res[l][q][meth][db] for l in res if site == 'all' or l.startswith(site + '_')]
                    summary.setdefault(q, {}).setdefault(meth, {}).setdefault(db, {})[site] = dict(
                        layouts=len(v), **{k: round(float(np.mean([x[k] for x in v])), 2)
                                           for k in ('recall_at_1', 'recall_at_5', 'recall_at_10', 'wrr_pct', 'median_err_m')})
    report = dict(meta=dict(note='synthetic Isaac Sim captures (dev seeds 100-104 layouts); no GT used at inference',
                            queries=TWO_WAY_QUERIES, radius_m=2.0, layouts=sorted(res)),
                  summary=summary, per_layout=res)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / 'vpr_two_way.json').write_text(json.dumps(report, indent=1))
    print('VPR_TWO_WAY_DONE', out_dir / 'vpr_two_way.json', flush=True)
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('slam_root', type=Path)
    ap.add_argument('out_dir', type=Path)
    ap.add_argument('--maps', nargs='+', default=['sand', 'agri', 'europe'])
    ap.add_argument('--stride', type=int, default=2, help='Frame stride (2 -> 0.10 m spacing, matching MarsLab)')
    ap.add_argument('--device', default='cuda' if torch.cuda.is_available() else 'cpu')
    ap.add_argument('--two-way', nargs='+', type=Path, metavar='LAYOUT_DIR',
                    help='capture dirs holding clean_fwd/clean_rev/*_q_* passes: compare one-way vs two-way databases')
    args = ap.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    device = args.device
    print(f'VPR benchmark using device={device}, stride={args.stride}', flush=True)

    # Pre-load models once across all maps/protocols
    nets = {}
    for m in METHODS:
        if m == 'thumb':
            nets[m] = None
        else:
            net = load_vpr_model('mix' if m == 'mixvpr' else m).to(device)
            nets[m] = net
            print(f'Loaded {m}', flush=True)
    if args.two_way:
        two_way(args.two_way, args.out_dir, nets, device)
        return

    report = {
        'meta': {
            'device': device,
            'radius_m': 2.0,
            'frame_spacing_m': 0.05 * args.stride,
            'protocols': {
                'day_lowsun': 'Protocol 1 (Day / Low-Sun): hour=12 clean queries vs hour=17 clean database',
                'clean_dust': 'Protocol 2 (Dust: Clean -> Dusty): aod=0.05 clean queries vs aod=1.00 dusty+haze database',
            },
            'synthetic_disclaimer': 'Synthetic Isaac Sim 5.1 VPR evaluation (dev seed 100).',
        },
        'results': {},
        'qualitative_pairs': {},
    }

    for map_key in args.maps:
        q_dir = args.slam_root / f'{map_key}_clean'
        db1_dir = args.slam_root / f'{map_key}_h17'
        db2_dir = args.slam_root / f'{map_key}_dust'
        assert (q_dir / 'done.json').exists(), f'Missing {q_dir}'
        assert (db1_dir / 'done.json').exists(), f'Missing {db1_dir}'
        assert (db2_dir / 'done.json').exists(), f'Missing {db2_dir}'

        q_fr, q_paths, q_xy, q_corr = load_frames(q_dir, args.stride)
        db1_fr, db1_paths, db1_xy, db1_corr = load_frames(db1_dir, args.stride)
        db2_fr, db2_paths, db2_xy, db2_corr = load_frames(db2_dir, args.stride)

        report['results'][map_key] = {'day_lowsun': {}, 'clean_dust': {}}
        report['qualitative_pairs'][map_key] = {'day_lowsun': [], 'clean_dust': []}

        # Pick 2 clean corridor query indices (~25% and ~70% along route) for Fig. 11 qualitative strips
        corr_ids = np.flatnonzero(q_corr >= 0)
        pick_qs = [int(corr_ids[int(len(corr_ids) * frac)]) for frac in (0.28, 0.72)] if len(corr_ids) else [len(q_xy) // 3]

        top1_cache = {'day_lowsun': {}, 'clean_dust': {}}

        for meth in METHODS:
            t0 = time.monotonic()
            fq = encode_dataset(meth, nets[meth], q_paths, device)
            f1 = encode_dataset(meth, nets[meth], db1_paths, device)
            f2 = encode_dataset(meth, nets[meth], db2_paths, device)
            wall = round(time.monotonic() - t0, 2)

            sim1 = (fq @ f1.T).numpy()
            res1, t1_1, err1 = score_vpr(sim1, q_xy, db1_xy, q_corr, db1_corr, radius_m=2.0)
            res1['wall_s'] = wall
            report['results'][map_key]['day_lowsun'][meth] = res1
            top1_cache['day_lowsun'][meth] = (t1_1, err1)

            sim2 = (fq @ f2.T).numpy()
            res2, t1_2, err2 = score_vpr(sim2, q_xy, db2_xy, q_corr, db2_corr, radius_m=2.0)
            res2['wall_s'] = wall
            report['results'][map_key]['clean_dust'][meth] = res2
            top1_cache['clean_dust'][meth] = (t1_2, err2)

            print(
                f"VPR {map_key:6s} {meth:7s} | "
                f"Day/LowSun R@1={res1['recall_at_1']:5.1f}% R@5={res1['recall_at_5']:5.1f}% WRR={res1['wrr_pct']:5.1f}% | "
                f"Clean/Dust R@1={res2['recall_at_1']:5.1f}% R@5={res2['recall_at_5']:5.1f}% WRR={res2['wrr_pct']:5.1f}%",
                flush=True,
            )

        for proto, db_paths, db_corr in [
            ('day_lowsun', db1_paths, db1_corr),
            ('clean_dust', db2_paths, db2_corr),
        ]:
            for qi in pick_qs:
                entry = dict(
                    query_idx=int(qi),
                    query_path=str(q_paths[qi]),
                    query_xy=q_xy[qi].round(2).tolist(),
                    query_corridor=int(q_corr[qi]),
                    retrieved={},
                )
                for meth in METHODS:
                    t1, errs = top1_cache[proto][meth]
                    di = int(t1[qi])
                    err_m = float(errs[qi])
                    entry['retrieved'][meth] = dict(
                        db_idx=di,
                        db_path=str(db_paths[di]),
                        db_corridor=int(db_corr[di]),
                        err_m=round(err_m, 2),
                        correct_2m=bool(err_m <= 2.0),
                        same_corridor=bool(int(db_corr[di]) == int(q_corr[qi])),
                    )
                report['qualitative_pairs'][map_key][proto].append(entry)

    out_json = args.out_dir / 'vpr_benchmark.json'
    out_json.write_text(json.dumps(report, indent=2))
    print('VPR_BENCHMARK_DONE', out_json, flush=True)


if __name__ == '__main__':
    main()
