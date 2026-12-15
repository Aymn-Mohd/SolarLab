"""Visual Place Recognition (VPR) benchmark for SolarLab v0.9 (Sections 4, 5.2, 5.3).

Evaluates NetVLAD, MixVPR, BoQ, and Thumbnail baseline on:
  - Protocol 1 (day_lowsun): hour=12 clean queries vs hour=17 clean database
  - Protocol 2 (clean_dust): aod=0.05 clean queries vs aod=1.00 dusty+haze database
  - Protocol 3 (rev_lat05):  reverse traversal with 0.5 m lateral offset queries vs forward clean database

Statistics:
  - Empirical chance WRR from corridor lengths (not uniform chance).
  - 10 m trajectory segment cluster bootstrap (B = 2000, numpy default_rng(0), percentile 95% CI)
    for Recall@1/5/10, WRR, and pairwise method WRR differences (MixVPR - NetVLAD for H4).
  - Writes results/v09/vpr_runs.csv (exact Section 4 schema) + vpr_benchmark.json.
"""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
import time
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import torch
from torch.nn import functional as F

from v6.vpr import encode, model as load_vpr_model

METHODS: tuple[str, ...] = ("netvlad", "mixvpr", "boq", "thumb")
BOOTSTRAP_B: int = 2000
BOOTSTRAP_SEED: int = 0
SEGMENT_LEN_M: float = 10.0


def git_commit_short() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True).strip()
    except Exception:
        return "unknown"


def empirical_chance_wrr(corridor_ids: np.ndarray) -> float:
    """Empirical Wrong-Row Rate (%) for a random top-1 match drawn proportional to corridor length.

    Only corridor frames (corridor_id >= 0) are included in the corridor distribution.
    P(wrong row) = 1 - sum_c p_c^2 where p_c = count(c) / sum(count).
    """
    cids = np.asarray(corridor_ids, dtype=np.int32)
    in_corr = cids[cids >= 0]
    if len(in_corr) == 0:
        return 0.0
    _, cnts = np.unique(in_corr, return_counts=True)
    probs = cnts.astype(np.float64) / float(cnts.sum())
    return float(100.0 * (1.0 - np.sum(probs ** 2)))


def assign_trajectory_segments(arc_s: np.ndarray, seg_len_m: float = SEGMENT_LEN_M) -> np.ndarray:
    """Assign each query frame to a 10 m arc-length trajectory segment cluster ID."""
    s = np.asarray(arc_s, dtype=np.float64)
    if len(s) == 0:
        return np.empty(0, dtype=np.int32)
    s_rel = s - float(np.min(s))
    return np.floor(s_rel / max(seg_len_m, 1e-6)).astype(np.int32)


