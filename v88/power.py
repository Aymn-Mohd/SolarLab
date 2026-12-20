"""SolarLab v0.8.8 hourly PV power and crop light for a layout catalogue (CPU only, no network).

Physics chain per hour (local standard time HH:00 on the preset date):
  sun position + Ineichen clear sky (pvlib, Linke turbidity climatology) -> Perez transposition per panel
  orientation -> cell-resolved beam shading by ray / oriented-box slab tests against every other panel and solid
  fixture (same test as v8/pv.py ``shade``, vectorised) -> per-string I-V with bypass diodes (v8/pv.py ``string``)
  scaled by the module rating, irradiance and SAPM cell temperature -> PVWatts inverter (one central inverter).

Crop light: horizontal irradiance at the canopy top of every crop row = DNI sin(elev) x unshaded fraction + DHI x
sky-view factor (isotropic), where both factors come from the same geometric ray test against panels and posts.
These are light numbers only; no yield model is applied or claimed.

Tracker poses: pvlib ``tracking.singleaxis`` (Marion & Dobos 2013 true tracking, Lorenzo et al. 2011 backtracking),
horizontal N-S axis, stow at 0 deg when the sun is down.
"""
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pvlib

from v8 import pv as v8pv

TEMP = pvlib.temperature.TEMPERATURE_MODEL_PARAMETERS['sapm']['open_rack_glass_polymer']
SOLID = ('inverter', 'combiner', 'cable_tray', 'fence', 'gate', 'tracker_drive', 'trellis', 'valve_box')
LIGHT_KINDS = ('panel',)
EPS = 1e-4


# ----------------------------------------------------------------- geometry
def rot(yaw_deg, tilt_deg):
    """Rz(yaw) @ Rx(tilt): identical to v8/sensors.normal (columns are the box axes in world)."""
    a, t = math.radians(yaw_deg), math.radians(tilt_deg)
    ca, sa, ct, st = math.cos(a), math.sin(a), math.cos(t), math.sin(t)
    rz = np.array([[ca, -sa, 0], [sa, ca, 0], [0, 0, 1.]])
    rx = np.array([[1., 0, 0], [0, ct, -st], [0, st, ct]])
    return rz @ rx


def orientation(yaw_deg, tilt_deg):
    """Surface tilt and compass azimuth (deg) of the +Z face of a posed panel."""
    n = rot(yaw_deg, tilt_deg)[:, 2]
    tilt = math.degrees(math.acos(max(-1., min(1., n[2]))))
    az = math.degrees(math.atan2(n[0], n[1])) % 360. if tilt > 1e-9 else 180.
    return tilt, az


def boxes(entries):
    """Arrays (centres, rotations, half sizes) for slab tests."""
    if not entries:
        return np.zeros((0, 3)), np.zeros((0, 3, 3)), np.zeros((0, 3))
    C = np.array([e['center'] for e in entries], float)
    R = np.stack([rot(e.get('yaw_deg', 0.), e.get('tilt_deg', 0.)) for e in entries])
    H = np.array([e['size'] for e in entries], float) / 2
    return C, R, H


def support_boxes(panels, section):
    out = []
    for p in panels:
        for s in p.get('supports', ()):
            sec = s.get('section_m', section)
            out.append(dict(center=[s['xy'][0], s['xy'][1], (s['ground_z'] + s['top_z']) / 2],
                            size=[sec, sec, max(s['top_z'] - s['ground_z'], 1e-3)], yaw_deg=p['yaw_deg'], tilt_deg=0.))
    return out


def ray_hits(P, d, B, skip=None):
    """P (m,3) ray origins, d (3,) unit direction, B boxes -> (m,) bool: ray hits any box (slab test)."""
    C, R, H = B
    if len(C) == 0:
        return np.zeros(len(P), bool)
    q = np.einsum('mnk,nkj->mnj', C[None] - P[:, None], R)
    v = np.einsum('k,nkj->nj', d, R)
    v = np.where(np.abs(v) < 1e-10, 1e-10, v)
    t1, t2 = (q - H[None]) / v[None], (q + H[None]) / v[None]
    hit = np.maximum(t1, t2).min(2) > np.maximum(0, np.minimum(t1, t2).max(2))
    if skip is not None:
        hit[:, skip] = False
    return hit.any(1)


def cell_points(e, nr=12, nc=6):
    """Cell centres on the top face, (12*6, 3), row-major (12 along length, 6 across width): v8/pv.py layout."""
    R = rot(e['yaw_deg'], e['tilt_deg'])
    w, l, h = e['size']
    x, y = np.meshgrid((np.arange(nc) + .5) / nc - .5, (np.arange(nr) + .5) / nr - .5)
    loc = np.stack([w * x, l * y, x * 0 + h / 2 + EPS], -1).reshape(-1, 3)
    return np.asarray(e['center']) + loc @ R.T, R[:, 2]


