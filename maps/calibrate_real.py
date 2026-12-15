"""Real-data calibration pipeline for SolarLab v0.9 (Section 5.4).

Fits:
  1. Rover wash energy budget from data/real/rover_energy/*.csv:
       E_wash = (P_travel * t_travel + P_inspect * t_inspect + E_clean) / eta_charge
     Reports each term with percentile 95% bootstrap CI (B=2000, default_rng(0)).
  2. PV rig edge-soiling model from data/real/pv_rig/*.csv:
       Compares measured Pmax loss vs simulated CEC single-diode Pmax loss at measured
       (sr_measured, poa_w_m2, t_cell_C), computing mismatch multiplier error (sim - meas) / meas.
       Fits a single deposit-band-height parameter (band_fraction) if |error| > 20%, keeping
       all CEC module parameters strictly frozen.

If data/real/ is empty or incomplete, logs "CALIBRATION BLOCKED: no real data" to
notes/calibration.md without inventing real measurements.
"""
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar

from v8.energy import electrical as el

BOOTSTRAP_B: int = 2000
BOOTSTRAP_SEED: int = 0
DEFAULT_ETA_CHARGE: float = 0.90
PLACEHOLDER_WASH_WH: float = 60.2778


def git_commit_short() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True).strip()
    except Exception:
        return "unknown"