def cluster_bootstrap_vpr(
    top1_dist: np.ndarray,
    top5_dist: np.ndarray,
    top10_dist: np.ndarray,
    q_corr: np.ndarray,
    pred_corr: np.ndarray,
    seg_ids: np.ndarray,
    radius_m: float = 2.0,
    b: int = BOOTSTRAP_B,
    seed: int = BOOTSTRAP_SEED,
) -> dict[str, dict[str, float]]:
    """Cluster bootstrap over 10 m trajectory segments (resampling segments with replacement)."""
    uniq_segs = np.unique(seg_ids)
    n_seg = len(uniq_segs)
    if n_seg == 0:
        raise ValueError("Empty segment list in cluster_bootstrap_vpr")

    # Pre-index per-segment arrays for fast vectorized bootstrap
    seg_r1_num = np.zeros(n_seg, dtype=np.float64)
    seg_r5_num = np.zeros(n_seg, dtype=np.float64)
    seg_r10_num = np.zeros(n_seg, dtype=np.float64)
    seg_n = np.zeros(n_seg, dtype=np.float64)
    seg_wrr_num = np.zeros(n_seg, dtype=np.float64)
    seg_wrr_den = np.zeros(n_seg, dtype=np.float64)

    hit1 = (top1_dist <= radius_m).astype(np.float64)
    hit5 = (top5_dist <= radius_m).astype(np.float64)
    hit10 = (top10_dist <= radius_m).astype(np.float64)
    in_c = q_corr >= 0
    wrong_c = (in_c & (pred_corr >= 0) & (pred_corr != q_corr)).astype(np.float64)

    for i, sid in enumerate(uniq_segs):
        m = seg_ids == sid
        seg_r1_num[i] = hit1[m].sum()
        seg_r5_num[i] = hit5[m].sum()
        seg_r10_num[i] = hit10[m].sum()
        seg_n[i] = float(m.sum())
        seg_wrr_num[i] = wrong_c[m].sum()
        seg_wrr_den[i] = float(in_c[m].sum())

    rng = np.random.default_rng(seed)
    draws = rng.integers(0, n_seg, size=(b, n_seg))

    tot_n = np.maximum(1.0, seg_n[draws].sum(axis=1))
    r1_b = 100.0 * seg_r1_num[draws].sum(axis=1) / tot_n
    r5_b = 100.0 * seg_r5_num[draws].sum(axis=1) / tot_n
    r10_b = 100.0 * seg_r10_num[draws].sum(axis=1) / tot_n

    tot_c = seg_wrr_den[draws].sum(axis=1)
    valid_c = tot_c > 0
    wrr_b = np.where(valid_c, 100.0 * seg_wrr_num[draws].sum(axis=1) / np.maximum(1.0, tot_c), np.nan)
    wrr_valid = wrr_b[np.isfinite(wrr_b)]

    def ci(arr: np.ndarray) -> dict[str, float]:
        lo, hi = np.percentile(arr, [2.5, 97.5])
        return {"ci_lo": round(float(lo), 2), "ci_hi": round(float(hi), 2)}

    return {
        "n_segments": int(n_seg),
        "r1": ci(r1_b),
        "r5": ci(r5_b),
        "r10": ci(r10_b),
        "wrr": ci(wrr_valid) if len(wrr_valid) else {"ci_lo": 0.0, "ci_hi": 0.0},
    }


def cluster_bootstrap_wrr_diff(
    q_corr: np.ndarray,
    pred_corr_a: np.ndarray,
    pred_corr_b: np.ndarray,
    seg_ids: np.ndarray,
    b: int = BOOTSTRAP_B,
    seed: int = BOOTSTRAP_SEED,
) -> dict[str, float]:
    """Paired 10 m segment cluster bootstrap for WRR(method_a) - WRR(method_b) (in percentage points)."""
    uniq_segs = np.unique(seg_ids)
    n_seg = len(uniq_segs)
    in_c = q_corr >= 0
    wa = (in_c & (pred_corr_a >= 0) & (pred_corr_a != q_corr)).astype(np.float64)
    wb = (in_c & (pred_corr_b >= 0) & (pred_corr_b != q_corr)).astype(np.float64)

    sa = np.zeros(n_seg, dtype=np.float64)
    sb = np.zeros(n_seg, dtype=np.float64)
    den = np.zeros(n_seg, dtype=np.float64)
    for i, sid in enumerate(uniq_segs):
        m = seg_ids == sid
        sa[i] = wa[m].sum()
        sb[i] = wb[m].sum()
        den[i] = float(in_c[m].sum())

    point_diff = 100.0 * (sa.sum() - sb.sum()) / max(1.0, den.sum())
    rng = np.random.default_rng(seed)
    draws = rng.integers(0, n_seg, size=(b, n_seg))
    d_sum = den[draws].sum(axis=1)
    valid = d_sum > 0
    diffs = 100.0 * (sa[draws].sum(axis=1)[valid] - sb[draws].sum(axis=1)[valid]) / d_sum[valid]
    lo, hi = np.percentile(diffs, [2.5, 97.5])
    return {
        "diff_pp": round(float(point_diff), 2),
        "ci_lo": round(float(lo), 2),
        "ci_hi": round(float(hi), 2),
        "excludes_zero": bool(hi < 0.0 or lo > 0.0),
        "n_segments": int(n_seg),
    }