def sun_vector(az, elev):
    a, e = math.radians(az), math.radians(elev)
    return np.array([math.cos(e) * math.sin(a), math.cos(e) * math.cos(a), math.sin(e)])


def panel_shade(e, k, B, sun):
    """(12,6) bool beam-blocked mask for panel e (index k in B), same semantics as v8.pv.shade."""
    P, n = cell_points(e)
    if sun @ n <= 0:
        return np.ones((12, 6), bool)
    return ray_hits(P, sun, B, skip=k).reshape(12, 6)


# ----------------------------------------------------------------- sky
def times(cfg, date=None):
    d = pd.Timestamp(date or cfg['date']).date()
    return pd.date_range(f'{d} 00:00', periods=24, freq='h', tz=cfg['site']['tz'])


def sky(cfg, t):
    s = cfg['site']
    loc = pvlib.location.Location(s['lat'], s['lon'], s['tz'], s['altitude_m'])
    sp = loc.get_solarposition(t)
    cs = loc.get_clearsky(t, model='ineichen', solar_position=sp)
    out = pd.DataFrame(dict(zenith=sp['apparent_zenith'], azimuth=sp['azimuth'], elevation=sp['apparent_elevation'],
                            ghi=cs['ghi'].clip(lower=0), dni=cs['dni'].clip(lower=0), dhi=cs['dhi'].clip(lower=0)), index=t)
    out['dni_extra'] = pvlib.irradiance.get_extra_radiation(t).values
    out['airmass'] = pvlib.atmosphere.get_relative_airmass(out['zenith']).values
    hours = np.arange(24)
    a = cfg['ambient_c']
    out['temp_air'] = a['mean'] + a['amplitude'] * np.cos(2 * np.pi * (hours - 15) / 24)
    return out


def tracker_angles(sk, gcr, max_angle, backtrack):
    """pvlib single-axis: horizontal N-S axis. Returns list of (yaw_deg, tilt_deg); stow flat at night."""
    tr = pvlib.tracking.singleaxis(sk['zenith'], sk['azimuth'], axis_tilt=0, axis_azimuth=180, max_angle=max_angle,
                                   backtrack=backtrack, gcr=gcr)
    out = []
    for th, saz, el in zip(tr['tracker_theta'], tr['surface_azimuth'], sk['elevation']):
        if not np.isfinite(th) or el <= 0:
            out.append((90.0, 0.0))
            continue
        tilt = abs(float(th))
        yaw = 90.0 if tilt < 1e-9 else (180.0 - float(saz) + 180.) % 360. - 180.
        out.append((round(yaw, 6), round(tilt, 6)))
    return out


def poa(sk_row, tilt, az, albedo):
    """Beam (incl. physical IAM), sky diffuse, ground diffuse on one plane for one hour."""
    if sk_row['elevation'] <= 0 or sk_row['ghi'] <= 0:
        return 0., 0., 0.
    r = pvlib.irradiance.get_total_irradiance(tilt, az, sk_row['zenith'], sk_row['azimuth'], sk_row['dni'],
                                              sk_row['ghi'], sk_row['dhi'], dni_extra=sk_row['dni_extra'],
                                              airmass=sk_row['airmass'], albedo=albedo, model='perez')
    aoi = pvlib.irradiance.aoi(tilt, az, sk_row['zenith'], sk_row['azimuth'])
    iam = float(pvlib.iam.physical(aoi)) if aoi < 90 else 0.
    f = lambda v: float(np.nan_to_num(v))
    return max(f(r['poa_direct']) * iam, 0.), max(f(r['poa_sky_diffuse']), 0.), max(f(r['poa_ground_diffuse']), 0.)


# ----------------------------------------------------------------- hourly model
def strings_of(panels):
    s = {}
    for p in panels:
        s.setdefault(p['string'], []).append(p)
    return {k: sorted(v, key=lambda e: e['column']) for k, v in sorted(s.items())}


