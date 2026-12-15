"""Pre-registered statistical analysis for SolarLab v0.9 (H1 to H5 verbatim, Section 5.2 and 7.7).

Reads strictly from results/v09/ CSVs and JSONs and writes:
  - results/analysis/v09_verdicts.json
  - results/analysis/V09_summary.md

Writing rules enforced (Section 5.6):
  - No bold in prose, no em-dashes or en-dashes, ranges written as "a to b".
  - Every claim labelled MAIN (H1 to H5), POST HOC, DESCRIPTIVE, or EXPLORATORY.
"""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
from pathlib import Path
from typing import Any

import numpy as np

BOOTSTRAP_B: int = 2000
BOOTSTRAP_SEED: int = 0
SCENES: tuple[str, ...] = ("europe", "sand", "agri")  # primary = europe; secondary = sand, agri
PRIMARY_SCENE: str = "europe"
SECONDARY_SCENES: tuple[str, ...] = ("sand", "agri")


def git_commit_short() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True).strip()
    except Exception:
        return "unknown"


def median_stats(vals: list[float], b: int = BOOTSTRAP_B, seed: int = BOOTSTRAP_SEED) -> dict[str, Any]:
    arr = np.asarray([float(v) for v in vals if v is not None and np.isfinite(v)], dtype=np.float64)
    if len(arr) == 0:
        return {"n": 0, "median": None, "min": None, "max": None, "ci_lo": None, "ci_hi": None}
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(arr), size=(b, len(arr)))
    meds = np.median(arr[idx], axis=1)
    lo, hi = np.percentile(meds, [2.5, 97.5])
    return {
        "n": int(len(arr)),
        "median": round(float(np.median(arr)), 4),
        "min": round(float(arr.min()), 4),
        "max": round(float(arr.max()), 4),
        "ci_lo": round(float(lo), 4),
        "ci_hi": round(float(hi), 4),
    }


def rule_52_diff(a_vals: list[float], b_vals: list[float], expect_a_lower: bool = True) -> dict[str, Any]:
    """Apply Section 5.2 pre-registered effect rule verbatim.

    An effect counts only if:
      1. The two repeat ranges do not overlap, AND
      2. The percentile 95% bootstrap CI (B=2000, default_rng(0)) of median(A) - median(B) excludes 0.
    """
    a = np.asarray([float(v) for v in a_vals if v is not None and np.isfinite(v)], dtype=np.float64)
    b_arr = np.asarray([float(v) for v in b_vals if v is not None and np.isfinite(v)], dtype=np.float64)
    if len(a) == 0 or len(b_arr) == 0:
        return {
            "n_a": int(len(a)),
            "n_b": int(len(b_arr)),
            "diff_median": None,
            "ci_lo": None,
            "ci_hi": None,
            "ranges_disjoint": False,
            "ci_excludes_zero": False,
            "rule_met": False,
        }
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    ia = rng.integers(0, len(a), size=(BOOTSTRAP_B, len(a)))
    ib = rng.integers(0, len(b_arr), size=(BOOTSTRAP_B, len(b_arr)))
    diffs = np.median(a[ia], axis=1) - np.median(b_arr[ib], axis=1)
    lo, hi = np.percentile(diffs, [2.5, 97.5])
    med_diff = float(np.median(a) - np.median(b_arr))

    if expect_a_lower:
        disjoint = bool(a.max() < b_arr.min())
        ci_ok = bool(hi < 0.0)
    else:
        disjoint = bool(a.min() > b_arr.max())
        ci_ok = bool(lo > 0.0)

    return {
        "n_a": int(len(a)),
        "n_b": int(len(b_arr)),
        "a_median": round(float(np.median(a)), 4),
        "a_range": [round(float(a.min()), 4), round(float(a.max()), 4)],
        "b_median": round(float(np.median(b_arr)), 4),
        "b_range": [round(float(b_arr.min()), 4), round(float(b_arr.max()), 4)],
        "diff_median": round(med_diff, 4),
        "ci_lo": round(float(lo), 4),
        "ci_hi": round(float(hi), 4),
        "ranges_disjoint": disjoint,
        "ci_excludes_zero": ci_ok,
        "rule_met": bool(disjoint and ci_ok),
    }


