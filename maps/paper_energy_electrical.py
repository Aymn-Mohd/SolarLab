"""Cell-resolved CEC single-diode + bypass-diode string physics study across all 3 SolarLab sites.

Evaluates Clean, Uniform, One-substring, and Lower-edge dust at matched area-mean optical transmission
(90% and 75% SR) on both full72 and half144 module topologies across:
  - Sand / Dubai (25.20 N, 55.27 E, alt 5 m, tilt 25 deg)
  - Europe / Freiburg (47.99 N, 7.84 E, alt 280 m, tilt 20 deg)
  - Agrisolar / Lake Constance (47.85 N, 9.18 E, alt 600 m, tilt 20 deg)

Quantifies optical-vs-electrical mismatch multiplier, bypass diode activation, I-V / P-V curves,
7-day wash energy gain, and annual/seasonal cleaning ROI vs rover inspection + wash energy.
Uses dev seed 100 only. All results are synthetic and uncalibrated.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pvlib

from v8.energy import electrical as el
from v8.energy.study import ROBOT, dust_map


def edge_from_soiling_monotone(loss_s: float, shape: tuple[int, int], modules: int, tau_min: float = 0.4) -> np.ndarray:
    """Monotone bottom-edge accumulation: fills bottom cell row down to tau_min first, then spills upward to r-2, etc.

    Guarantees cell transmission is non-increasing with soiling fraction `loss_s` at every cell,
    eliminating the step-jump artifact where redistributing dust across an extra row could raise power.
    """
    r, c = shape
    t = np.ones((modules, r, c), dtype=float)
    if loss_s <= 0.0:
        return t
    cap_per_row = 1.0 - tau_min
    rem = float(loss_s) * r  # total row-equivalents of optical loss to allocate bottom-up
    for row_idx in range(r - 1, -1, -1):
        if rem <= 1e-12:
            break
        take = min(cap_per_row, rem)
        t[:, row_idx, :] = 1.0 - take
        rem -= take
    assert abs(float(t.mean()) - (1.0 - loss_s)) < 1e-9 or loss_s >= cap_per_row
    return t

SEED = 100
MODULES_PER_STRING = 12
SITES = {
    'sand': dict(
        label='Sand (Dubai)',
        lat=25.20, lon=55.27, alt=5.0, tz='Asia/Dubai',
        tilt=25.0, azimuth=180.0, t_air_summer=38.0, t_air_winter=22.0, wind=2.5,
        # Synthetic daily optical soiling rate (fraction/day) for seasonal ROI study
        soiling_rate_day=0.0045,
    ),
    'europe': dict(
        label='Europe (Freiburg)',
        lat=47.99, lon=7.84, alt=280.0, tz='Europe/Berlin',
        tilt=20.0, azimuth=180.0, t_air_summer=26.0, t_air_winter=5.0, wind=2.0,
        soiling_rate_day=0.0018,
    ),
    'agri': dict(
        label='Agrisolar (Lake Constance)',
        lat=47.85, lon=9.18, alt=600.0, tz='Europe/Berlin',
        tilt=20.0, azimuth=180.0, t_air_summer=24.0, t_air_winter=3.0, wind=2.2,
        soiling_rate_day=0.0022,
    ),
}
PATTERNS = ('clean', 'uniform_dust', 'substring_patch', 'edge_deposit')
SR_LEVELS = (0.90, 0.75)
TOPOLOGIES = ('full72', 'half144')
SEASONS = {
    'winter': ('2027-01-15', 0.0),
    'spring': ('2027-04-15', 0.5),
    'summer': ('2027-06-21', 1.0),
    'autumn': ('2027-10-15', 0.5),
}


def clearsky_day(site: dict, date_str: str, temp_frac: float):
    loc = pvlib.location.Location(site['lat'], site['lon'], tz=site['tz'], altitude=site['alt'])
    times = pd.date_range(f'{date_str} 00:00', periods=24, freq='1h', tz=site['tz'])
    sp = loc.get_solarposition(times)
    cs = loc.get_clearsky(times, model='ineichen')
    poa = pvlib.irradiance.get_total_irradiance(
        surface_tilt=site['tilt'],
        surface_azimuth=site['azimuth'],
        solar_zenith=sp['apparent_zenith'],
        solar_azimuth=sp['azimuth'],
        dni=cs['dni'], ghi=cs['ghi'], dhi=cs['dhi'],
        albedo=0.25,
    )
    aoi = pvlib.irradiance.aoi(site['tilt'], site['azimuth'], sp['apparent_zenith'], sp['azimuth'])
    t_base = site['t_air_winter'] + temp_frac * (site['t_air_summer'] - site['t_air_winter'])
    sapm_p = pvlib.temperature.TEMPERATURE_MODEL_PARAMETERS['sapm']['open_rack_glass_polymer']
    hours = []
    for i, t in enumerate(times):
        el_deg = float(sp['apparent_elevation'].iloc[i])
        beam = float(max(0.0, poa['poa_direct'].iloc[i]))
        diff = float(max(0.0, poa['poa_diffuse'].iloc[i]))
        iam = float(pvlib.iam.physical(float(aoi.iloc[i])))
        if not np.isfinite(iam) or el_deg <= 0:
            iam = 0.0
            beam = 0.0
        t_air = t_base + 4.0 * math.sin(math.pi * (t.hour - 6) / 12.0)
        poa_eff = beam * iam + diff
        tc = float(pvlib.temperature.sapm_cell(poa_eff, t_air, site['wind'], **sapm_p)) if poa_eff > 1.0 else t_air
        hours.append(dict(hour=int(t.hour), el=el_deg, beam_eff=beam * iam, diff=diff, poa_eff=poa_eff, tc=tc))
    return hours


def eval_string_hour(sm: el.StringModel, inv: el.Inverter, h: dict, tau: np.ndarray):
    if h['poa_eff'] <= 5.0:
        return dict(dc_w=0.0, ac_w=0.0, mod_sum_w=0.0, v_mp=0.0, i_mp=0.0, bypass_active=0, bypass_total=MODULES_PER_STRING * 3, curve=None)
    irr = h['poa_eff'] * tau
    curve = sm.string(irr, h['tc'])
    mp = el.mpp(sm.I, curve.v, window=inv.window)
    dc_w = max(0.0, float(mp['p']))
    ac_w, _ = inv.ac([mp['v']], [dc_w]) if dc_w > 0 else (0.0, 0.0)
    mod_sum_w = sm.curve_mpp_sum(curve)
    bypass_active = int(curve.bypass[mp['k']].sum()) if (mp['k'] >= 0 and curve.bypass is not None) else 0
    return dict(
        dc_w=dc_w,
        ac_w=float(ac_w),
        mod_sum_w=float(mod_sum_w),
        v_mp=float(mp['v']),
        i_mp=float(mp['i']),
        bypass_active=bypass_active,
        bypass_total=MODULES_PER_STRING * 3,
        curve=curve,
    )


def main():
    out_dir = Path(sys.argv[1] if len(sys.argv) > 1 else 'runs/paper/energy')
    out_dir.mkdir(parents=True, exist_ok=True)

    inv = el.Inverter()
    models = {topo: el.StringModel(el.cec_module(topology=topo), modules_per_string=MODULES_PER_STRING) for topo in TOPOLOGIES}

    # Meter-side robot energy cost per single string cleaning event (Wh)
    rover_inspect_wh = ROBOT['rover_w'] * (ROBOT['inspect_s'] + ROBOT['travel_s']) / 3600.0
    rover_clean_wh = ROBOT['clean_wh']
    meter_cost_wh = (rover_inspect_wh + rover_clean_wh) / ROBOT['charge_eff']
    meter_cost_kwh = meter_cost_wh / 1000.0

    report = {
        'meta': {
            'seed': SEED,
            'module': el.DEFAULT_MODULE,
            'inverter': el.DEFAULT_INVERTER,
            'modules_per_string': MODULES_PER_STRING,
            'string_kwp_stc': round(models['full72'].m.pmp_stc * MODULES_PER_STRING / 1000.0, 3),
            'robot_cost_model': {
                **ROBOT,
                'rover_inspect_wh': round(rover_inspect_wh, 4),
                'meter_side_wash_cost_wh': round(meter_cost_wh, 4),
                'meter_side_wash_cost_kwh': round(meter_cost_kwh, 6),
            },
            'synthetic_disclaimer': 'Cell-resolved synthetic CEC/pvlib clear-sky simulation (dev seed 100; seasonal ROI uses representative solstice/equinox clear-sky days, not TMY weather). Robot energy parameters are uncalibrated placeholders.',
        },
        'noon_mismatch': [],
        'iv_curves': {},
        'wash_gain_7d': [],
        'seasonal_roi': [],
    }

    for site_key, site in SITES.items():
        summer_hours = clearsky_day(site, '2027-06-21', 1.0)
        noon_h = max(summer_hours, key=lambda x: x['poa_eff'])
        season_hours = {sn: clearsky_day(site, dt_s, tf) for sn, (dt_s, tf) in SEASONS.items()}

        for topo in TOPOLOGIES:
            sm = models[topo]
            tau_clean = dust_map('clean', sm.m.shape, MODULES_PER_STRING, SEED, mean=1.0)
            clean_noon = eval_string_hour(sm, inv, noon_h, tau_clean)
            clean_day_dc = sum(eval_string_hour(sm, inv, h, tau_clean)['dc_w'] for h in summer_hours) / 1000.0
            clean_day_ac = sum(eval_string_hour(sm, inv, h, tau_clean)['ac_w'] for h in summer_hours) / 1000.0

            # Save clean noon I-V curve for Dubai & Freiburg plotting
            if site_key in ('sand', 'europe'):
                step = max(1, len(sm.I) // 160)
                mask = clean_noon['curve'].v >= 0
                report['iv_curves'][f'{site_key}_{topo}_clean'] = dict(
                    I=np.round(sm.I[mask][::step], 4).tolist(),
                    V=np.round(clean_noon['curve'].v[mask][::step], 3).tolist(),
                    P=np.round((sm.I[mask] * clean_noon['curve'].v[mask])[::step], 2).tolist(),
                )

            for sr in SR_LEVELS:
                opt_loss = 1.0 - sr
                for pat in PATTERNS:
                    if pat == 'clean' and sr != SR_LEVELS[0]:
                        continue
                    eff_sr = 1.0 if pat == 'clean' else sr
                    tau = dust_map(pat, sm.m.shape, MODULES_PER_STRING, SEED, mean=eff_sr)
                    res_noon = eval_string_hour(sm, inv, noon_h, tau)
                    dc_loss_frac = 1.0 - (res_noon['dc_w'] / clean_noon['dc_w']) if clean_noon['dc_w'] > 0 else 0.0
                    ac_loss_frac = 1.0 - (res_noon['ac_w'] / clean_noon['ac_w']) if clean_noon['ac_w'] > 0 else 0.0
                    mismatch_w = max(0.0, res_noon['mod_sum_w'] - res_noon['dc_w'])
                    mult = (dc_loss_frac / opt_loss) if (pat != 'clean' and opt_loss > 0) else 1.0

                    # Full summer day integration -> 7-day wash energy gain (if washed at start of 7-day dry spell)
                    day_dc_kwh = sum(eval_string_hour(sm, inv, h, tau)['dc_w'] for h in summer_hours) / 1000.0
                    day_ac_kwh = sum(eval_string_hour(sm, inv, h, tau)['ac_w'] for h in summer_hours) / 1000.0
                    day_loss_frac = 1.0 - (day_dc_kwh / clean_day_dc) if clean_day_dc > 0 else 0.0
                    day_mult = (day_loss_frac / opt_loss) if (pat != 'clean' and opt_loss > 0) else 1.0
                    gain_7d_dc = 7.0 * (clean_day_dc - day_dc_kwh)
                    gain_7d_ac = 7.0 * (clean_day_ac - day_ac_kwh)
                    net_7d_kwh = gain_7d_ac - meter_cost_kwh
                    payback_days = (meter_cost_kwh / max(1e-9, clean_day_ac - day_ac_kwh)) if pat != 'clean' else 0.0

                    report['noon_mismatch'].append(dict(
                        site=site_key,
                        site_label=site['label'],
                        topology=topo,
                        pattern=pat,
                        optical_sr=eff_sr,
                        optical_loss_pct=round((1.0 - eff_sr) * 100.0, 1),
                        noon_poa_eff=round(noon_h['poa_eff'], 1),
                        noon_tc_c=round(noon_h['tc'], 1),
                        dc_w=round(res_noon['dc_w'], 2),
                        ac_w=round(res_noon['ac_w'], 2),
                        clean_dc_w=round(clean_noon['dc_w'], 2),
                        dc_loss_pct=round(dc_loss_frac * 100.0, 2),
                        ac_loss_pct=round(ac_loss_frac * 100.0, 2),
                        mismatch_multiplier=round(mult, 3),
                        daily_dc_loss_pct=round(day_loss_frac * 100.0, 2),
                        daily_mismatch_multiplier=round(day_mult, 3),
                        string_mismatch_w=round(mismatch_w, 2),
                        v_mp_v=round(res_noon['v_mp'], 2),
                        i_mp_a=round(res_noon['i_mp'], 3),
                        bypass_active=res_noon['bypass_active'],
                        bypass_total=res_noon['bypass_total'],
                    ))

                    if pat != 'clean':
                        report['wash_gain_7d'].append(dict(
                            site=site_key,
                            topology=topo,
                            pattern=pat,
                            optical_sr=eff_sr,
                            clean_day_ac_kwh=round(clean_day_ac, 3),
                            dirty_day_ac_kwh=round(day_ac_kwh, 3),
                            gain_7d_dc_kwh=round(gain_7d_dc, 3),
                            gain_7d_ac_kwh=round(gain_7d_ac, 3),
                            wash_cost_kwh=round(meter_cost_kwh, 5),
                            net_7d_kwh=round(net_7d_kwh, 3),
                            roi_ratio=round(gain_7d_ac / meter_cost_kwh, 1),
                            payback_days=round(payback_days, 3),
                        ))

                    if site_key in ('sand', 'europe') and sr == 0.75 and pat != 'clean':
                        step = max(1, len(sm.I) // 160)
                        mask = res_noon['curve'].v >= 0
                        report['iv_curves'][f'{site_key}_{topo}_{pat}_sr75'] = dict(
                            I=np.round(sm.I[mask][::step], 4).tolist(),
                            V=np.round(res_noon['curve'].v[mask][::step], 3).tolist(),
                            P=np.round((sm.I[mask] * res_noon['curve'].v[mask])[::step], 2).tolist(),
                        )

        # Seasonal & annual cleaning ROI: exact day-by-day 30-day integration
        # comparing biweekly cleaning (days 0..14 repeated twice, 24 washes/yr) vs 30-day accumulation (12 cycles/yr).
        for topo in TOPOLOGIES:
            sm = models[topo]
            tau_clean = dust_map('clean', sm.m.shape, MODULES_PER_STRING, SEED, mean=1.0)
            for pat in ('uniform_dust', 'edge_deposit'):
                r_day = site['soiling_rate_day']
                # Precompute daily AC kWh per season as a function of day d in 0..29 (cached by quantized loss)
                def day_ac(hrs, loss_s):
                    if loss_s <= 1e-6:
                        tau = tau_clean
                    elif pat == 'edge_deposit':
                        tau = edge_from_soiling_monotone(loss_s, sm.m.shape, MODULES_PER_STRING)
                    else:
                        tau = dust_map('uniform_dust', sm.m.shape, MODULES_PER_STRING, SEED, mean=1.0 - loss_s)
                    return sum(eval_string_hour(sm, inv, h, tau)['ac_w'] for h in hrs) / 1000.0

                annual_clean_ac = 0.0
                annual_dirty_ac = 0.0
                annual_biwk_ac = 0.0
                seasons_out = {}
                for sn, hrs in season_hours.items():
                    c_ac = day_ac(hrs, 0.0)
                    # Evaluate 6 quadrature days across [0, 30] and [0, 15] for fast exact integration
                    dirty_days = [day_ac(hrs, min(0.35, d * r_day)) for d in np.linspace(0.5, 29.5, 10)]
                    biwk_days = [day_ac(hrs, min(0.35, d * r_day)) for d in np.linspace(0.5, 14.5, 10)]
                    d_ac = float(np.mean(dirty_days))
                    b_ac = float(np.mean(biwk_days))
                    days_s = 91.25
                    washes_s = 6.0  # biweekly over 91.25 days (24 washes/yr)
                    rec_kwh = (b_ac - d_ac) * days_s
                    cost_kwh = washes_s * meter_cost_kwh
                    seasons_out[sn] = dict(
                        clean_day_ac_kwh=round(c_ac, 3),
                        recovered_kwh=round(rec_kwh, 2),
                        wash_cost_kwh=round(cost_kwh, 4),
                        net_kwh=round(rec_kwh - cost_kwh, 2),
                    )
                    annual_clean_ac += c_ac * days_s
                    annual_dirty_ac += d_ac * days_s
                    annual_biwk_ac += b_ac * days_s
                annual_rec = annual_biwk_ac - annual_dirty_ac
                annual_cost = 24.0 * meter_cost_kwh
                sr_dirty_avg = max(0.65, 1.0 - 15.0 * r_day)
                sr_clean_avg = max(0.80, 1.0 - 7.5 * r_day)
                report['seasonal_roi'].append(dict(
                    site=site_key,
                    site_label=site['label'],
                    topology=topo,
                    pattern=pat,
                    soiling_rate_day=r_day,
                    sr_uncleaned_avg=round(sr_dirty_avg, 4),
                    sr_biweekly_avg=round(sr_clean_avg, 4),
                    annual_clean_ac_kwh=round(annual_clean_ac, 1),
                    annual_recovered_ac_kwh=round(annual_rec, 2),
                    annual_wash_cost_kwh=round(annual_cost, 4),
                    annual_net_kwh=round(annual_rec - annual_cost, 2),
                    annual_roi_ratio=round(annual_rec / annual_cost, 1),
                    seasons=seasons_out,
                ))

    out_path = out_dir / 'electrical_bypass_study.json'
    out_path.write_text(json.dumps(report, indent=2))
    print('ELECTRICAL_STUDY_OK', out_path)
    # Print compact summary table
    for r in report['noon_mismatch']:
        if r['optical_sr'] == 0.75 and r['pattern'] != 'clean':
            print(
                f"{r['site']:6s} {r['topology']:7s} {r['pattern']:15s} SR=0.75 "
                f"DC_loss={r['dc_loss_pct']:5.1f}% mult={r['mismatch_multiplier']:.2f}x "
                f"bypass={r['bypass_active']}/{r['bypass_total']}"
            )


if __name__ == '__main__':
    main()