def read_rgb(path: Path, noise_std: float = 0.0, rng: np.random.Generator | None = None) -> np.ndarray:
    im = cv2.imread(str(path))
    if im is None:
        raise FileNotFoundError(f"Failed to read RGB frame: {path}")
    rgb = im[:, :, ::-1].copy()
    if noise_std > 0.0 and rng is not None:
        noisy = rgb.astype(np.float32) + rng.normal(0.0, noise_std, rgb.shape).astype(np.float32)
        rgb = np.clip(noisy, 0.0, 255.0).astype(np.uint8)
    return rgb


def encode_thumb(paths: list[Path], noise_std: float = 0.0, rng: np.random.Generator | None = None) -> torch.Tensor:
    vecs = []
    for p in paths:
        im = read_rgb(p, noise_std=noise_std, rng=rng)
        sm = cv2.resize(im, (32, 24), interpolation=cv2.INTER_AREA).astype(np.float32).ravel()
        sm = sm - sm.mean()
        nrm = float(np.linalg.norm(sm)) + 1e-8
        vecs.append(sm / nrm)
    return torch.from_numpy(np.stack(vecs))


def encode_dataset(
    name: str, net: Any, paths: list[Path], device: str, batch_size: int = 8,
    noise_std: float = 0.0, rng: np.random.Generator | None = None,
) -> torch.Tensor:
    if name == "thumb":
        return encode_thumb(paths, noise_std=noise_std, rng=rng)
    chunks = []
    for j in range(0, len(paths), batch_size):
        imgs = [read_rgb(p, noise_std=noise_std, rng=rng) for p in paths[j : j + batch_size]]
        chunks.append(encode(net, "mix" if name == "mixvpr" else name, imgs, device))
    f = torch.cat(chunks, dim=0)
    if not torch.isfinite(f).all():
        raise ValueError(f"Non-finite VPR descriptors for {name}")
    return F.normalize(f, p=2, dim=1)


def score_vpr(
    sim: np.ndarray,
    q_xy: np.ndarray,
    db_xy: np.ndarray,
    q_corr: np.ndarray,
    db_corr: np.ndarray,
    q_arc_s: np.ndarray,
    radius_m: float = 2.0,
) -> tuple[dict[str, Any], np.ndarray, np.ndarray, np.ndarray]:
    """Compute Recall@1/5/10 (2 m), WRR (%), empirical chance WRR, median error, and 10 m cluster bootstrap CIs."""
    if sim.size == 0 or not np.all(np.isfinite(sim)):
        raise ValueError("Empty or non-finite similarity matrix in score_vpr")
    top10 = np.argsort(-sim, axis=1)[:, :10]
    dists = np.linalg.norm(db_xy[top10] - q_xy[:, None, :], axis=2)
    d1 = dists[:, 0]
    d5 = np.min(dists[:, :5], axis=1)
    d10 = np.min(dists[:, :10], axis=1)

    r1 = float(100.0 * np.mean(d1 <= radius_m))
    r5 = float(100.0 * np.mean(d5 <= radius_m))
    r10 = float(100.0 * np.mean(d10 <= radius_m))
    med_err = float(np.median(d1))

    pred_corr = db_corr[top10[:, 0]]
    in_corr = q_corr >= 0
    if in_corr.any():
        wrr = float(100.0 * np.mean((pred_corr[in_corr] >= 0) & (pred_corr[in_corr] != q_corr[in_corr])))
        chance_emp = empirical_chance_wrr(db_corr)
        n_corrs = int(len(np.unique(db_corr[db_corr >= 0])))
    else:
        wrr = chance_emp = 0.0
        n_corrs = 0

    seg_ids = assign_trajectory_segments(q_arc_s, seg_len_m=SEGMENT_LEN_M)
    boot = cluster_bootstrap_vpr(d1, d5, d10, q_corr, pred_corr, seg_ids, radius_m=radius_m)

    metrics = dict(
        n_queries=int(len(q_xy)),
        n_database=int(len(db_xy)),
        n_corridor_queries=int(in_corr.sum()),
        n_corridors=int(n_corrs),
        recall_at_1=round(r1, 2),
        recall_at_5=round(r5, 2),
        recall_at_10=round(r10, 2),
        median_err_m=round(med_err, 3),
        wrr_pct=round(wrr, 2),
        wrr_chance_emp_pct=round(chance_emp, 2),
        bootstrap_10m=boot,
    )
    return metrics, top10[:, 0], d1, pred_corr


