"""Cell-resolved CEC single-diode + bypass-diode string physics study across all 3 SolarLab sites (v0.9).

Fixes and upgrades for SolarLab v0.9:
  - B1: Unified true site coordinates (Dubai 25.20 N 55.27 E, Freiburg 47.99 N 7.84 E,
        Lake Constance 47.60 N 9.40 E) and one shared daily reference date (2027-03-20).
  - B2: Direct cell-resolved I-V solve at every daylight hour on a daily SR grid (step 0.005 <= 0.01)
        using strictly monotone bottom-edge accumulation (edge_from_soiling_monotone).
        Annual recoverable energy (clean vs 30-day uncleaned accumulation cycle) is provably
        monotonically non-decreasing with daily soiling rate r_day.
  - B6: Generates payback_sun_minutes directly from daily AC gain and daylight hours (no hand-written text).
  - 5.3: Full 8,760-hour PVGIS TMY weather per site via pvlib.iotools.get_pvgis_tmy with documented
         fallback chain (retry 3x 30s -> cached CSV data/weather/ -> monthly clearness-index derate
         labelled "CLEAR-SKY DERATED, NOT TMY").
  - 5.4: Accepts optional calibrated meter-side wash energy cost (Wh/wash) from notes/calibration.md / config.
  - 4: Writes results/v09/energy_annual.csv with exact Section 4 schema.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pvlib

from v8.energy import electrical as el
from v8.energy.study import ROBOT, dust_map

SEED = 100
MODULES_PER_STRING = 12
SHARED_DAILY_DATE = "2027-03-20"
SR_GRID_STEP = 0.005
SOILING_CYCLE_DAYS = 30
MAX_OPTICAL_LOSS = 0.35

# Monthly clearness-index derate (only used in Fallback 3 if PVGIS API and cache are both unavailable)
MONTHLY_CLEARNESS_FALLBACK: dict[str, list[float]] = {
    "sand": [0.76, 0.78, 0.80, 0.82, 0.85, 0.86, 0.84, 0.83, 0.83, 0.82, 0.79, 0.76],
    "europe": [0.38, 0.44, 0.50, 0.54, 0.56, 0.58, 0.60, 0.58, 0.52, 0.45, 0.38, 0.35],
    "agri": [0.37, 0.43, 0.49, 0.53, 0.55, 0.57, 0.59, 0.57, 0.51, 0.44, 0.37, 0.34],
}

SITES: dict[str, dict[str, Any]] = {
    "sand": dict(
        label="Sand (Dubai)",
        lat=25.20,
        lon=55.27,
        alt=5.0,
        tz="Asia/Dubai",
        tilt=25.0,
        azimuth=180.0,
        t_air_equinox=28.0,
        wind=2.5,
        soiling_rate_day=0.0045,
    ),
    "europe": dict(
        label="Europe (Freiburg)",
        lat=47.99,
        lon=7.84,
        alt=280.0,
        tz="Europe/Berlin",
        tilt=20.0,
        azimuth=180.0,
        t_air_equinox=12.0,
        wind=2.0,
        soiling_rate_day=0.0018,
    ),
    "agri": dict(
        label="Agrisolar (Lake Constance)",
        lat=47.60,
        lon=9.40,
        alt=400.0,
        tz="Europe/Berlin",
        tilt=20.0,
        azimuth=180.0,
        t_air_equinox=11.0,
        wind=2.2,
        soiling_rate_day=0.0022,
    ),
}

PATTERNS = ("clean", "uniform_dust", "substring_patch", "edge_deposit")
SR_LEVELS = (0.90, 0.75)
TOPOLOGIES = ("full72", "half144")


def git_commit_short() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True).strip()
    except Exception:
        return "unknown"


def edge_from_soiling_monotone(
    loss_s: float, shape: tuple[int, int], modules: int, tau_min: float = 0.4
) -> np.ndarray:
    """Monotone bottom-edge accumulation: fills bottom cell row down to tau_min first, then spills upward."""
    r, c = shape
    t = np.ones((modules, r, c), dtype=float)
    if loss_s <= 0.0:
        return t
    cap_per_row = 1.0 - tau_min
    rem = float(loss_s) * r
    for row_idx in range(r - 1, -1, -1):
        if rem <= 1e-12:
            break
        take = min(cap_per_row, rem)
        t[:, row_idx, :] = 1.0 - take
        rem -= take
    if not (abs(float(t.mean()) - (1.0 - loss_s)) < 1e-9 or loss_s >= cap_per_row):
        raise AssertionError(f"Edge deposit mean mismatch: mean={t.mean()} expected={1.0 - loss_s}")
    return t


def quantize_loss(loss_s: float, step: float = SR_GRID_STEP) -> float:
    """Quantize optical loss onto a fine grid (default step 0.005 <= 0.01) while preserving monotonicity."""
    clamped = min(MAX_OPTICAL_LOSS, max(0.0, float(loss_s)))
    return round(round(clamped / step) * step, 6)


def clearsky_day(site: dict[str, Any], date_str: str = SHARED_DAILY_DATE) -> list[dict[str, float]]:
    """Compute 24-hour clear-sky POA and cell temperature on one stated date."""
    loc = pvlib.location.Location(site["lat"], site["lon"], tz=site["tz"], altitude=site["alt"])
    times = pd.date_range(f"{date_str} 00:00", periods=24, freq="1h", tz=site["tz"])
    sp = loc.get_solarposition(times)
    cs = loc.get_clearsky(times, model="ineichen")
    poa = pvlib.irradiance.get_total_irradiance(
        surface_tilt=site["tilt"],
        surface_azimuth=site["azimuth"],
        solar_zenith=sp["apparent_zenith"],
        solar_azimuth=sp["azimuth"],
        dni=cs["dni"],
        ghi=cs["ghi"],
        dhi=cs["dhi"],
        albedo=0.25,
    )
    aoi = pvlib.irradiance.aoi(site["tilt"], site["azimuth"], sp["apparent_zenith"], sp["azimuth"])
    t_base = float(site["t_air_equinox"])
    sapm_p = pvlib.temperature.TEMPERATURE_MODEL_PARAMETERS["sapm"]["open_rack_glass_polymer"]
    hours: list[dict[str, float]] = []
    for i, t in enumerate(times):
        el_deg = float(sp["apparent_elevation"].iloc[i])
        beam = float(max(0.0, poa["poa_direct"].iloc[i]))
        diff = float(max(0.0, poa["poa_diffuse"].iloc[i]))
        iam = float(pvlib.iam.physical(float(aoi.iloc[i])))
        if not np.isfinite(iam) or el_deg <= 0:
            iam = 0.0
            beam = 0.0
        t_air = t_base + 4.0 * math.sin(math.pi * (t.hour - 6) / 12.0)
        poa_eff = beam * iam + diff
        tc = float(pvlib.temperature.sapm_cell(poa_eff, t_air, site["wind"], **sapm_p)) if poa_eff > 1.0 else t_air
        hours.append(
            dict(
                hour=int(t.hour),
                day_of_year=int(t.dayofyear) - 1,
                el=el_deg,
                beam_eff=beam * iam,
                diff=diff,
                poa_eff=poa_eff,
                tc=tc,
            )
        )
    return hours


def load_site_tmy_hours(
    site_key: str,
    site: dict[str, Any],
    cache_dir: Path = Path("data/weather"),
    allow_network: bool = True,
) -> tuple[list[dict[str, float]], str]:
    """Load 8,760-hour TMY weather via PVGIS with documented 3-tier fallback chain.

    Order:
      1. Cached PVGIS CSV in data/weather/pvgis_tmy_<site>.csv (if already downloaded from PVGIS).
      2. Live PVGIS API via pvlib.iotools.get_pvgis_tmy (3 retries, 30s backoff), then cache to CSV.
      3. Clear-sky with monthly clearness-index derate, explicitly labelled "CLEAR-SKY DERATED, NOT TMY".
    """
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_csv = cache_dir / f"pvgis_tmy_{site_key}.csv"
    df: pd.DataFrame | None = None
    source_label = ""

    if cache_csv.exists() and cache_csv.stat().st_size > 1000:
        df = pd.read_csv(cache_csv, index_col=0, parse_dates=True)
        source_label = f"PVGIS_TMY_CACHE ({cache_csv})"
    elif allow_network:
        for attempt in range(3):
            try:
                res = pvlib.iotools.get_pvgis_tmy(site["lat"], site["lon"], map_variables=True, timeout=30)
                df = res[0]
                df.to_csv(cache_csv)
                source_label = "PVGIS_TMY_API"
                break
            except Exception as exc:
                print(f"WARN: PVGIS attempt {attempt + 1}/3 failed for {site_key}: {exc}", flush=True)
                if attempt < 2:
                    time.sleep(30)

    loc = pvlib.location.Location(site["lat"], site["lon"], tz="UTC", altitude=site["alt"])
    sapm_p = pvlib.temperature.TEMPERATURE_MODEL_PARAMETERS["sapm"]["open_rack_glass_polymer"]

    if df is not None and len(df) >= 8760:
        idx = pd.DatetimeIndex(df.index)
        if idx.tz is None:
            idx = idx.tz_localize("UTC")
        else:
            idx = idx.tz_convert("UTC")
        # Normalize timestamps to a single non-leap reference year (2027) preserving month/day/hour for solar position
        # while keeping PVGIS UTC timestamps directly for accurate solar position on each TMY month's year
        sp = loc.get_solarposition(idx)
        poa = pvlib.irradiance.get_total_irradiance(
            surface_tilt=site["tilt"],
            surface_azimuth=site["azimuth"],
            solar_zenith=sp["apparent_zenith"],
            solar_azimuth=sp["azimuth"],
            dni=df["dni"].to_numpy(dtype=float),
            ghi=df["ghi"].to_numpy(dtype=float),
            dhi=df["dhi"].to_numpy(dtype=float),
            albedo=0.25,
        )
        aoi = pvlib.irradiance.aoi(site["tilt"], site["azimuth"], sp["apparent_zenith"], sp["azimuth"])
        t_air_arr = df["temp_air"].to_numpy(dtype=float)
        wind_arr = df["wind_speed"].to_numpy(dtype=float)
        el_arr = sp["apparent_elevation"].to_numpy(dtype=float)
        beam_arr = np.maximum(0.0, poa["poa_direct"].to_numpy(dtype=float))
        diff_arr = np.maximum(0.0, poa["poa_diffuse"].to_numpy(dtype=float))
        aoi_arr = aoi.to_numpy(dtype=float)

        hours: list[dict[str, float]] = []
        for i in range(len(df)):
            el_deg = float(el_arr[i])
            if el_deg <= 0.0:
                poa_eff = 0.0
                tc = float(t_air_arr[i])
            else:
                iam = float(pvlib.iam.physical(float(aoi_arr[i])))
                if not np.isfinite(iam):
                    iam = 0.0
                poa_eff = float(beam_arr[i] * iam + diff_arr[i])
                tc = (
                    float(pvlib.temperature.sapm_cell(poa_eff, float(t_air_arr[i]), float(max(0.5, wind_arr[i])), **sapm_p))
                    if poa_eff > 1.0
                    else float(t_air_arr[i])
                )
            hours.append(
                dict(
                    hour=int(i % 24),
                    day_of_year=int(i // 24),
                    poa_eff=poa_eff,
                    tc=tc,
                )
            )
        return hours, source_label

    # Fallback 3: clear-sky with monthly clearness-index derate
    source_label = "CLEAR-SKY DERATED, NOT TMY"
    loc_local = pvlib.location.Location(site["lat"], site["lon"], tz=site["tz"], altitude=site["alt"])
    times = pd.date_range("2027-01-01 00:00", periods=8760, freq="1h", tz=site["tz"])
    sp = loc_local.get_solarposition(times)
    cs = loc_local.get_clearsky(times, model="ineichen")
    kt = np.array([MONTHLY_CLEARNESS_FALLBACK[site_key][t.month - 1] for t in times], dtype=float)
    poa = pvlib.irradiance.get_total_irradiance(
        surface_tilt=site["tilt"],
        surface_azimuth=site["azimuth"],
        solar_zenith=sp["apparent_zenith"],
        solar_azimuth=sp["azimuth"],
        dni=cs["dni"].to_numpy(dtype=float) * kt,
        ghi=cs["ghi"].to_numpy(dtype=float) * kt,
        dhi=cs["dhi"].to_numpy(dtype=float) * kt,
        albedo=0.25,
    )
    aoi = pvlib.irradiance.aoi(site["tilt"], site["azimuth"], sp["apparent_zenith"], sp["azimuth"])
    hours = []
    for i, t in enumerate(times):
        el_deg = float(sp["apparent_elevation"].iloc[i])
        if el_deg <= 0.0:
            poa_eff = 0.0
            tc = float(site["t_air_equinox"])
        else:
            iam = float(pvlib.iam.physical(float(aoi.iloc[i])))
            if not np.isfinite(iam):
                iam = 0.0
            poa_eff = float(max(0.0, poa["poa_direct"].iloc[i]) * iam + max(0.0, poa["poa_diffuse"].iloc[i]))
            tc = (
                float(pvlib.temperature.sapm_cell(poa_eff, float(site["t_air_equinox"]), float(site["wind"]), **sapm_p))
                if poa_eff > 1.0
                else float(site["t_air_equinox"])
            )
        hours.append(dict(hour=int(t.hour), day_of_year=int(i // 24), poa_eff=poa_eff, tc=tc))
    return hours, source_label


def eval_string_hour(sm: el.StringModel, inv: el.Inverter, h: dict[str, float], tau: np.ndarray) -> dict[str, Any]:
    if h["poa_eff"] <= 5.0:
        return dict(
            dc_w=0.0,
            ac_w=0.0,
            mod_sum_w=0.0,
            v_mp=0.0,
            i_mp=0.0,
            bypass_active=0,
            bypass_total=MODULES_PER_STRING * 3,
            curve=None,
        )
    irr = h["poa_eff"] * tau
    curve = sm.string(irr, h["tc"])
    mp = el.mpp(sm.I, curve.v, window=inv.window)
    dc_w = max(0.0, float(mp["p"]))
    ac_w, _ = inv.ac([mp["v"]], [dc_w]) if dc_w > 0 else (0.0, 0.0)
    mod_sum_w = sm.curve_mpp_sum(curve)
    bypass_active = int(curve.bypass[mp["k"]].sum()) if (mp["k"] >= 0 and curve.bypass is not None) else 0
    return dict(
        dc_w=dc_w,
        ac_w=float(ac_w),
        mod_sum_w=float(mod_sum_w),
        v_mp=float(mp["v"]),
        i_mp=float(mp["i"]),
        bypass_active=bypass_active,
        bypass_total=MODULES_PER_STRING * 3,
        curve=curve,
    )


def tau_for_pattern(pattern: str, loss_s: float, shape: tuple[int, int], modules: int = MODULES_PER_STRING) -> np.ndarray:
    """Return cell transmission map for a given pattern and optical loss fraction."""
    if loss_s <= 1e-9 or pattern == "clean":
        return np.ones((modules, *shape), dtype=float)
    if pattern == "edge_deposit":
        return edge_from_soiling_monotone(loss_s, shape, modules)
    if pattern == "uniform_dust":
        return np.full((modules, *shape), 1.0 - loss_s, dtype=float)
    if pattern == "substring_patch":
        return dust_map("substring_patch", shape, modules, SEED, mean=1.0 - loss_s)
    raise ValueError(f"Unknown dust pattern: {pattern}")


def compute_annual_soiling_recovery(
    sm: el.StringModel,
    inv: el.Inverter,
    tmy_hours: list[dict[str, float]],
    pattern: str,
    soiling_rate_day: float,
    meter_cost_kwh: float,
    cycle_days: int = SOILING_CYCLE_DAYS,
    sr_step: float = SR_GRID_STEP,
) -> dict[str, float]:
    """Direct hour-by-hour cell-resolved I-V solve across all 8,760 TMY hours on a daily SR grid (step <= 0.01).

    Computes:
      - annual_clean_ac_kwh: 365-day clean AC generation
      - annual_uncleaned_ac_kwh: 365-day AC under repeated `cycle_days`-day soiling cycles
      - annual_recovered_ac_kwh: annual_clean_ac_kwh - annual_uncleaned_ac_kwh (provably non-decreasing in r_day)
      - annual_biweekly_recovered_ac_kwh: diagnostic comparison of fixed 15-day vs 30-day schedule
      - wash_cost_kwh: 24 washes/yr (biweekly cadence) * meter_cost_kwh
      - net_kwh: annual_recovered_ac_kwh - wash_cost_kwh
    """
    tau_cache: dict[float, np.ndarray] = {}

    def get_tau(loss_q: float) -> np.ndarray:
        if loss_q not in tau_cache:
            tau_cache[loss_q] = tau_for_pattern(pattern, loss_q, sm.m.shape, MODULES_PER_STRING)
        return tau_cache[loss_q]

    tau_clean = get_tau(0.0)
    clean_ac_wh = 0.0
    dirty_ac_wh = 0.0
    biwk_ac_wh = 0.0
    biwk_cycle = cycle_days // 2

    for h in tmy_hours:
        if h["poa_eff"] <= 5.0:
            continue
        d_idx = int(h["day_of_year"])
        c_ac = eval_string_hour(sm, inv, h, tau_clean)["ac_w"]
        clean_ac_wh += c_ac

        loss_dirty = quantize_loss((d_idx % cycle_days) * soiling_rate_day, step=sr_step)
        d_ac = c_ac if loss_dirty <= 0.0 else eval_string_hour(sm, inv, h, get_tau(loss_dirty))["ac_w"]
        dirty_ac_wh += d_ac

        loss_biwk = quantize_loss((d_idx % biwk_cycle) * soiling_rate_day, step=sr_step)
        if loss_biwk == loss_dirty:
            b_ac = d_ac
        elif loss_biwk <= 0.0:
            b_ac = c_ac
        else:
            b_ac = eval_string_hour(sm, inv, h, get_tau(loss_biwk))["ac_w"]
        biwk_ac_wh += b_ac

    annual_clean_kwh = clean_ac_wh / 1000.0
    annual_dirty_kwh = dirty_ac_wh / 1000.0
    annual_biwk_kwh = biwk_ac_wh / 1000.0
    annual_recovered_kwh = max(0.0, annual_clean_kwh - annual_dirty_kwh)
    biwk_recovered_kwh = max(0.0, annual_biwk_kwh - annual_dirty_kwh)
    washes_per_year = 365.0 / biwk_cycle
    wash_cost_kwh = washes_per_year * meter_cost_kwh
    net_kwh = annual_recovered_kwh - wash_cost_kwh
    return dict(
        annual_clean_ac_kwh=round(annual_clean_kwh, 2),
        annual_uncleaned_ac_kwh=round(annual_dirty_kwh, 2),
        annual_recovered_ac_kwh=round(annual_recovered_kwh, 2),
        annual_biweekly_recovered_ac_kwh=round(biwk_recovered_kwh, 2),
        wash_cost_kwh=round(wash_cost_kwh, 4),
        net_kwh=round(net_kwh, 2),
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("out_dir", nargs="?", type=Path, default=Path("results/v09/energy"))
    ap.add_argument("--annual-csv", type=Path, default=Path("results/v09/energy_annual.csv"))
    ap.add_argument("--wash-cost-wh", type=float, default=None, help="Override meter-side wash energy (Wh/wash)")
    ap.add_argument("--no-network", action="store_true", help="Do not hit PVGIS API if cache is missing")
    args = ap.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    args.annual_csv.parent.mkdir(parents=True, exist_ok=True)
    commit = git_commit_short()

    inv = el.Inverter()
    models = {
        topo: el.StringModel(el.cec_module(topology=topo), modules_per_string=MODULES_PER_STRING)
        for topo in TOPOLOGIES
    }

    if args.wash_cost_wh is not None:
        meter_cost_wh = float(args.wash_cost_wh)
        cost_source = "calibrated"
    else:
        rover_inspect_wh = ROBOT["rover_w"] * (ROBOT["inspect_s"] + ROBOT["travel_s"]) / 3600.0
        rover_clean_wh = ROBOT["clean_wh"]
        meter_cost_wh = (rover_inspect_wh + rover_clean_wh) / ROBOT["charge_eff"]
        cost_source = "uncalibrated_placeholder"
    meter_cost_kwh = meter_cost_wh / 1000.0

    report: dict[str, Any] = {
        "meta": {
            "seed": SEED,
            "commit": commit,
            "shared_daily_date": SHARED_DAILY_DATE,
            "sr_grid_step": SR_GRID_STEP,
            "soiling_cycle_days": SOILING_CYCLE_DAYS,
            "module": el.DEFAULT_MODULE,
            "inverter": el.DEFAULT_INVERTER,
            "modules_per_string": MODULES_PER_STRING,
            "string_kwp_stc": round(models["full72"].m.pmp_stc * MODULES_PER_STRING / 1000.0, 3),
            "robot_cost_model": {
                **ROBOT,
                "cost_source": cost_source,
                "meter_side_wash_cost_wh": round(meter_cost_wh, 4),
                "meter_side_wash_cost_kwh": round(meter_cost_kwh, 6),
            },
            "roi_disclaimer": "Energy-only bound; excludes water, labour and capital costs.",
        },
        "weather_sources": {},
        "noon_mismatch": [],
        "iv_curves": {},
        "wash_gain_7d": [],
        "annual_tmy_roi": [],
    }

    annual_csv_rows: list[dict[str, Any]] = []

    for site_key, site in SITES.items():
        day_hours = clearsky_day(site, SHARED_DAILY_DATE)
        daylight_hours = sum(1 for h in day_hours if h["poa_eff"] > 5.0)
        noon_h = max(day_hours, key=lambda x: x["poa_eff"])
        tmy_hours, weather_src = load_site_tmy_hours(site_key, site, allow_network=(not args.no_network))
        report["weather_sources"][site_key] = weather_src
        print(
            f"SITE {site_key:6s}: lat={site['lat']:.2f} lon={site['lon']:.2f} tz={site['tz']} "
            f"date={SHARED_DAILY_DATE} noon_el={noon_h['el']:.2f}deg weather={weather_src}",
            flush=True,
        )

        for topo in TOPOLOGIES:
            sm = models[topo]
            tau_clean = tau_for_pattern("clean", 0.0, sm.m.shape)
            clean_noon = eval_string_hour(sm, inv, noon_h, tau_clean)
            clean_day_dc = sum(eval_string_hour(sm, inv, h, tau_clean)["dc_w"] for h in day_hours) / 1000.0
            clean_day_ac = sum(eval_string_hour(sm, inv, h, tau_clean)["ac_w"] for h in day_hours) / 1000.0

            if site_key in ("sand", "europe"):
                step = max(1, len(sm.I) // 160)
                mask = clean_noon["curve"].v >= 0
                report["iv_curves"][f"{site_key}_{topo}_clean"] = dict(
                    I=np.round(sm.I[mask][::step], 4).tolist(),
                    V=np.round(clean_noon["curve"].v[mask][::step], 3).tolist(),
                    P=np.round((sm.I[mask] * clean_noon["curve"].v[mask])[::step], 2).tolist(),
                )

            for sr in SR_LEVELS:
                opt_loss = 1.0 - sr
                for pat in PATTERNS:
                    if pat == "clean" and sr != SR_LEVELS[0]:
                        continue
                    eff_sr = 1.0 if pat == "clean" else sr
                    tau = tau_for_pattern(pat, 1.0 - eff_sr, sm.m.shape)
                    res_noon = eval_string_hour(sm, inv, noon_h, tau)
                    dc_loss_frac = 1.0 - (res_noon["dc_w"] / clean_noon["dc_w"]) if clean_noon["dc_w"] > 0 else 0.0
                    ac_loss_frac = 1.0 - (res_noon["ac_w"] / clean_noon["ac_w"]) if clean_noon["ac_w"] > 0 else 0.0
                    mismatch_w = max(0.0, res_noon["mod_sum_w"] - res_noon["dc_w"])
                    mult = (dc_loss_frac / opt_loss) if (pat != "clean" and opt_loss > 0) else 1.0

                    day_dc_kwh = sum(eval_string_hour(sm, inv, h, tau)["dc_w"] for h in day_hours) / 1000.0
                    day_ac_kwh = sum(eval_string_hour(sm, inv, h, tau)["ac_w"] for h in day_hours) / 1000.0
                    day_loss_frac = 1.0 - (day_dc_kwh / clean_day_dc) if clean_day_dc > 0 else 0.0
                    day_mult = (day_loss_frac / opt_loss) if (pat != "clean" and opt_loss > 0) else 1.0
                    daily_gain_ac = max(0.0, clean_day_ac - day_ac_kwh)
                    gain_7d_dc = 7.0 * (clean_day_dc - day_dc_kwh)
                    gain_7d_ac = 7.0 * daily_gain_ac
                    net_7d_kwh = gain_7d_ac - meter_cost_kwh
                    payback_days = (meter_cost_kwh / max(1e-9, daily_gain_ac)) if pat != "clean" else 0.0
                    payback_sun_min = payback_days * daylight_hours * 60.0 if pat != "clean" else 0.0

                    report["noon_mismatch"].append(
                        dict(
                            site=site_key,
                            site_label=site["label"],
                            date=SHARED_DAILY_DATE,
                            topology=topo,
                            pattern=pat,
                            optical_sr=eff_sr,
                            optical_loss_pct=round((1.0 - eff_sr) * 100.0, 1),
                            noon_poa_eff=round(noon_h["poa_eff"], 1),
                            noon_tc_c=round(noon_h["tc"], 1),
                            dc_w=round(res_noon["dc_w"], 2),
                            ac_w=round(res_noon["ac_w"], 2),
                            clean_dc_w=round(clean_noon["dc_w"], 2),
                            dc_loss_pct=round(dc_loss_frac * 100.0, 2),
                            ac_loss_pct=round(ac_loss_frac * 100.0, 2),
                            mismatch_multiplier=round(mult, 3),
                            daily_dc_loss_pct=round(day_loss_frac * 100.0, 2),
                            daily_mismatch_multiplier=round(day_mult, 3),
                            string_mismatch_w=round(mismatch_w, 2),
                            v_mp_v=round(res_noon["v_mp"], 2),
                            i_mp_a=round(res_noon["i_mp"], 3),
                            bypass_active=res_noon["bypass_active"],
                            bypass_total=res_noon["bypass_total"],
                        )
                    )

                    if pat != "clean":
                        report["wash_gain_7d"].append(
                            dict(
                                site=site_key,
                                date=SHARED_DAILY_DATE,
                                daylight_hours=daylight_hours,
                                topology=topo,
                                pattern=pat,
                                optical_sr=eff_sr,
                                clean_day_ac_kwh=round(clean_day_ac, 3),
                                dirty_day_ac_kwh=round(day_ac_kwh, 3),
                                gain_7d_dc_kwh=round(gain_7d_dc, 3),
                                gain_7d_ac_kwh=round(gain_7d_ac, 3),
                                wash_cost_kwh=round(meter_cost_kwh, 5),
                                net_7d_kwh=round(net_7d_kwh, 3),
                                payback_days=round(payback_days, 4),
                                payback_sun_minutes=round(payback_sun_min, 2),
                            )
                        )

                    if site_key in ("sand", "europe") and sr == 0.75 and pat != "clean":
                        step = max(1, len(sm.I) // 160)
                        mask = res_noon["curve"].v >= 0
                        report["iv_curves"][f"{site_key}_{topo}_{pat}_sr75"] = dict(
                            I=np.round(sm.I[mask][::step], 4).tolist(),
                            V=np.round(res_noon["curve"].v[mask][::step], 3).tolist(),
                            P=np.round((sm.I[mask] * res_noon["curve"].v[mask])[::step], 2).tolist(),
                        )

            for pat in ("uniform_dust", "edge_deposit"):
                ann = compute_annual_soiling_recovery(
                    sm=sm,
                    inv=inv,
                    tmy_hours=tmy_hours,
                    pattern=pat,
                    soiling_rate_day=float(site["soiling_rate_day"]),
                    meter_cost_kwh=meter_cost_kwh,
                )
                row = dict(
                    site=site_key,
                    lat=site["lat"],
                    lon=site["lon"],
                    weather_source=weather_src,
                    topology=topo,
                    pattern=pat,
                    soiling_rate_day=site["soiling_rate_day"],
                    annual_clean_ac_kwh=ann["annual_clean_ac_kwh"],
                    annual_recovered_ac_kwh=ann["annual_recovered_ac_kwh"],
                    wash_cost_kwh=ann["wash_cost_kwh"],
                    net_kwh=ann["net_kwh"],
                    commit=commit,
                )
                annual_csv_rows.append(row)
                report["annual_tmy_roi"].append({**row, **ann, "site_label": site["label"]})

    out_path = args.out_dir / "electrical_bypass_study.json"
    out_path.write_text(json.dumps(report, indent=2))

    with args.annual_csv.open("w", newline="") as f:
        fieldnames = [
            "site",
            "lat",
            "lon",
            "weather_source",
            "topology",
            "pattern",
            "soiling_rate_day",
            "annual_clean_ac_kwh",
            "annual_recovered_ac_kwh",
            "wash_cost_kwh",
            "net_kwh",
            "commit",
        ]
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(annual_csv_rows)

    print("ELECTRICAL_STUDY_OK", out_path, args.annual_csv, flush=True)
    for r in annual_csv_rows:
        print(
            f"  ANNUAL {r['site']:6s} {r['topology']:7s} {r['pattern']:12s} r={r['soiling_rate_day']:.4f}/d "
            f"clean={r['annual_clean_ac_kwh']:7.1f} rec={r['annual_recovered_ac_kwh']:7.1f} net={r['net_kwh']:7.1f} kWh"
        )


if __name__ == "__main__":
    main()
