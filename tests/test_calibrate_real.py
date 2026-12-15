"""Unit tests for maps/calibrate_real.py on synthetic fixtures (Section 5.4 and Section 8)."""
from __future__ import annotations

import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

from maps.calibrate_real import fit_pv_rig, fit_rover_energy, simulate_module_pmax
from v8.energy import electrical as el


def test_rover_energy_fit_recovers_known_params_within_5pct() -> None:
    rng = np.random.default_rng(42)
    true_p_travel = 92.0
    true_p_inspect = 64.0
    true_e_clean_wh = 42.0
    eta = 0.90
    t_travel, t_inspect, t_wash = 60.0, 120.0, 90.0
    true_p_wash = true_e_clean_wh * 3600.0 / t_wash
    true_e_wash = (true_p_travel * t_travel / 3600.0 + true_p_inspect * t_inspect / 3600.0 + true_e_clean_wh) / eta

    with tempfile.TemporaryDirectory() as td:
        paths = []
        for run_i in range(12):
            rows = []
            t = 0.0
            for ph, p_true, dur in [("travel", true_p_travel, t_travel), ("inspect", true_p_inspect, t_inspect), ("wash", true_p_wash, t_wash)]:
                n = int(dur)
                for _ in range(n):
                    v = 24.0 + float(rng.normal(0.0, 0.05))
                    p = p_true * (1.0 + float(rng.normal(0.0, 0.02)))
                    rows.append({"t_s": t, "v_bus_V": v, "i_bus_A": p / v, "phase": ph, "distance_m": t * 0.5})
                    t += 1.0
            fp = Path(td) / f"run_{run_i:02d}.csv"
            pd.DataFrame(rows).to_csv(fp, index=False)
            paths.append(fp)

        res = fit_rover_energy(paths, eta_charge=eta)
        assert abs(res["P_travel_W"]["value"] - true_p_travel) / true_p_travel < 0.05
        assert abs(res["P_inspect_W"]["value"] - true_p_inspect) / true_p_inspect < 0.05
        assert abs(res["E_clean_Wh"]["value"] - true_e_clean_wh) / true_e_clean_wh < 0.05
        assert abs(res["E_wash_meter_Wh"]["value"] - true_e_wash) / true_e_wash < 0.05
        assert res["E_wash_meter_Wh"]["ci_lo"] <= true_e_wash <= res["E_wash_meter_Wh"]["ci_hi"]


def test_pv_rig_fit_recovers_band_height_within_5pct() -> None:
    """Generate synthetic PV rig I-V sweeps with true band_rows = 2.5 and verify fit recovers it within 5%."""
    sm = el.StringModel(el.cec_module(topology="full72"), modules_per_string=1)
    true_band = 2.5
    with tempfile.TemporaryDirectory() as td:
        rows = []
        for ts, poa, tc, sr in [("2026-12-01T12:00:00", 900.0, 48.0, 0.90), ("2026-12-01T12:15:00", 860.0, 46.0, 0.85)]:
            for pat, eff_sr in [("clean", 1.0), ("edge_deposit", sr)]:
                pmax = simulate_module_pmax(sm, poa, tc, pat, eff_sr, band_rows=true_band)
                # Build synthetic 3-point sweep whose max(V*I) equals pmax exactly
                v_mp = 38.0
                i_mp = pmax / v_mp
                for v_pt, i_pt in [(0.0, i_mp * 1.05), (v_mp, i_mp), (45.0, 0.0)]:
                    rows.append(
                        {
                            "timestamp": ts,
                            "pattern": pat,
                            "sr_measured": eff_sr,
                            "poa_w_m2": poa,
                            "t_cell_C": tc,
                            "V": v_pt,
                            "I": i_pt,
                        }
                    )
        fp = Path(td) / "rig_01.csv"
        pd.DataFrame(rows).to_csv(fp, index=False)
        res = fit_pv_rig([fp], topology="full72")
        assert res["cec_parameters_frozen"] is True
        assert res["fit_applied"] is True
        assert abs(res["fitted_band_rows"] - true_band) / true_band < 0.05
        assert res["post_fit_mean_abs_rel_err"] < 0.02


if __name__ == "__main__":
    test_rover_energy_fit_recovers_known_params_within_5pct()
    test_pv_rig_fit_recovers_band_height_within_5pct()
    print("ALL_CALIBRATION_TESTS_PASS")