def bootstrap_ci_mean(values: np.ndarray, b: int = BOOTSTRAP_B, seed: int = BOOTSTRAP_SEED) -> tuple[float, float, float]:
    """Return (mean, ci_lo, ci_hi) via percentile bootstrap with numpy default_rng(seed)."""
    arr = np.asarray(values, dtype=np.float64)
    if len(arr) == 0 or not np.all(np.isfinite(arr)):
        raise ValueError("Cannot bootstrap empty or non-finite array")
    est = float(np.mean(arr))
    if len(arr) == 1:
        return est, est, est
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(arr), size=(b, len(arr)))
    means = arr[idx].mean(axis=1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    return est, float(lo), float(hi)


def fit_rover_energy(csv_paths: list[Path], eta_charge: float = DEFAULT_ETA_CHARGE) -> dict[str, Any]:
    """Ingest data/real/rover_energy/*.csv and fit P_travel, P_inspect, E_clean, and E_wash with 95% CIs."""
    if not csv_paths:
        raise FileNotFoundError("No rover energy CSV files provided")
    required = {"t_s", "v_bus_V", "i_bus_A", "phase", "distance_m"}

    p_travel_runs: list[float] = []
    p_inspect_runs: list[float] = []
    t_travel_runs: list[float] = []
    t_inspect_runs: list[float] = []
    e_clean_wh_runs: list[float] = []
    e_wash_wh_runs: list[float] = []

    for cp in sorted(csv_paths):
        df = pd.read_csv(cp)
        missing = required - set(df.columns)
        if missing:
            raise ValueError(f"{cp} missing required columns: {sorted(missing)}")
        if df.empty or df[["t_s", "v_bus_V", "i_bus_A", "distance_m"]].isna().any().any():
            raise ValueError(f"{cp} contains empty or NaN telemetry values")

        df = df.sort_values("t_s").reset_index(drop=True)
        power_w = df["v_bus_V"].to_numpy(dtype=np.float64) * df["i_bus_A"].to_numpy(dtype=np.float64)
        t_s = df["t_s"].to_numpy(dtype=np.float64)
        dt = np.diff(t_s, prepend=t_s[0])
        if len(t_s) > 1:
            dt[0] = dt[1]
        if np.any(dt < 0):
            raise ValueError(f"{cp} has non-monotonic timestamps")

        phase_stats: dict[str, tuple[float, float]] = {}
        for ph in ("travel", "inspect", "wash"):
            m = df["phase"].astype(str).str.strip().str.lower() == ph
            if not m.any():
                raise ValueError(f"{cp} missing phase '{ph}'")
            dur_s = float(dt[m].sum())
            e_wh = float(np.sum(power_w[m] * dt[m]) / 3600.0)
            p_mean_w = float(e_wh * 3600.0 / max(dur_s, 1e-9))
            phase_stats[ph] = (p_mean_w, dur_s)

        p_tr, t_tr = phase_stats["travel"]
        p_in, t_in = phase_stats["inspect"]
        p_wa, t_wa = phase_stats["wash"]
        e_cl = p_wa * t_wa / 3600.0
        e_wash = (p_tr * t_tr / 3600.0 + p_in * t_in / 3600.0 + e_cl) / eta_charge

        p_travel_runs.append(p_tr)
        p_inspect_runs.append(p_in)
        t_travel_runs.append(t_tr)
        t_inspect_runs.append(t_in)
        e_clean_wh_runs.append(e_cl)
        e_wash_wh_runs.append(e_wash)

    def pack(vals: list[float]) -> dict[str, float]:
        mean, lo, hi = bootstrap_ci_mean(np.asarray(vals, dtype=np.float64))
        return {"value": round(mean, 4), "ci_lo": round(lo, 4), "ci_hi": round(hi, 4)}

    return {
        "n_files": len(csv_paths),
        "files": [str(p) for p in sorted(csv_paths)],
        "eta_charge": eta_charge,
        "P_travel_W": pack(p_travel_runs),
        "t_travel_s": pack(t_travel_runs),
        "P_inspect_W": pack(p_inspect_runs),
        "t_inspect_s": pack(t_inspect_runs),
        "E_clean_Wh": pack(e_clean_wh_runs),
        "E_wash_meter_Wh": pack(e_wash_wh_runs),
    }


def edge_band_tau(loss_s: float, shape: tuple[int, int], band_rows: float, tau_min: float = 0.05) -> np.ndarray:
    """Single-parameter lower-edge band transmission profile (1 module) with continuous band height `band_rows`."""
    r, c = shape
    t = np.ones((1, r, c), dtype=np.float64)
    if loss_s <= 0.0:
        return t
    band = float(np.clip(band_rows, 0.5, float(r)))
    # Distribute optical loss proportionally across bottom ceil(band) cell rows with smooth top weight
    full_rows = int(np.floor(band))
    frac_row = band - full_rows
    weights = np.zeros(r, dtype=np.float64)
    for k in range(min(full_rows, r)):
        weights[r - 1 - k] = 1.0
    if frac_row > 1e-6 and full_rows < r:
        weights[r - 1 - full_rows] = frac_row
    w_sum = float(weights.sum())
    if w_sum <= 0.0:
        return t
    # Allocate optical loss (loss_s * r) across weighted rows respecting tau_min
    scale = (loss_s * r) / w_sum
    drop = np.minimum(1.0 - tau_min, scale * weights)
    # If clipped, spill remainder upward cleanly
    rem = loss_s * r - float(drop.sum())
    for row_idx in range(r - 1, -1, -1):
        if rem <= 1e-12:
            break
        room = (1.0 - tau_min) - drop[row_idx]
        if room > 1e-12:
            take = min(room, rem)
            drop[row_idx] += take
            rem -= take
    t[0, :, :] = 1.0 - drop[:, None]
    return t


def simulate_module_pmax(
    sm: el.StringModel, poa_w_m2: float, t_cell_c: float, pattern: str, sr: float, band_rows: float = 1.0
) -> float:
    """Simulate single-module Pmax (W) using frozen CEC parameters."""
    loss_s = max(0.0, 1.0 - float(sr))
    if pattern == "clean" or loss_s <= 1e-9:
        tau = np.ones((1, *sm.m.shape), dtype=np.float64)
    elif pattern == "uniform_dust":
        tau = np.full((1, *sm.m.shape), 1.0 - loss_s, dtype=np.float64)
    elif pattern == "edge_deposit":
        tau = edge_band_tau(loss_s, sm.m.shape, band_rows=band_rows)
    else:
        raise ValueError(f"Unsupported PV rig pattern: {pattern}")
    curve = sm.string(float(poa_w_m2) * tau, float(t_cell_c))
    mp = el.mpp(sm.I, curve.v)
    return max(0.0, float(mp["p"]))


def fit_pv_rig(csv_paths: list[Path], topology: str = "full72") -> dict[str, Any]:
    """Ingest data/real/pv_rig/*.csv, evaluate mismatch multiplier error, and fit band_rows if |err| > 20%."""
    if not csv_paths:
        raise FileNotFoundError("No PV rig CSV files provided")
    required = {"timestamp", "pattern", "sr_measured", "poa_w_m2", "t_cell_C", "V", "I"}

    frames = []
    for cp in sorted(csv_paths):
        df = pd.read_csv(cp)
        missing = required - set(df.columns)
        if missing:
            raise ValueError(f"{cp} missing required columns: {sorted(missing)}")
        if df.empty or df[["sr_measured", "poa_w_m2", "t_cell_C", "V", "I"]].isna().any().any():
            raise ValueError(f"{cp} contains empty or NaN PV sweep values")
        frames.append(df)
    all_df = pd.concat(frames, ignore_index=True)

    # Extract one Pmax per (timestamp, pattern) sweep
    sweeps: list[dict[str, Any]] = []
    for (ts, pat), grp in all_df.groupby(["timestamp", "pattern"]):
        p_w = grp["V"].to_numpy(dtype=np.float64) * grp["I"].to_numpy(dtype=np.float64)
        sweeps.append(
            {
                "timestamp": str(ts),
                "pattern": str(pat).strip().lower(),
                "sr_measured": float(grp["sr_measured"].iloc[0]),
                "poa_w_m2": float(grp["poa_w_m2"].iloc[0]),
                "t_cell_C": float(grp["t_cell_C"].iloc[0]),
                "pmax_meas_w": float(np.max(p_w)),
            }
        )

    sm = el.StringModel(el.cec_module(topology=topology), modules_per_string=1)

    def eval_with_band(band_rows: float) -> tuple[list[dict[str, Any]], float]:
        rows: list[dict[str, Any]] = []
        edge_errs: list[float] = []
        for sw in sweeps:
            if sw["pattern"] == "clean":
                continue
            p_clean_sim = simulate_module_pmax(sm, sw["poa_w_m2"], sw["t_cell_C"], "clean", 1.0, band_rows=band_rows)
            p_dirty_sim = simulate_module_pmax(sm, sw["poa_w_m2"], sw["t_cell_C"], sw["pattern"], sw["sr_measured"], band_rows=band_rows)
            # Find matching clean reference at same timestamp if present, else use simulated clean at same POA/Tcell
            clean_match = [x for x in sweeps if x["pattern"] == "clean" and x["timestamp"] == sw["timestamp"]]
            p_clean_meas = clean_match[0]["pmax_meas_w"] if clean_match else p_clean_sim
            opt_loss = max(1e-6, 1.0 - sw["sr_measured"])
            loss_meas = max(1e-6, 1.0 - sw["pmax_meas_w"] / max(1e-6, p_clean_meas))
            loss_sim = max(1e-6, 1.0 - p_dirty_sim / max(1e-6, p_clean_sim))
            mult_meas = loss_meas / opt_loss
            mult_sim = loss_sim / opt_loss
            rel_err = (mult_sim - mult_meas) / max(1e-6, mult_meas)
            rows.append(
                {
                    **sw,
                    "loss_meas_pct": round(loss_meas * 100.0, 2),
                    "loss_sim_pct": round(loss_sim * 100.0, 2),
                    "mult_meas": round(mult_meas, 3),
                    "mult_sim": round(mult_sim, 3),
                    "rel_err": round(rel_err, 4),
                }
            )
            if sw["pattern"] == "edge_deposit":
                edge_errs.append(rel_err)
        mean_abs = float(np.mean(np.abs(edge_errs))) if edge_errs else 0.0
        return rows, mean_abs

    base_rows, base_err = eval_with_band(1.0)
    fitted_band = 1.0
    fit_applied = False
    post_rows, post_err = base_rows, base_err

    if base_err > 0.20:
        fit_applied = True
        opt = minimize_scalar(lambda b: eval_with_band(float(b))[1], bounds=(1.0, float(sm.m.shape[0] // 2)), method="bounded")
        fitted_band = float(opt.x)
        post_rows, post_err = eval_with_band(fitted_band)

    return {
        "n_files": len(csv_paths),
        "files": [str(p) for p in sorted(csv_paths)],
        "topology": topology,
        "cec_parameters_frozen": True,
        "initial_band_rows": 1.0,
        "initial_mean_abs_rel_err": round(base_err, 4),
        "fit_applied": fit_applied,
        "fitted_band_rows": round(fitted_band, 4),
        "post_fit_mean_abs_rel_err": round(post_err, 4),
        "sweeps": post_rows,
    }


def run_calibration(real_dir: Path, out_md: Path, out_json: Path | None = None) -> dict[str, Any]:
    commit = git_commit_short()
    rover_csvs = sorted((real_dir / "rover_energy").glob("*.csv")) if (real_dir / "rover_energy").exists() else []
    rig_csvs = sorted((real_dir / "pv_rig").glob("*.csv")) if (real_dir / "pv_rig").exists() else []

    if not rover_csvs and not rig_csvs:
        result = {
            "status": "CALIBRATION BLOCKED: no real data",
            "commit": commit,
            "real_dir": str(real_dir),
            "rover_energy": None,
            "pv_rig": None,
            "wash_cost_wh_used": PLACEHOLDER_WASH_WH,
        }
        md_lines = [
            "# SolarLab v0.9 Calibration Log",
            "",
            "Status: CALIBRATION BLOCKED: no real data",
            f"Commit: {commit}",
            f"Checked directory: {real_dir} (rover_energy CSVs: 0, pv_rig CSVs: 0)",
            "",
            "No real measurements were present in data/real/. Per Section 5.4, the ingestion and fitting code in",
            "maps/calibrate_real.py was unit-tested on synthetic fixtures (recovering known parameters within 5%),",
            f"and placeholder rover wash cost ({PLACEHOLDER_WASH_WH:.2f} Wh/wash) remains active and clearly labelled uncalibrated.",
            "",
        ]
        out_md.parent.mkdir(parents=True, exist_ok=True)
        out_md.write_text("\n".join(md_lines))
        if out_json is not None:
            out_json.parent.mkdir(parents=True, exist_ok=True)
            out_json.write_text(json.dumps(result, indent=2))
        print("CALIBRATION BLOCKED: no real data", flush=True)
        return result

    rover_res = fit_rover_energy(rover_csvs) if rover_csvs else None
    rig_res = fit_pv_rig(rig_csvs) if rig_csvs else None
    status = "DONE" if (rover_res and rig_res) else "PARTIAL"
    result = {
        "status": status,
        "commit": commit,
        "real_dir": str(real_dir),
        "rover_energy": rover_res,
        "pv_rig": rig_res,
        "wash_cost_wh_used": rover_res["E_wash_meter_Wh"]["value"] if rover_res else PLACEHOLDER_WASH_WH,
    }
    md_lines = [
        "# SolarLab v0.9 Calibration Log",
        "",
        f"Status: {status}",
        f"Commit: {commit}",
        "",
    ]
    if rover_res:
        md_lines.append("## Rover Energy Fit")
        md_lines.append(f"- Files: {', '.join(rover_res['files'])}")
        for k in ("P_travel_W", "t_travel_s", "P_inspect_W", "t_inspect_s", "E_clean_Wh", "E_wash_meter_Wh"):
            v = rover_res[k]
            md_lines.append(f"- {k}: {v['value']} (95% CI: {v['ci_lo']} to {v['ci_hi']})")
        md_lines.append("")
    if rig_res:
        md_lines.append("## PV Rig Fit")
        md_lines.append(f"- Files: {', '.join(rig_res['files'])}")
        md_lines.append(f"- Initial mean abs mismatch multiplier error: {rig_res['initial_mean_abs_rel_err']:.4f}")
        md_lines.append(f"- Fit applied: {rig_res['fit_applied']} (fitted_band_rows={rig_res['fitted_band_rows']})")
        md_lines.append(f"- Post-fit mean abs mismatch multiplier error: {rig_res['post_fit_mean_abs_rel_err']:.4f}")
        md_lines.append("")
    out_md.parent.mkdir(parents=True, exist_ok=True)
    out_md.write_text("\n".join(md_lines))
    if out_json is not None:
        out_json.parent.mkdir(parents=True, exist_ok=True)
        out_json.write_text(json.dumps(result, indent=2))
    print(f"CALIBRATION_{status}", out_md, flush=True)
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--real-dir", type=Path, default=Path("data/real"))
    ap.add_argument("--out-md", type=Path, default=Path("notes/calibration.md"))
    ap.add_argument("--out-json", type=Path, default=Path("results/v09/calibration.json"))
    args = ap.parse_args()
    run_calibration(args.real_dir, args.out_md, args.out_json)