def hourly(layout_catalogue, cfg, poses=None, crop_rows=None, section=0.1):
    """24 hourly records. poses: optional list (24) of dict id -> (yaw, tilt) for tracking panels."""
    sk = sky(cfg, times(cfg))
    mod, inv = cfg['module'], cfg['inverter']
    panels = [e for e in layout_catalogue if e['kind'] == 'panel']
    solids = [e for e in layout_catalogue if e['kind'] in SOLID]
    n_mod = len(panels)
    pac0 = n_mod * mod['pdc0_w'] / inv['dc_ac_ratio']
    sup = support_boxes(panels, section)
    if crop_rows:
        cr_ids = sorted(crop_rows)
        CP = np.concatenate([crop_rows[r] for r in cr_ids])
        cr_slices, k0 = {}, 0
        for r in cr_ids:
            cr_slices[r] = slice(k0, k0 + len(crop_rows[r]))
            k0 += len(crop_rows[r])
    svf_cache = {}
    records = []
    for h, (ts, row) in enumerate(sk.iterrows()):
        posed = panels
        pose_out = {}
        if poses is not None:
            posed = []
            for p in panels:
                yaw, tilt = poses[h][p['id']]
                q = dict(p, yaw_deg=yaw, tilt_deg=tilt)
                posed.append(q)
                pose_out[p['id']] = [*p['center'], yaw, tilt]
        B = boxes(posed + solids)
        rec = dict(hour=h, time=ts.isoformat(), sun_elevation_deg=round(float(row['elevation']), 4),
                   sun_azimuth_deg=round(float(row['azimuth']), 4), ghi_w_m2=round(float(row['ghi']), 3),
                   dni_w_m2=round(float(row['dni']), 3), dhi_w_m2=round(float(row['dhi']), 3),
                   temp_air_c=round(float(row['temp_air']), 3))
        dc, row_dc, shaded, cells_total, poa_sum = 0., {}, 0, 0, 0.
        if row['elevation'] > 0 and row['ghi'] > 0:
            sun = sun_vector(row['azimuth'], row['elevation'])
            orient_cache = {}
            irr = {}
            for k, p in enumerate(posed):
                key = (p['yaw_deg'], p['tilt_deg'])
                if key not in orient_cache:
                    orient_cache[key] = poa(row, *orientation(*key), cfg['albedo'])
                b, sd, gd = orient_cache[key]
                m = panel_shade(p, k, B, sun)
                shaded += int(m.sum())
                cells_total += m.size
                irr[p['id']] = np.where(m, 0., b) + sd + gd
            for sid, mods in strings_of(posed).items():
                cells = np.stack([irr[p['id']] for p in mods])
                gmax = float(cells.max())
                if gmax < 1.:
                    w = 0.
                else:
                    tc = float(pvlib.temperature.sapm_cell(cells.mean(), row['temp_air'], cfg['wind_ms'], **TEMP))
                    watts = mod['pdc0_w'] * gmax / 1000. * (1 + mod['gamma_pdc'] * (tc - 25.))
                    w = v8pv.string(np.clip(cells / gmax, 0, 1), watts=watts)['w'] if watts > 0 else 0.
                    poa_sum += float(cells.mean()) * len(mods)
                dc += w
                rid = mods[0]['row_id']
                row_dc[rid] = row_dc.get(rid, 0.) + w
        ac = float(pvlib.inverter.pvwatts(dc, pac0 / inv['eta_inv_nom'], inv['eta_inv_nom'])) if dc > 0 else 0.
        rec.update(dc_w=round(dc, 3), ac_w=round(max(ac, 0.), 3), clipped=bool(ac >= pac0 - 1e-6 and dc > 0),
                   row_dc_w={k: round(v, 3) for k, v in sorted(row_dc.items())},
                   poa_mean_w_m2=round(poa_sum / n_mod, 3),
                   shaded_cell_fraction=round(shaded / cells_total, 6) if cells_total else 0.)
        rec['crop_light'] = {}
        if crop_rows and row['elevation'] > 0 and row['ghi'] > 0:
            occ = boxes(posed + sup)
            key = 'fixed' if poses is None else h
            if key not in svf_cache:
                svf_cache[key] = sky_view(CP, occ)
            svf = svf_cache[key]
            unshaded = ~ray_hits(CP, sun_vector(row['azimuth'], row['elevation']), occ)
            g = row['dni'] * math.sin(math.radians(row['elevation'])) * unshaded + row['dhi'] * svf
            for r in cr_ids:
                s = cr_slices[r]
                rec['crop_light'][r] = dict(ground_w_m2=round(float(g[s].mean()), 3),
                                            open_w_m2=round(float(row['ghi']), 3),
                                            fraction=round(float(g[s].mean() / row['ghi']), 6),
                                            beam_unshaded=round(float(unshaded[s].mean()), 6))
        rec['panel_poses'] = pose_out
        records.append(rec)
    return records, dict(pac0_w=pac0, pdc0_w=n_mod * mod['pdc0_w'], modules=n_mod)


def sky_view(P, B, n_el=8, n_az=24):
    """Isotropic sky-view factor for horizontal receivers (cosine-weighted, stratified hemisphere)."""
    vis = np.zeros(len(P))
    tot = 0.
    for i in range(n_el):
        z0, z1 = i * (math.pi / 2) / n_el, (i + 1) * (math.pi / 2) / n_el
        wgt = (math.sin(z1) ** 2 - math.sin(z0) ** 2) / n_az  # integral of cos(z) sin(z) over the band
        z = (z0 + z1) / 2
        for j in range(n_az):
            a = 2 * math.pi * (j + .5) / n_az
            d = np.array([math.sin(z) * math.sin(a), math.sin(z) * math.cos(a), math.cos(z)])
            vis += wgt * ~ray_hits(P, d, B)
            tot += wgt
    return vis / tot


