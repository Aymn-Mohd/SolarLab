"""Unit tests for SolarLab v0.9 energy fixes: B1 (equinox geometry), B2 (monotonicity), B3 (equality), B6 (payback)."""
from __future__ import annotations

import json
from pathlib import Path

from v8.energy import electrical as el
from maps.paper_energy_electrical import (
    MODULES_PER_STRING,
    SITES,
    clearsky_day,
    compute_annual_soiling_recovery,
    edge_from_soiling_monotone,
    eval_string_hour,
)


def test_b1_unified_equinox_geometry() -> None:
    sky = json.loads(Path("results/v09/equinox_sky.json").read_text())
    dates = {v["date"] for v in sky["sites"].values()}
    assert dates == {"2027-03-20"}, f"Expected one shared date, got {dates}"
    eu_el = sky["sites"]["europe"]["noon_elevation_deg"]
    ag_el = sky["sites"]["agri"]["noon_elevation_deg"]
    assert abs(eu_el - ag_el) < 1.0, f"Freiburg ({eu_el}) and Lake Constance ({ag_el}) should have similar equinox noon elevation"
    assert abs(sky["sites"]["agri"]["lat"] - 47.60) < 0.05
    assert abs(sky["sites"]["agri"]["lon"] - 9.40) < 0.05


def test_b2_monotonicity_with_soiling_rate() -> None:
    """With all else equal, recovered energy must not decrease when soiling rate increases."""
    inv = el.Inverter()
    # Use 60 synthetic daylight days (repeated equinox day) so the unit test runs in <2s
    base_day = clearsky_day(SITES["europe"], "2027-03-20")
    tmy_60 = []
    for d in range(60):
        for h in base_day:
            tmy_60.append({**h, "day_of_year": d})

    rates = [0.0005, 0.0010, 0.0018, 0.0022, 0.0035, 0.0045, 0.0070]
    for topo in ("full72", "half144"):
        sm = el.StringModel(el.cec_module(topology=topo), modules_per_string=MODULES_PER_STRING)
        for pat in ("uniform_dust", "edge_deposit"):
            prev = -1.0
            for r in rates:
                res = compute_annual_soiling_recovery(
                    sm=sm,
                    inv=inv,
                    tmy_hours=tmy_60,
                    pattern=pat,
                    soiling_rate_day=r,
                    meter_cost_kwh=0.0603,
                )
                rec = res["annual_recovered_ac_kwh"]
                assert rec >= prev - 1e-6, f"Non-monotonic recovery for {topo} {pat}: r={r} rec={rec} < prev={prev}"
                prev = rec


def test_b2_edge_power_monotone_in_loss() -> None:
    """Cell-resolved noon DC power must not increase as edge optical loss increases."""
    inv = el.Inverter()
    noon = max(clearsky_day(SITES["sand"], "2027-03-20"), key=lambda x: x["poa_eff"])
    for topo in ("full72", "half144"):
        sm = el.StringModel(el.cec_module(topology=topo), modules_per_string=MODULES_PER_STRING)
        prev_dc = float("inf")
        for loss_pct in range(0, 36, 1):
            tau = edge_from_soiling_monotone(loss_pct / 100.0, sm.m.shape, MODULES_PER_STRING)
            dc = eval_string_hour(sm, inv, noon, tau)["dc_w"]
            assert dc <= prev_dc + 1e-3, f"Power rose at loss={loss_pct}% for {topo}: {dc} > {prev_dc}"
            prev_dc = dc


def test_b3_agrisolar_daily_dc_equality() -> None:
    wx = json.loads(Path("results/v09/energy/weather_soiling.json").read_text())
    map_dc = wx["maps"]["agri"]["daily_clean_dc_kwh"]
    for stage in ("seedling", "mid", "mature", "harvested"):
        st_dc = wx["agrisolar_crop_stages"][stage]["daily_dc_kwh"]
        rel = abs(st_dc - map_dc) / max(1e-9, abs(map_dc))
        assert rel < 1e-6, f"B3 mismatch on {stage}: {st_dc} vs {map_dc} (rel={rel})"


def test_b6_payback_minutes_generated() -> None:
    el_res = json.loads(Path("results/v09/energy/electrical_bypass_study.json").read_text())
    assert len(el_res["wash_gain_7d"]) > 0
    for row in el_res["wash_gain_7d"]:
        assert "payback_sun_minutes" in row
        assert row["payback_sun_minutes"] > 0.0
        expected = row["payback_days"] * row["daylight_hours"] * 60.0
        assert abs(row["payback_sun_minutes"] - expected) < 0.2


if __name__ == "__main__":
    test_b1_unified_equinox_geometry()
    test_b2_edge_power_monotone_in_loss()
    test_b2_monotonicity_with_soiling_rate()
    test_b3_agrisolar_daily_dc_equality()
    test_b6_payback_minutes_generated()
    print("ALL_V09_ENERGY_TESTS_PASS")
