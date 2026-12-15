"""Generate v0.9 paper tables, readable LaTeX macros (numbers.tex), and RESULTS_MACROS.md.

Reads strictly from results/v09/ and results/analysis/ (and maps/routes.py for corridor counts).
Follows Sections 5.5, 5.6, and docs/WRITING_PLAYBOOK.md section 7 & 8:
  - Readable macro names, Decimal round-half-up formatting, negatives as $-$.
  - No bold in body/cells, no em-dashes or en-dashes, ranges written as "a to b", n/a for missing.
  - Model verification checks separated into tab_model_verification.tex.
  - Energy ROI labelled "energy-only bound, excludes water, labour and capital"; no ratios above 100x.
  - No "adapted from MarsLab" captions; no unsupported deposition-mode claims.
"""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any

import numpy as np

from maps.routes import Route

MAP_ORDER = ("europe", "sand", "agri")  # primary first, then secondary
MAP_NAMES = {
    "sand": "Sand (Dubai)",
    "agri": "Agrisolar (Lake Constance)",
    "europe": "Europe (Freiburg)",
}


def git_commit_short() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True).strip()
    except Exception:
        return "unknown"


def rhu(val: float, decimals: int) -> str:
    """Round half up using Decimal, formatting negatives with $-$ for LaTeX prose compatibility."""
    q = Decimal("1") if decimals == 0 else Decimal("1." + "0" * decimals)
    d = Decimal(str(val)).quantize(q, rounding=ROUND_HALF_UP)
    s = format(d, "f")
    if s.startswith("-"):
        return "$-$" + s[1:]
    return s


def rhu_plain(val: float, decimals: int) -> str:
    q = Decimal("1") if decimals == 0 else Decimal("1." + "0" * decimals)
    return format(Decimal(str(val)).quantize(q, rounding=ROUND_HALF_UP), "f")


def median_range_ci(vals: list[float], b: int = 2000, seed: int = 0) -> dict[str, float] | None:
    arr = np.asarray([float(v) for v in vals if v is not None and np.isfinite(v)], dtype=np.float64)
    if len(arr) == 0:
        return None
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(arr), size=(b, len(arr)))
    meds = np.median(arr[idx], axis=1)
    lo, hi = np.percentile(meds, [2.5, 97.5])
    return {
        "median": float(np.median(arr)),
        "min": float(arr.min()),
        "max": float(arr.max()),
        "ci_lo": float(lo),
        "ci_hi": float(hi),
    }