def load_frames(run_dir: Path, stride: int = 2) -> tuple[list[dict[str, Any]], list[Path], np.ndarray, np.ndarray, np.ndarray]:
    frames = json.loads((run_dir / "frames.json").read_text())[::stride]
    if not frames:
        raise ValueError(f"Empty frames.json in {run_dir}")
    paths = [run_dir / "nav" / "rgb" / f"{f['tag']}.png" for f in frames]
    xy = np.asarray([f["xy"] for f in frames], dtype=np.float64)
    corr = np.asarray([f["corridor"] for f in frames], dtype=np.int32)
    arc_s = np.asarray([float(f.get("d", i * 0.05 * stride)) for i, f in enumerate(frames)], dtype=np.float64)
    return frames, paths, xy, corr, arc_s


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("slam_root", type=Path, help="Directory with <map>_clean, <map>_h17, <map>_dust")
    ap.add_argument("out_dir", type=Path)
    ap.add_argument("--rev-root", type=Path, default=None, help="Directory with <map>_rev05 captures (Protocol 3)")
    ap.add_argument("--csv-out", type=Path, default=Path("results/v09/vpr_runs.csv"))
    ap.add_argument("--maps", nargs="+", default=["sand", "agri", "europe"])
    ap.add_argument("--seed", type=int, default=100)
    ap.add_argument("--stride", type=int, default=2)
    ap.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    ap.add_argument("--append-csv", action="store_true")
    ap.add_argument("--query-noise-std", type=float, default=0.0, help="Gaussian camera readout noise (DN) on queries for sealed seeds")
    args = ap.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    args.csv_out.parent.mkdir(parents=True, exist_ok=True)
    rev_root = args.rev_root or args.slam_root
    commit = git_commit_short()
    device = args.device
    print(f"VPR benchmark seed={args.seed} device={device} stride={args.stride}", flush=True)

    nets: dict[str, Any] = {}
    for m in METHODS:
        if m == "thumb":
            nets[m] = None
        else:
            nets[m] = load_vpr_model("mix" if m == "mixvpr" else m).to(device)
            print(f"Loaded {m}", flush=True)

    report: dict[str, Any] = {
        "meta": {
            "seed": args.seed,
            "commit": commit,
            "device": device,
            "radius_m": 2.0,
            "segment_len_m": SEGMENT_LEN_M,
            "bootstrap_B": BOOTSTRAP_B,
            "bootstrap_seed": BOOTSTRAP_SEED,
            "protocols": {
                "day_lowsun": "Protocol 1: hour=12 clean queries vs hour=17 clean database",
                "clean_dust": "Protocol 2: aod=0.05 clean queries vs aod=1.00 dusty+haze database",
                "rev_lat05": "Protocol 3: reverse traversal + 0.5 m lateral offset queries vs forward clean database",
            },
        },
        "results": {},
        "paired_diffs": {},
        "qualitative_pairs": {},
    }

    csv_rows: list[dict[str, Any]] = []

    for map_key in args.maps:
        q_dir = args.slam_root / f"{map_key}_clean"
        db1_dir = args.slam_root / f"{map_key}_h17"
        db2_dir = args.slam_root / f"{map_key}_dust"
        p3_dir = rev_root / f"{map_key}_rev05"

        for req_d in (q_dir, db1_dir, db2_dir):
            if not (req_d / "done.json").exists():
                raise FileNotFoundError(f"Missing required capture: {req_d}")

        _, q_paths, q_xy, q_corr, q_s = load_frames(q_dir, args.stride)
        _, db1_paths, db1_xy, db1_corr, _ = load_frames(db1_dir, args.stride)
        _, db2_paths, db2_xy, db2_corr, _ = load_frames(db2_dir, args.stride)

        has_p3 = (p3_dir / "done.json").exists()
        if has_p3:
            _, p3_paths, p3_xy, p3_corr, p3_s = load_frames(p3_dir, args.stride)
        else:
            p3_paths = []
            p3_xy = p3_corr = p3_s = np.empty(0)

        report["results"][map_key] = {"day_lowsun": {}, "clean_dust": {}}
        report["paired_diffs"][map_key] = {}
        report["qualitative_pairs"][map_key] = {"day_lowsun": [], "clean_dust": []}
        if has_p3:
            report["results"][map_key]["rev_lat05"] = {}
            report["qualitative_pairs"][map_key]["rev_lat05"] = []

        pred_corr_cache: dict[str, dict[str, np.ndarray]] = {"day_lowsun": {}, "clean_dust": {}, "rev_lat05": {}}
        top1_cache: dict[str, dict[str, tuple[np.ndarray, np.ndarray]]] = {"day_lowsun": {}, "clean_dust": {}, "rev_lat05": {}}

        for meth in METHODS:
            t0 = time.monotonic()
            q_rng1 = np.random.default_rng([args.seed, 101, sum(ord(c) for c in map_key)]) if args.query_noise_std > 0 else None
            q_rng3 = np.random.default_rng([args.seed, 103, sum(ord(c) for c in map_key)]) if args.query_noise_std > 0 else None
            fq = encode_dataset(meth, nets[meth], q_paths, device, noise_std=args.query_noise_std, rng=q_rng1)
            f1 = encode_dataset(meth, nets[meth], db1_paths, device)
            f2 = encode_dataset(meth, nets[meth], db2_paths, device)
            fp3 = encode_dataset(meth, nets[meth], p3_paths, device, noise_std=args.query_noise_std, rng=q_rng3) if has_p3 else None
            wall = round(time.monotonic() - t0, 2)

            # Protocol 1: day -> lowsun
            res1, t1_1, err1, pc1 = score_vpr((fq @ f1.T).numpy(), q_xy, db1_xy, q_corr, db1_corr, q_s)
            res1["wall_s"] = wall
            report["results"][map_key]["day_lowsun"][meth] = res1
            pred_corr_cache["day_lowsun"][meth] = pc1
            top1_cache["day_lowsun"][meth] = (t1_1, err1)

            # Protocol 2: clean -> dust
            res2, t1_2, err2, pc2 = score_vpr((fq @ f2.T).numpy(), q_xy, db2_xy, q_corr, db2_corr, q_s)
            res2["wall_s"] = wall
            report["results"][map_key]["clean_dust"][meth] = res2
            pred_corr_cache["clean_dust"][meth] = pc2
            top1_cache["clean_dust"][meth] = (t1_2, err2)

            proto_list = [("day_lowsun", res1), ("clean_dust", res2)]

            # Protocol 3: reverse + 0.5 m lateral offset queries vs forward clean database
            if has_p3 and fp3 is not None:
                res3, t1_3, err3, pc3 = score_vpr((fp3 @ fq.T).numpy(), p3_xy, q_xy, p3_corr, q_corr, p3_s)
                res3["wall_s"] = wall
                report["results"][map_key]["rev_lat05"][meth] = res3
                pred_corr_cache["rev_lat05"][meth] = pc3
                top1_cache["rev_lat05"][meth] = (t1_3, err3)
                proto_list.append(("rev_lat05", res3))

            for proto_name, r in proto_list:
                csv_rows.append(
                    dict(
                        scene=map_key,
                        protocol=proto_name,
                        method=meth,
                        seed=args.seed,
                        n_queries=r["n_queries"],
                        r1=r["recall_at_1"],
                        r5=r["recall_at_5"],
                        r10=r["recall_at_10"],
                        wrr_pct=r["wrr_pct"],
                        wrr_chance_emp_pct=r["wrr_chance_emp_pct"],
                        median_err_m=r["median_err_m"],
                        commit=commit,
                    )
                )

            p3_str = (
                f" | P3(Rev0.5) R@1={report['results'][map_key]['rev_lat05'][meth]['recall_at_1']:5.1f}% "
                f"WRR={report['results'][map_key]['rev_lat05'][meth]['wrr_pct']:5.1f}%"
                if has_p3
                else ""
            )
            print(
                f"VPR {map_key:6s} {meth:7s} | "
                f"P1 R@1={res1['recall_at_1']:5.1f}% WRR={res1['wrr_pct']:5.1f}% | "
                f"P2 R@1={res2['recall_at_1']:5.1f}% WRR={res2['wrr_pct']:5.1f}%{p3_str}",
                flush=True,
            )

        # Paired 10 m cluster-bootstrap WRR differences (MixVPR - NetVLAD for H4, plus BoQ - NetVLAD)
        for proto_name, qc, qs in [
            ("day_lowsun", q_corr, q_s),
            ("clean_dust", q_corr, q_s),
            *([("rev_lat05", p3_corr, p3_s)] if has_p3 else []),
        ]:
            seg_ids = assign_trajectory_segments(qs, seg_len_m=SEGMENT_LEN_M)
            report["paired_diffs"][map_key][proto_name] = {
                "mixvpr_minus_netvlad_wrr": cluster_bootstrap_wrr_diff(
                    qc, pred_corr_cache[proto_name]["mixvpr"], pred_corr_cache[proto_name]["netvlad"], seg_ids
                ),
                "boq_minus_netvlad_wrr": cluster_bootstrap_wrr_diff(
                    qc, pred_corr_cache[proto_name]["boq"], pred_corr_cache[proto_name]["netvlad"], seg_ids
                ),
            }

        # Qualitative pairs for Fig. 6
        corr_ids = np.flatnonzero(q_corr >= 0)
        pick_qs = [int(corr_ids[int(len(corr_ids) * frac)]) for frac in (0.28, 0.72)] if len(corr_ids) else [len(q_xy) // 3]
        for proto, db_paths, db_corr in [("day_lowsun", db1_paths, db1_corr), ("clean_dust", db2_paths, db2_corr)]:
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
                    entry["retrieved"][meth] = dict(
                        db_idx=di,
                        db_path=str(db_paths[di]),
                        db_corridor=int(db_corr[di]),
                        err_m=round(err_m, 2),
                        correct_2m=bool(err_m <= 2.0),
                        same_corridor=bool(int(db_corr[di]) == int(q_corr[qi])),
                    )
                report["qualitative_pairs"][map_key][proto].append(entry)

    out_json = args.out_dir / f"vpr_benchmark_s{args.seed}.json"
    out_json.write_text(json.dumps(report, indent=2))

    fieldnames = [
        "scene", "protocol", "method", "seed", "n_queries",
        "r1", "r5", "r10", "wrr_pct", "wrr_chance_emp_pct", "median_err_m", "commit",
    ]
    write_header = (not args.append_csv) or (not args.csv_out.exists()) or (args.csv_out.stat().st_size == 0)
    mode = "a" if (args.append_csv and not write_header) else "w"
    with args.csv_out.open(mode, newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        if write_header:
            w.writeheader()
        w.writerows(csv_rows)

    print("VPR_BENCHMARK_DONE", out_json, args.csv_out, flush=True)


if __name__ == "__main__":
    main()