def load_slam_csv(path: Path, seeds: set[int] | None = None) -> list[dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(f"Missing SLAM CSV: {path}")
    rows = []
    for r in csv.DictReader(path.open()):
        s = int(r["seed"])
        if seeds is not None and s not in seeds:
            continue
        rows.append(r)
    return rows


def get_ates(rows: list[dict[str, Any]], scene: str, method: str, aod: str) -> list[float]:
    out = []
    for r in rows:
        if r["scene"] == scene and r["method"] == method and f"{float(r['aod']):.2f}" == f"{float(aod):.2f}":
            if r["ate_m"] not in ("", "None", None):
                out.append(float(r["ate_m"]))
    return out


def analyse(
    slam_csv: Path,
    vpr_jsons: list[Path],
    energy_json: Path,
    annual_csv: Path,
    out_dir: Path,
    seeds: set[int] | None,
    phase_label: str,
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    commit = git_commit_short()
    slam_rows = load_slam_csv(slam_csv, seeds=seeds)
    energy = json.loads(energy_json.read_text())

    # ---- H1: FAST-LIO2 median ATE lower than KISS-ICP, ORB-SLAM3 RGB-D, and wheel+gyro on each scene ----
    h1_checks: dict[str, dict[str, Any]] = {}
    h1_all_pass = True
    h1_primary_pass = True
    h1_any_pass = False
    for sc in SCENES:
        lio = get_ates(slam_rows, sc, "fast_lio2", "0.05")
        h1_checks[sc] = {}
        for comp in ("kiss_icp", "orb_rgbd", "wheel_gyro"):
            cv = get_ates(slam_rows, sc, comp, "0.05")
            chk = rule_52_diff(lio, cv, expect_a_lower=True)
            h1_checks[sc][comp] = chk
            if chk["rule_met"]:
                h1_any_pass = True
            else:
                h1_all_pass = False
                if sc == PRIMARY_SCENE:
                    h1_primary_pass = False
    h1_verdict = "SUPPORTED" if h1_all_pass else ("PARTIAL" if h1_any_pass else "NOT SUPPORTED")

    # ---- H2: Dust AOD 1.00 raises ORB-SLAM3 RGB-D median ATE vs AOD 0.05 on >= 2 of 3 scenes ----
    h2_checks: dict[str, Any] = {}
    h2_pass_scenes = 0
    for sc in SCENES:
        clean_v = get_ates(slam_rows, sc, "orb_rgbd", "0.05")
        dust_v = get_ates(slam_rows, sc, "orb_rgbd", "1.00")
        chk = rule_52_diff(dust_v, clean_v, expect_a_lower=False)
        h2_checks[sc] = chk
        if chk["rule_met"]:
            h2_pass_scenes += 1
    h2_verdict = "SUPPORTED" if h2_pass_scenes >= 2 else ("PARTIAL" if h2_pass_scenes == 1 else "NOT SUPPORTED")

    # ---- H3: Dust AOD 1.00 raises FAST-LIO2 median ATE by less than ORB-SLAM3 RGB-D increase, per scene ----
    h3_checks: dict[str, Any] = {}
    h3_pass_scenes = 0
    for sc in SCENES:
        l0 = np.asarray(get_ates(slam_rows, sc, "fast_lio2", "0.05"), dtype=np.float64)
        l1 = np.asarray(get_ates(slam_rows, sc, "fast_lio2", "1.00"), dtype=np.float64)
        o0 = np.asarray(get_ates(slam_rows, sc, "orb_rgbd", "0.05"), dtype=np.float64)
        o1 = np.asarray(get_ates(slam_rows, sc, "orb_rgbd", "1.00"), dtype=np.float64)
        if len(l0) and len(l1) and len(o0) and len(o1):
            dl = float(np.median(l1) - np.median(l0))
            do = float(np.median(o1) - np.median(o0))
            rng = np.random.default_rng(BOOTSTRAP_SEED)
            dl_b = np.median(l1[rng.integers(0, len(l1), (BOOTSTRAP_B, len(l1)))], axis=1) - np.median(
                l0[rng.integers(0, len(l0), (BOOTSTRAP_B, len(l0)))], axis=1
            )
            do_b = np.median(o1[rng.integers(0, len(o1), (BOOTSTRAP_B, len(o1)))], axis=1) - np.median(
                o0[rng.integers(0, len(o0), (BOOTSTRAP_B, len(o0)))], axis=1
            )
            diff_b = dl_b - do_b
            lo, hi = np.percentile(diff_b, [2.5, 97.5])
            met = bool(dl < do and hi < 0.0)
            if met:
                h3_pass_scenes += 1
            h3_checks[sc] = {
                "delta_fastlio_m": round(dl, 4),
                "delta_rgbd_m": round(do, 4),
                "diff_delta_m": round(dl - do, 4),
                "ci_lo": round(float(lo), 4),
                "ci_hi": round(float(hi), 4),
                "rule_met": met,
            }
        else:
            h3_checks[sc] = {"rule_met": False, "reason": "missing_data"}
    h3_verdict = "SUPPORTED" if h3_pass_scenes == len(SCENES) else ("PARTIAL" if h3_pass_scenes > 0 else "NOT SUPPORTED")

    # ---- H4: MixVPR WRR < NetVLAD WRR on Protocol 3 (rev_lat05) on each scene (segment-bootstrap CI excludes 0) ----
    h4_checks: dict[str, Any] = {}
    h4_pass_scenes = 0
    vpr_reports = [json.loads(p.read_text()) for p in vpr_jsons if p.exists()]
    if vpr_reports:
        # Pool across seeds if multiple sealed-seed JSONs, or evaluate single report
        for sc in SCENES:
            per_seed = []
            for vr in vpr_reports:
                if sc in vr.get("paired_diffs", {}) and "rev_lat05" in vr["paired_diffs"][sc]:
                    pd_entry = vr["paired_diffs"][sc]["rev_lat05"]["mixvpr_minus_netvlad_wrr"]
                    mv_wrr = vr["results"][sc]["rev_lat05"]["mixvpr"]["wrr_pct"]
                    nv_wrr = vr["results"][sc]["rev_lat05"]["netvlad"]["wrr_pct"]
                    ch_wrr = vr["results"][sc]["rev_lat05"]["mixvpr"]["wrr_chance_emp_pct"]
                    per_seed.append({
                        "seed": vr["meta"]["seed"],
                        "mixvpr_wrr": mv_wrr,
                        "netvlad_wrr": nv_wrr,
                        "chance_emp_wrr": ch_wrr,
                        **pd_entry,
                    })
            if per_seed:
                all_met = all((x["diff_pp"] < 0.0 and x["ci_hi"] < 0.0) for x in per_seed)
                med_diff = float(np.median([x["diff_pp"] for x in per_seed]))
                ci_lo = float(np.median([x["ci_lo"] for x in per_seed]))
                ci_hi = float(np.median([x["ci_hi"] for x in per_seed]))
                if all_met:
                    h4_pass_scenes += 1
                h4_checks[sc] = {
                    "n_seeds": len(per_seed),
                    "mixvpr_wrr_med": round(float(np.median([x["mixvpr_wrr"] for x in per_seed])), 2),
                    "netvlad_wrr_med": round(float(np.median([x["netvlad_wrr"] for x in per_seed])), 2),
                    "chance_emp_wrr": per_seed[0]["chance_emp_wrr"],
                    "diff_pp_med": round(med_diff, 2),
                    "ci_lo": round(ci_lo, 2),
                    "ci_hi": round(ci_hi, 2),
                    "rule_met": all_met,
                    "per_seed": per_seed,
                }
            else:
                h4_checks[sc] = {"rule_met": False, "reason": "missing_p3"}
    h4_verdict = "SUPPORTED" if h4_pass_scenes == len(SCENES) else ("PARTIAL" if h4_pass_scenes > 0 else "NOT SUPPORTED")

    # ---- H5: At SR 0.90, full72 edge DC loss > 2x uniform DC loss AND half144 reduces edge loss >= 30% relative ----
    h5_checks: dict[str, Any] = {}
    h5_all_pass = True
    for sc in SCENES:
        rows_sc = [r for r in energy["noon_mismatch"] if r["site"] == sc and abs(float(r["optical_sr"]) - 0.90) < 1e-6]
        unif72 = next(r for r in rows_sc if r["topology"] == "full72" and r["pattern"] == "uniform_dust")
        edge72 = next(r for r in rows_sc if r["topology"] == "full72" and r["pattern"] == "edge_deposit")
        edge144 = next(r for r in rows_sc if r["topology"] == "half144" and r["pattern"] == "edge_deposit")
        ratio_vs_unif = edge72["dc_loss_pct"] / max(1e-6, unif72["dc_loss_pct"])
        rel_red_144 = 100.0 * (edge72["dc_loss_pct"] - edge144["dc_loss_pct"]) / max(1e-6, edge72["dc_loss_pct"])
        met = bool(ratio_vs_unif > 2.0 and rel_red_144 >= 30.0)
        if not met:
            h5_all_pass = False
        h5_checks[sc] = {
            "full72_uniform_dc_loss_pct": unif72["dc_loss_pct"],
            "full72_edge_dc_loss_pct": edge72["dc_loss_pct"],
            "half144_edge_dc_loss_pct": edge144["dc_loss_pct"],
            "edge_to_uniform_ratio": round(ratio_vs_unif, 3),
            "half144_relative_reduction_pct": round(rel_red_144, 2),
            "rule_met": met,
        }
    h5_verdict = "SUPPORTED" if h5_all_pass else "NOT SUPPORTED"

    verdicts = {
        "commit": commit,
        "phase_label": phase_label,
        "primary_scene": PRIMARY_SCENE,
        "secondary_scenes": list(SECONDARY_SCENES),
        "seeds": sorted(seeds) if seeds is not None else "all",
        "H1": {"label": phase_label, "verdict": h1_verdict, "primary_pass": h1_primary_pass, "scenes": h1_checks},
        "H2": {"label": phase_label, "verdict": h2_verdict, "pass_count": h2_pass_scenes, "scenes": h2_checks},
        "H3": {"label": phase_label, "verdict": h3_verdict, "pass_count": h3_pass_scenes, "scenes": h3_checks},
        "H4": {"label": phase_label, "verdict": h4_verdict, "pass_count": h4_pass_scenes, "scenes": h4_checks},
        "H5": {
            "label": phase_label,
            "verdict": h5_verdict,
            "pv_rig_status": "CALIBRATION BLOCKED: no real data",
            "scenes": h5_checks,
        },
    }
    (out_dir / "v09_verdicts.json").write_text(json.dumps(verdicts, indent=2))

    # Write clean prose summary following Section 5.6 (no bold, no em/en dashes, ranges as "a to b")
    lines = [
        f"# SolarLab v0.9 Analysis Summary ({phase_label})",
        "",
        f"Commit: {commit}",
        f"Primary scene: {PRIMARY_SCENE}. Secondary scenes: {', '.join(SECONDARY_SCENES)}.",
        f"Seeds included: {verdicts['seeds']}.",
        "Bootstrap settings: B = 2000, numpy default_rng(0), percentile 95 % CI.",
        "",
        "## Pre-registered hypothesis verdicts",
        "",
        f"- H1 ({phase_label}): {h1_verdict}. FAST-LIO2 median ATE vs KISS-ICP, ORB-SLAM3 RGB-D, and wheel+gyro (AOD 0.05).",
    ]
    for sc in SCENES:
        parts = []
        for comp, d in h1_checks[sc].items():
            if d["diff_median"] is not None:
                parts.append(
                    f"vs {comp}: diff {d['diff_median']:+.4f} m (95 % CI {d['ci_lo']:+.4f} to {d['ci_hi']:+.4f} m, "
                    f"disjoint={d['ranges_disjoint']}, met={d['rule_met']})"
                )
        lines.append(f"  - {sc}: " + "; ".join(parts))

    lines.append(f"- H2 ({phase_label}): {h2_verdict} ({h2_pass_scenes} of 3 scenes). Dust AOD 1.00 raises ORB-SLAM3 RGB-D ATE vs AOD 0.05.")
    for sc in SCENES:
        d = h2_checks[sc]
        if d["diff_median"] is not None:
            lines.append(
                f"  - {sc}: AOD 0.05 med {d['b_median']:.4f} m ({d['b_range'][0]:.4f} to {d['b_range'][1]:.4f}) vs "
                f"AOD 1.00 med {d['a_median']:.4f} m ({d['a_range'][0]:.4f} to {d['a_range'][1]:.4f}), "
                f"diff {d['diff_median']:+.4f} m (95 % CI {d['ci_lo']:+.4f} to {d['ci_hi']:+.4f} m, met={d['rule_met']})"
            )

    lines.append(f"- H3 ({phase_label}): {h3_verdict} ({h3_pass_scenes} of 3 scenes). Dust AOD 1.00 increases FAST-LIO2 ATE less than ORB-SLAM3 RGB-D.")
    for sc in SCENES:
        d = h3_checks[sc]
        if "delta_fastlio_m" in d:
            lines.append(
                f"  - {sc}: FAST-LIO2 delta {d['delta_fastlio_m']:+.4f} m vs ORB-SLAM3 RGB-D delta {d['delta_rgbd_m']:+.4f} m, "
                f"diff {d['diff_delta_m']:+.4f} m (95 % CI {d['ci_lo']:+.4f} to {d['ci_hi']:+.4f} m, met={d['rule_met']})"
            )

    lines.append(f"- H4 ({phase_label}): {h4_verdict} ({h4_pass_scenes} of 3 scenes). MixVPR WRR lower than NetVLAD WRR on Protocol 3.")
    for sc in SCENES:
        d = h4_checks.get(sc, {})
        if "mixvpr_wrr_med" in d:
            lines.append(
                f"  - {sc}: MixVPR {d['mixvpr_wrr_med']:.2f} % vs NetVLAD {d['netvlad_wrr_med']:.2f} % "
                f"(empirical chance {d['chance_emp_wrr']:.2f} %), diff {d['diff_pp_med']:+.2f} pp "
                f"(95 % CI {d['ci_lo']:+.2f} to {d['ci_hi']:+.2f} pp, met={d['rule_met']})"
            )

    lines.append(
        f"- H5 ({phase_label}): {h5_verdict} (synthetic CEC model; PV rig check: CALIBRATION BLOCKED: no real data)."
    )
    for sc in SCENES:
        d = h5_checks[sc]
        lines.append(
            f"  - {sc}: full72 uniform {d['full72_uniform_dc_loss_pct']:.2f} %, full72 edge {d['full72_edge_dc_loss_pct']:.2f} % "
            f"({d['edge_to_uniform_ratio']:.2f}x uniform), half144 edge {d['half144_edge_dc_loss_pct']:.2f} % "
            f"({d['half144_relative_reduction_pct']:.1f} % relative reduction, met={d['rule_met']})"
        )

    lines.extend([
        "",
        "## Caveats and Scope Notes",
        "",
        "- Wheel+gyro odometry uses kinematic replay with unbiased white noise and zero wheel slip; its low synthetic ATE reflects an idealized sensor assumption.",
        "- Energy ROI is an energy-only bound and excludes water, labour and capital costs.",
        "- Calibration against real rover and PV rig measurements is logged as CALIBRATION BLOCKED: no real data.",
        "- LiDAR dust extinction coefficient k_l = 0.042 is labelled ASSUMED.",
        "",
    ])
    (out_dir / "V09_summary.md").write_text("\n".join(lines))
    print("ANALYSE_V09_DONE", out_dir / "V09_summary.md", flush=True)
    return verdicts


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--slam-csv", type=Path, default=Path("results/v09/slam_runs.csv"))
    ap.add_argument("--vpr-jsons", nargs="+", type=Path, default=[Path("results/v09/vpr_benchmark_s100.json")])
    ap.add_argument("--energy-json", type=Path, default=Path("results/v09/energy/electrical_bypass_study.json"))
    ap.add_argument("--annual-csv", type=Path, default=Path("results/v09/energy_annual.csv"))
    ap.add_argument("--out-dir", type=Path, default=Path("results/analysis"))
    ap.add_argument("--seeds", nargs="*", type=int, default=None)
    ap.add_argument("--label", default="MAIN")
    args = ap.parse_args()
    seed_set = set(args.seeds) if args.seeds else None
    analyse(args.slam_csv, args.vpr_jsons, args.energy_json, args.annual_csv, args.out_dir, seed_set, args.label)