# ----------------------------------------------------------------- annual sanity (Dubai)
TMY = Path('data/v8energy/cache/pvgis/dubai_tmy_2005-2023_h1.json')


def _tmy(path=TMY):
    if not Path(path).is_file():
        raise FileNotFoundError(
            f"Missing offline PVGIS weather file {path}. Restore the pinned cache or run "
            "python -c 'from v8.energy.weather import fetch_pvgis_tmy; fetch_pvgis_tmy()' "
            "from the repository root for the default Dubai fixture."
        )
    d = json.loads(Path(path).read_text())
    rows = d['outputs']['tmy_hourly']
    t = pd.to_datetime([r['time(UTC)'] for r in rows], format='%Y%m%d:%H%M', utc=True)
    t = pd.DatetimeIndex([x.replace(year=1990) for x in t])
    df = pd.DataFrame(dict(ghi=[r['G(h)'] for r in rows], dni=[r['Gb(n)'] for r in rows], dhi=[r['Gd(h)'] for r in rows],
                           temp_air=[r['T2m'] for r in rows], wind=[r['WS10m'] for r in rows]), index=t).sort_index()
    return df


def annual_sanity(site, gcr=0.35, fixed_tilt=25., max_angle=60., gamma=-0.0035, dc_ac=1.2, eta=0.96, path=TMY):
    """Unshaded annual specific yield, fixed 25 deg south vs backtracking N-S tracker, cached PVGIS TMY (offline).
    Backtracking removes row-to-row beam shading by construction (infinite-row geometry), so unshaded POA is the
    consistent comparison; diffuse masking and end effects are not modelled."""
    df = _tmy(path)
    src = f'PVGIS 5.3 TMY 2005-2023 cached at {path}'
    t = df.index + pd.Timedelta(minutes=30)
    loc = pvlib.location.Location(site['lat'], site['lon'], 'UTC', site['altitude_m'])
    sp = loc.get_solarposition(t)
    dne = pvlib.irradiance.get_extra_radiation(t).values
    am = pvlib.atmosphere.get_relative_airmass(sp['apparent_zenith'].values)
    tr = pvlib.tracking.singleaxis(sp['apparent_zenith'], sp['azimuth'], axis_tilt=0, axis_azimuth=180,
                                   max_angle=max_angle, backtrack=True, gcr=gcr)
    arms = dict(fixed=(np.full(len(t), fixed_tilt), np.full(len(t), 180.)),
                tracker=(tr['surface_tilt'].fillna(0).values, tr['surface_azimuth'].fillna(90).values))
    out = dict(source=src, gcr=gcr, fixed_tilt_deg=fixed_tilt, max_angle_deg=max_angle, dc_ac_ratio=dc_ac,
               temperature_model='SAPM open_rack_glass_polymer', transposition='Perez', iam='physical')
    for name, (tilt, az) in arms.items():
        r = pvlib.irradiance.get_total_irradiance(tilt, az, sp['apparent_zenith'].values, sp['azimuth'].values,
                                                  df['dni'].values, df['ghi'].values, df['dhi'].values,
                                                  dni_extra=dne, airmass=am, model='perez', albedo=0.3)
        aoi = pvlib.irradiance.aoi(tilt, az, sp['apparent_zenith'].values, sp['azimuth'].values)
        beam = np.nan_to_num(np.asarray(r['poa_direct'], float)) * np.nan_to_num(pvlib.iam.physical(aoi))
        g = np.clip(beam + np.nan_to_num(np.asarray(r['poa_diffuse'], float)), 0, None)
        g[sp['apparent_elevation'].values <= 0] = 0
        tc = pvlib.temperature.sapm_cell(g, df['temp_air'].values, df['wind'].values, **TEMP)
        dc = g / 1000. * (1 + gamma * (tc - 25.))  # per kW DC
        ac = np.asarray(pvlib.inverter.pvwatts(dc, 1. / dc_ac / eta, eta), float).clip(0)
        out[name] = dict(poa_kwh_m2=round(float(g.sum()) / 1000, 2), dc_kwh_per_kwp=round(float(dc.sum()), 2),
                         ac_kwh_per_kwp=round(float(ac.sum()), 2))
    out['tracker_over_fixed_ac'] = round(out['tracker']['ac_kwh_per_kwp'] / out['fixed']['ac_kwh_per_kwp'], 4)
    out['expected_range'] = [1.10, 1.40]
    out['pass'] = bool(out['expected_range'][0] <= out['tracker_over_fixed_ac'] <= out['expected_range'][1])
    return out