def generate(v09_dir: Path, analysis_dir: Path, out_dir: Path, seeds: set[int] | None = None) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    tables_dir = out_dir / "tables"
    tables_dir.mkdir(parents=True, exist_ok=True)
    commit = git_commit_short()

    slam_rows_all = list(csv.DictReader((v09_dir / "slam_runs.csv").open()))
    slam_rows = [r for r in slam_rows_all if (seeds is None or int(r["seed"]) in seeds)]
    vpr_rows_all = list(csv.DictReader((v09_dir / "vpr_runs.csv").open()))
    vpr_rows = [r for r in vpr_rows_all if (seeds is None or int(r["seed"]) in seeds)]
    annual_rows = list(csv.DictReader((v09_dir / "energy_annual.csv").open()))
    wx = json.loads((v09_dir / "energy" / "weather_soiling.json").read_text())
    el = json.loads((v09_dir / "energy" / "electrical_bypass_study.json").read_text())
    verdicts = json.loads((analysis_dir / "v09_verdicts.json").read_text())

    route_info = {m: Route(m).corridor_summary() for m in MAP_ORDER}

    macros: list[tuple[str, str, str, str]] = []  # (name, latex_val, source, definition)

    def add_macro(name: str, val: str, source: str, desc: str) -> None:
        macros.append((name, val, source, desc))

    add_macro("vZeroNineCommit", commit, "git HEAD", "Short git commit hash of v0.9 bundle generation")

    # ---------------- TABLE 1: Scenes (corridor counts strictly from maps/routes.py, B5) ----------------
    t1 = [
        r"\begin{tabular}{@{}lrrrrrr@{}}",
        r"\toprule",
        r"Scene & Modules & Rows & Capacity (kWp) & GT Length (m) & Corridors & Emp.\ Chance WRR (\%) \\",
        r"\midrule",
    ]
    for m in MAP_ORDER:
        wm = wx["maps"][m]
        ri = route_info[m]
        cap_name = m.capitalize()
        add_macro(f"scene{cap_name}Corridors", str(ri["n_corridors"]), "maps/routes.py", f"Traversed corridor count on {m}")
        add_macro(f"scene{cap_name}RouteLenM", rhu(ri["route_length_m"], 1), "maps/routes.py", f"Ground-truth trajectory length (m) on {m}")
        add_macro(f"scene{cap_name}ChanceWrrPct", rhu(ri["empirical_chance_wrr_pct"], 1), "maps/routes.py", f"Empirical corridor chance WRR (%) on {m}")
        add_macro(f"scene{cap_name}DailyDcKwh", rhu(wm["daily_clean_dc_kwh"], 1), "results/v09/energy/weather_soiling.json", f"Equinox (2027-03-20) daily clean DC (kWh) on {m}")
        add_macro(f"scene{cap_name}SpecYield", rhu(wm["specific_yield_kwh_kwp"], 2), "results/v09/energy/weather_soiling.json", f"Equinox specific yield (kWh/kWp) on {m}")
        t1.append(
            f"{MAP_NAMES[m]} & {wm['panels']:,} & {wm['rows']} & {rhu_plain(wm['installed_kwp'], 1)} & "
            f"{rhu_plain(ri['route_length_m'], 1)} & {ri['n_corridors']} & {rhu_plain(ri['empirical_chance_wrr_pct'], 1)} \\\\"
        )
    t1.extend([r"\bottomrule", r"\end{tabular}"])
    (tables_dir / "tab_scenes.tex").write_text("\n".join(t1) + "\n")

    # ---------------- TABLE 2: Multi-Scene SLAM (MAIN, medians, ranges, 95% CIs, separate processed/tracked) ----------------
    t2 = [
        r"\begin{tabular}{@{}lllccccccc@{}}",
        r"\toprule",
        r"Scene & Method & AOD & Med.\ ATE (m) & Range (m) & 95\% CI (m) & Med.\ RPE (m) & Tracked (\%) & Processed (\%) \\",
        r"\midrule",
    ]
    method_order = [
        ("fast_lio2", "FAST-LIO2", ("0.05", "0.45", "1.00")),
        ("kiss_icp", "KISS-ICP", ("0.05", "0.45", "1.00")),
        ("orb_rgbd", "ORB-SLAM3 RGB-D", ("0.05", "1.00")),
        ("orb_mono", "ORB-SLAM3 Mono", ("0.05", "1.00")),
        ("wheel_gyro", "Wheel+Gyro (200 Hz)", ("0.05",)),
    ]
    meth_macro_tag = {
        "fast_lio2": "Fastlio",
        "kiss_icp": "Kissicp",
        "orb_rgbd": "OrbRgbd",
        "orb_mono": "OrbMono",
        "wheel_gyro": "WheelGyro",
    }
    aod_macro_tag = {"0.05": "Clean", "0.45": "ModDust", "1.00": "HighDust"}

    for idx_m, m in enumerate(MAP_ORDER):
        for mk, mlbl, aods in method_order:
            for aod in aods:
                grp = [r for r in slam_rows if r["scene"] == m and r["method"] == mk and f"{float(r['aod']):.2f}" == aod]
                if not grp:
                    continue
                ates = [float(x["ate_m"]) for x in grp if x["ate_m"] not in ("", "None", None)]
                rpes = [float(x["rpe_m"]) for x in grp if x["rpe_m"] not in ("", "None", None)]
                trks = [float(x["tracked_pct"]) for x in grp if x["tracked_pct"] not in ("", "None", None)]
                procs = [float(x["processed_pct"]) for x in grp if x["processed_pct"] not in ("", "None", None)]
                st = median_range_ci(ates)
                rpe_med = float(np.median(rpes)) if rpes else None
                trk_med = float(np.median(trks)) if trks else 0.0
                proc_med = float(np.median(procs)) if procs else 0.0

                mtag = f"slam{m.capitalize()}{meth_macro_tag[mk]}{aod_macro_tag[aod]}"
                if st is not None:
                    add_macro(f"{mtag}AteMed", rhu(st["median"], 3), "results/v09/slam_runs.csv", f"Median ATE (m) for {m} {mk} AOD {aod}")
                    add_macro(f"{mtag}AteLo", rhu(st["ci_lo"], 3), "results/v09/slam_runs.csv", f"95% CI low ATE (m) for {m} {mk} AOD {aod}")
                    add_macro(f"{mtag}AteHi", rhu(st["ci_hi"], 3), "results/v09/slam_runs.csv", f"95% CI high ATE (m) for {m} {mk} AOD {aod}")
                    ate_s = rhu_plain(st["median"], 3)
                    rng_s = f"{rhu_plain(st['min'], 3)} to {rhu_plain(st['max'], 3)}"
                    ci_s = f"{rhu_plain(st['ci_lo'], 3)} to {rhu_plain(st['ci_hi'], 3)}"
                else:
                    ate_s = rng_s = ci_s = "n/a"
                rpe_s = rhu_plain(rpe_med, 3) if rpe_med is not None else "n/a"
                t2.append(
                    f"{MAP_NAMES[m]} & {mlbl} & {aod} & {ate_s} & {rng_s} & {ci_s} & {rpe_s} & "
                    f"{rhu_plain(trk_med, 1)} & {rhu_plain(proc_med, 1)} \\\\"
                )
        if idx_m < len(MAP_ORDER) - 1:
            t2.append(r"\midrule")
    t2.extend([r"\bottomrule", r"\end{tabular}"])
    (tables_dir / "tab_slam.tex").write_text("\n".join(t2) + "\n")

    # ---------------- TABLE 3: VPR Benchmark (Protocols 1, 2, 3 with empirical chance WRR) ----------------
    t3 = [
        r"\begin{tabular}{@{}llccccccc@{}}",
        r"\toprule",
        r"Scene (Emp.\ Chance) & Method & P1 R@1 & P1 WRR & P2 R@1 & P2 WRR & P3 R@1 & P3 WRR \\",
        r"\midrule",
    ]
    for idx_m, m in enumerate(MAP_ORDER):
        ch = route_info[m]["empirical_chance_wrr_pct"]
        for mk, mlbl in [("netvlad", "NetVLAD"), ("mixvpr", "MixVPR"), ("boq", "BoQ"), ("thumb", "Thumbnail")]:
            vals_p = {}
            for p_key in ("day_lowsun", "clean_dust", "rev_lat05"):
                grp = [r for r in vpr_rows if r["scene"] == m and r["protocol"] == p_key and r["method"] == mk]
                if grp:
                    vals_p[p_key] = (
                        float(np.median([float(x["r1"]) for x in grp])),
                        float(np.median([float(x["wrr_pct"]) for x in grp])),
                    )
                else:
                    vals_p[p_key] = (None, None)
            if vals_p["rev_lat05"][1] is not None:
                add_macro(
                    f"vpr{m.capitalize()}PThree{mlbl}Wrr",
                    rhu(vals_p["rev_lat05"][1], 1),
                    "results/v09/vpr_runs.csv",
                    f"Protocol 3 WRR (%) for {mlbl} on {m}",
                )
                add_macro(
                    f"vpr{m.capitalize()}PThree{mlbl}ROne",
                    rhu(vals_p["rev_lat05"][0], 1),
                    "results/v09/vpr_runs.csv",
                    f"Protocol 3 Recall@1 (%) for {mlbl} on {m}",
                )
            def fv(x: float | None) -> str:
                return "n/a" if x is None else rhu_plain(x, 1)
            t3.append(
                f"{MAP_NAMES[m]} ({rhu_plain(ch, 1)}\\%) & {mlbl} & "
                f"{fv(vals_p['day_lowsun'][0])} & {fv(vals_p['day_lowsun'][1])} & "
                f"{fv(vals_p['clean_dust'][0])} & {fv(vals_p['clean_dust'][1])} & "
                f"{fv(vals_p['rev_lat05'][0])} & {fv(vals_p['rev_lat05'][1])} \\\\"
            )
        if idx_m < len(MAP_ORDER) - 1:
            t3.append(r"\midrule")
    t3.extend([r"\bottomrule", r"\end{tabular}"])
    (tables_dir / "tab_vpr.tex").write_text("\n".join(t3) + "\n")

    # ---------------- TABLE 4: Bypass-Diode Mismatch (H5, SR=0.90 & 0.75) & Generated Payback (min) ----------------
    t4 = [
        r"\begin{tabular}{@{}lllcccccc@{}}",
        r"\toprule",
        r"Site & Topology & Pattern & SR & DC Loss (\%) & Mult. & Bypass & 7d AC Gain (kWh) & Payback (min) \\",
        r"\midrule",
    ]
    w7_map = {(r["site"], r["topology"], r["pattern"], float(r["optical_sr"])): r for r in el["wash_gain_7d"]}
    pat_lbl = {"uniform_dust": "Uniform", "substring_patch": "One-substring", "edge_deposit": "Lower-edge"}
    for idx_s, s in enumerate(MAP_ORDER):
        rows_s = [r for r in el["noon_mismatch"] if r["site"] == s and r["pattern"] != "clean"]
        for r in rows_s:
            sr_f = float(r["optical_sr"])
            w7 = w7_map[(s, r["topology"], r["pattern"], sr_f)]
            if abs(sr_f - 0.90) < 1e-6 and r["pattern"] in ("uniform_dust", "edge_deposit"):
                ptag = "Unif" if r["pattern"] == "uniform_dust" else "Edge"
                ttag = "Full" if r["topology"] == "full72" else "Half"
                add_macro(
                    f"bypass{s.capitalize()}{ttag}{ptag}SrNinetyLossPct",
                    rhu(r["dc_loss_pct"], 1),
                    "results/v09/energy/electrical_bypass_study.json",
                    f"SR 0.90 noon DC loss (%) for {s} {r['topology']} {r['pattern']}",
                )
                add_macro(
                    f"payback{s.capitalize()}{ttag}{ptag}SrNinetyMin",
                    rhu(w7["payback_sun_minutes"], 1),
                    "results/v09/energy/electrical_bypass_study.json",
                    f"Generated sun-minute payback at SR 0.90 for {s} {r['topology']} {r['pattern']}",
                )
            t4.append(
                f"{MAP_NAMES[s]} & {r['topology']} & {pat_lbl[r['pattern']]} & {rhu_plain(sr_f, 2)} & "
                f"{rhu_plain(r['dc_loss_pct'], 1)} & {rhu_plain(r['mismatch_multiplier'], 2)} & "
                f"{r['bypass_active']}/{r['bypass_total']} & {rhu_plain(w7['gain_7d_ac_kwh'], 1)} & "
                f"{rhu_plain(w7['payback_sun_minutes'], 1)} \\\\"
            )
        if idx_s < len(MAP_ORDER) - 1:
            t4.append(r"\midrule")
    t4.extend([r"\bottomrule", r"\end{tabular}"])
    (tables_dir / "tab_bypass.tex").write_text("\n".join(t4) + "\n")

    # ---------------- TABLE 5: Annual PVGIS TMY Energy Bound (energy-only bound, no ratios > 100x) ----------------
    t5 = [
        r"\begin{tabular}{@{}lllrrrrr@{}}",
        r"\toprule",
        r"Site & Topology & Pattern & Rate (\%/d) & Clean AC (kWh) & Recovered AC (kWh) & Wash Cost (kWh) & Net Bound (kWh) \\",
        r"\midrule",
    ]
    for r in annual_rows:
        s = r["site"]
        ptag = "Unif" if r["pattern"] == "uniform_dust" else "Edge"
        ttag = "Full" if r["topology"] == "full72" else "Half"
        add_macro(
            f"annual{s.capitalize()}{ttag}{ptag}RecKwh",
            rhu(float(r["annual_recovered_ac_kwh"]), 1),
            "results/v09/energy_annual.csv",
            f"Annual TMY recovered AC (kWh, energy-only bound) for {s} {r['topology']} {r['pattern']}",
        )
        t5.append(
            f"{MAP_NAMES[s]} & {r['topology']} & {pat_lbl[r['pattern']]} & "
            f"{rhu_plain(float(r['soiling_rate_day']) * 100.0, 2)} & "
            f"{rhu_plain(float(r['annual_clean_ac_kwh']), 1)} & "
            f"{rhu_plain(float(r['annual_recovered_ac_kwh']), 1)} & "
            f"{rhu_plain(float(r['wash_cost_kwh']), 2)} & "
            f"{rhu_plain(float(r['net_kwh']), 1)} \\\\"
        )
    t5.extend([r"\bottomrule", r"\end{tabular}"])
    (tables_dir / "tab_annual_energy.tex").write_text("\n".join(t5) + "\n")

    # ---------------- TABLE 6: Model Verification (Section 5.5, separated from findings!) ----------------
    t6 = [
        r"\begin{tabular}{@{}lrrrr@{}}",
        r"\toprule",
        r"Scene & Max Mass Error (kg) & Mechanical Wash Recovery (\%) & 60 min Rain 15 mm/h (\%) & B3 Daily DC Rel.\ Diff. \\",
        r"\midrule",
    ]
    b3_diff = wx["meta"].get("b3_rel_diff", 0.0)
    for m in MAP_ORDER:
        wm = wx["maps"][m]
        dp = wm["dust_pulse_summary"]
        r15 = wm["rain_wash"]["15"][-1]["recovered_pct"]
        wash_s = "100.0" if dp["full_wash_restored"] else "Partial"
        t6.append(
            f"{MAP_NAMES[m]} & {dp['max_mass_conservation_error_kg']:.2e} & {wash_s} & {rhu_plain(r15, 1)} & "
            f"{b3_diff:.1e} \\\\"
        )
    t6.extend([r"\bottomrule", r"\end{tabular}"])
    (tables_dir / "tab_model_verification.tex").write_text("\n".join(t6) + "\n")

    # Add H1..H5 verdict macros
    for hk in ("H1", "H2", "H3", "H4", "H5"):
        add_macro(f"verdict{hk}", verdicts[hk]["verdict"], "results/analysis/v09_verdicts.json", f"Pre-registered verdict for {hk}")

    # Write numbers.tex and RESULTS_MACROS.md
    num_lines = [
        f"% Auto-generated by maps/paper_tables.py from results/v09 (commit {commit}).",
        "% Do not edit by hand. Every number is rounded half up via Decimal.",
    ]
    md_lines = [
        "# SolarLab v0.9 Generated Macros (RESULTS_MACROS.md)",
        "",
        f"Source commit: {commit}",
        "Rounding: Decimal round-half-up. No hand-typed numbers.",
        "",
        "| Macro | Value | Source File | Definition |",
        "|---|---|---|---|",
    ]
    for name, val, src, desc in macros:
        num_lines.append(f"\\newcommand{{\\{name}}}{{{val}}}")
        md_lines.append(f"| `\\{name}` | `{val}` | `{src}` | {desc} |")

    (out_dir / "numbers.tex").write_text("\n".join(num_lines) + "\n")
    (out_dir / "RESULTS_MACROS.md").write_text("\n".join(md_lines) + "\n")
    print(f"TABLES_AND_MACROS_OK out={out_dir} macros={len(macros)}", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--v09-dir", type=Path, default=Path("results/v09"))
    ap.add_argument("--analysis-dir", type=Path, default=Path("results/analysis"))
    ap.add_argument("--out-dir", type=Path, default=Path("results/bundle"))
    ap.add_argument("--seeds", nargs="*", type=int, default=None)
    args = ap.parse_args()
    generate(args.v09_dir, args.analysis_dir, args.out_dir, set(args.seeds) if args.seeds else None)
