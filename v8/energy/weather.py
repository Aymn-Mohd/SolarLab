"""v0.8.4 site weather replay: PVGIS hourly irradiance, separate NASA POWER rainfall, offline CSV and QA.

Conventions (all enforced by ``load_csv`` and the tests):

* Every timestamp is UTC. The canonical row label ``utc`` is the start of the hour. ``sample_utc`` keeps
  the original PVGIS stamp (PVGIS-SARAH3 values are instantaneous at HH:MM and PVGIS treats them as the
  hourly mean; ERA5 rows are stamped HH:30).
* Irradiance stays in the plane of array, split into PVGIS components: ``beam_poa`` = Gb(i),
  ``sky_poa`` = Gd(i), ``ground_poa`` = Gr(i), all W/m2. PVGIS horizon setting, tilt and azimuth are recorded.
  Azimuth uses the pvlib convention (180 = south); the PVGIS ``aspect`` is azimuth - 180.
* Weather is all-sky. Do not apply a second cloud loss (``assert_no_second_cloud``).
* Rainfall (mm per hour) comes from a separate source (NASA POWER PRECTOTCORR, UTC) and only drives soiling.
* Historical and typical-year files are separate (``meta['type']``). Sub-hourly series are labelled synthetic.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import io
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pvlib
import requests

PVGIS_URL = 'https://re.jrc.ec.europa.eu/api/v5_3/'
NASA_URL = 'https://power.larc.nasa.gov/api/temporal/hourly/point'
# Same site as configs/farm.yaml (lat 25.2, lon 55.3, Asia/Dubai). PVGIS reports elevation 0 m there.
DUBAI = dict(name='dubai', lat=25.2, lon=55.3, altitude_m=0.0)
COLUMNS = ['utc', 'sample_utc', 'beam_poa', 'sky_poa', 'ground_poa', 'poa_global', 'temp_air', 'wind_speed',
           'solar_elevation', 'reconstructed', 'rain_mm', 'qa']
REQUIRED_META = ['source', 'type', 'horizon', 'tilt_deg', 'azimuth_deg', 'convention', 'units', 'sky']
LICENCES = {
    'pvgis': dict(
        provider='European Commission Joint Research Centre, PVGIS 5.3 API (non-interactive service)',
        terms='EC legal notice: EU-owned content is licensed CC BY 4.0 unless otherwise indicated '
              '(Commission Decision 2011/833/EU). Credit: PVGIS (c) European Union, 2001-2026. '
              'PVGIS-SARAH3 radiation is derived from EUMETSAT CM SAF SARAH-3; acknowledge CM SAF on redistribution.',
        checked='2026-12-14',
        pages=['https://commission.europa.eu/legal-notice_en',
               'https://joint-research-centre.ec.europa.eu/photovoltaic-geographical-information-system-pvgis/'
               'using-pvgis-5/api-non-interactive-service_en']),
    'nasa_power': dict(
        provider='NASA Langley Research Center POWER project, hourly API (PRECTOTCORR, MERRA-2 based)',
        terms='Free public data, no account. Cite POWER reference + data reference (service, version, access date); '
              'POWER asks for notification when data are redistributed to other researchers.',
        checked='2026-12-14',
        pages=['https://power.larc.nasa.gov/docs/referencing/']),
}


class WeatherError(ValueError):
    pass


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def cached_get(url: str, params: dict, path: Path, offline: bool = False) -> tuple[bytes, dict]:
    """Return raw bytes from ``path`` (hash-checked) or download once and store bytes + provenance beside it."""
    path = Path(path)
    prov = path.with_name(path.name + '.provenance.json')
    if path.exists():
        raw = path.read_bytes()
        p = json.loads(prov.read_text())
        if p['sha256'] != _sha(raw):
            raise WeatherError(f'cache hash mismatch: {path}')
        return raw, p
    if offline:
        raise WeatherError(f'offline mode and no cached copy: {path}')
    r = requests.get(url, params=params, timeout=180, headers={'User-Agent': 'solarlab-v8energy/0.8.4'})
    if r.status_code != 200:
        raise WeatherError(f'HTTP {r.status_code} from {r.url}: {r.text[:400]}')
    raw = r.content
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.part')
    tmp.write_bytes(raw)
    tmp.replace(path)
    p = dict(url=r.url, http_status=r.status_code, bytes=len(raw), sha256=_sha(raw), accessed_utc=_now())
    prov.write_text(json.dumps(p, indent=1))
    return raw, p


# ---------------------------------------------------------------- PVGIS
def fetch_pvgis_hourly(site=DUBAI, start=2023, end=2023, tilt=25.0, azimuth=180.0, database='PVGIS-SARAH3',
                       usehorizon=True, cache='data/v8energy/cache', offline=False):
    """Historical hourly POA components from PVGIS ``seriescalc`` (cached raw JSON). Returns (DataFrame, meta)."""
    params = dict(lat=site['lat'], lon=site['lon'], startyear=int(start), endyear=int(end), raddatabase=database,
                  components=1, angle=float(tilt), aspect=float(azimuth) - 180.0, usehorizon=int(usehorizon),
                  pvcalculation=0, outputformat='json')
    name = f"{site['name']}_{database}_{start}-{end}_t{tilt:g}_az{azimuth:g}_h{int(usehorizon)}.json"
    path = Path(cache) / 'pvgis' / name
    raw, prov = cached_get(PVGIS_URL + 'seriescalc', params, path, offline)
    parsed = pvlib.iotools.read_pvgis_hourly(path, map_variables=True)
    data = parsed[0]  # pvlib >= 0.13 returns (data, meta) with meta['inputs']; older (data, inputs, meta)
    inputs = parsed[1]['inputs'] if len(parsed) == 2 else parsed[1]
    if data.index.tz is None or data.index.tz.utcoffset(None) != dt.timedelta(0):
        raise WeatherError('PVGIS index is not UTC')
    df = pd.DataFrame(index=data.index.floor('h'))
    df['sample_utc'] = data.index
    df['beam_poa'] = data['poa_direct'].values
    df['sky_poa'] = data['poa_sky_diffuse'].values
    df['ground_poa'] = data['poa_ground_diffuse'].values
    df['temp_air'] = data['temp_air'].values
    df['wind_speed'] = data['wind_speed'].values
    df['solar_elevation'] = data['solar_elevation'].values
    df['reconstructed'] = data['Int'].astype(int).values
    md = inputs['meteo_data']
    minute = sorted(set(data.index.minute))
    out = dict(source=f"PVGIS 5.3 seriescalc {md['radiation_db']} (meteo {md['meteo_db']})", type='historical',
               database=md['radiation_db'], meteo_db=md['meteo_db'], years=[md['year_min'], md['year_max']],
               horizon=f"use_horizon={md['use_horizon']} {md.get('horizon_data')}", tilt_deg=float(tilt),
               azimuth_deg=float(azimuth), pvgis_aspect_deg=float(azimuth) - 180.0, sky='all-sky',
               site=dict(site, pvgis_elevation_m=inputs['location']['elevation']),
               convention=f'UTC; utc = hour start; sample_utc = original PVGIS stamp (minute {minute}); '
                          'values instantaneous at sample time, used as hourly mean (PVGIS user manual)',
               units='W/m2 irradiance, degC, m/s, mm/h rain', sample_minutes=minute,
               raw=dict(path=str(path), **prov), licence=LICENCES['pvgis'])
    return df, out


TMY_EVIDENCE = ('PVGIS labels TMY rows HH:00 but builds them from SARAH3 hourly records stamped HH:08. Dubai TMY '
                'night check (sun < -1 deg, GHI > 5 W/m2): 0 rows at +0 and +8 min, 32 at +30, 219 at +60 '
                '(2026-12-14). Sample minute 8 is an inference, not a documented PVGIS convention.')


def fetch_pvgis_tmy(site=DUBAI, startyear=2005, endyear=2023, tilt=25.0, azimuth=180.0, usehorizon=True,
                    cache='data/v8energy/cache', offline=False, sample_minute=8):
    """Typical meteorological year (PVGIS ``tmy``), transposed to the plane with pvlib Perez. Kept separate."""
    params = dict(lat=site['lat'], lon=site['lon'], startyear=startyear, endyear=endyear,
                  usehorizon=int(usehorizon), outputformat='json')
    path = Path(cache) / 'pvgis' / f"{site['name']}_tmy_{startyear}-{endyear}_h{int(usehorizon)}.json"
    raw, prov = cached_get(PVGIS_URL + 'tmy', params, path, offline)
    data, months, inputs, meta = _read_tmy(path)
    loc = pvlib.location.Location(site['lat'], site['lon'], 'UTC', site['altitude_m'])
    sample = data.index + pd.Timedelta(minutes=sample_minute)  # see TMY_EVIDENCE
    sp = loc.get_solarposition(sample)
    poa = pvlib.irradiance.get_total_irradiance(
        tilt, azimuth, sp['apparent_zenith'].values, sp['azimuth'].values, data['dni'].values,
        data['ghi'].values, data['dhi'].values, dni_extra=pvlib.irradiance.get_extra_radiation(sample).values,
        airmass=pvlib.atmosphere.get_relative_airmass(sp['apparent_zenith'].values), model='perez', albedo=0.2)
    df = pd.DataFrame(index=data.index)
    df['sample_utc'] = sample
    df['beam_poa'] = np.nan_to_num(np.asarray(poa['poa_direct'], float)).clip(0)
    df['sky_poa'] = np.nan_to_num(np.asarray(poa['poa_sky_diffuse'], float)).clip(0)
    df['ground_poa'] = np.nan_to_num(np.asarray(poa['poa_ground_diffuse'], float)).clip(0)
    df['temp_air'] = data['temp_air'].values
    df['wind_speed'] = data['wind_speed'].values
    df['solar_elevation'] = sp['elevation'].values
    df['reconstructed'] = 0
    out = dict(source='PVGIS 5.3 tmy (horizontal GHI/DNI/DHI) transposed by pvlib Perez, albedo 0.2',
               type='typical', database=inputs['meteo_data'].get('radiation_db'), months_selected=months,
               horizon=f"use_horizon={inputs['meteo_data'].get('use_horizon')}", tilt_deg=float(tilt),
               azimuth_deg=float(azimuth), pvgis_aspect_deg=float(azimuth) - 180.0, sky='all-sky',
               site=dict(site), units='W/m2 irradiance, degC, m/s, mm/h rain',
               convention=f'UTC; synthetic calendar year 1990 from TMY months; utc = hour start; transposition '
                          f'at HH:{sample_minute:02d} (inferred)', tmy_time_evidence=TMY_EVIDENCE,
               sample_minutes=[sample_minute], raw=dict(path=str(path), **prov), licence=LICENCES['pvgis'])
    return df, out


def _read_tmy(path):
    d = json.loads(Path(path).read_text())
    rows = d['outputs']['tmy_hourly']
    t = pd.to_datetime([r['time(UTC)'] for r in rows], format='%Y%m%d:%H%M', utc=True)
    t = t.map(lambda x: x.replace(year=1990))
    data = pd.DataFrame(dict(ghi=[r['G(h)'] for r in rows], dni=[r['Gb(n)'] for r in rows],
                             dhi=[r['Gd(h)'] for r in rows], temp_air=[r['T2m'] for r in rows],
                             wind_speed=[r['WS10m'] for r in rows]), index=pd.DatetimeIndex(t)).sort_index()
    months = [dict(month=m['month'], year=m['year']) for m in d['outputs']['months_selected']]
    return data, months, d['inputs'], d.get('meta', {})


# ---------------------------------------------------------------- rainfall
def fetch_nasa_rain(site=DUBAI, years=(2023,), cache='data/v8energy/cache', offline=False):
    """Hourly corrected precipitation (mm/h, UTC) from NASA POWER, one cached CSV per year."""
    parts, provs = [], []
    for y in years:
        params = {'parameters': 'PRECTOTCORR', 'community': 'RE', 'longitude': site['lon'],
                  'latitude': site['lat'], 'start': f'{y}0101', 'end': f'{y}1231', 'format': 'CSV',
                  'time-standard': 'UTC'}
        path = Path(cache) / 'nasa_power' / f"{site['name']}_PRECTOTCORR_{y}_utc.csv"
        raw, prov = cached_get(NASA_URL, params, path, offline)
        text = raw.decode()
        header = []
        if '-END HEADER-' in text:
            head, text = text.split('-END HEADER-', 1)
            header = [h.strip() for h in head.splitlines() if h.strip()]
            text = text.strip()
        if 'time-standard=UTC' not in prov['url'] and not any('UTC' in h for h in header):
            raise WeatherError('NASA POWER file is not marked UTC')
        f = pd.read_csv(io.StringIO(text))
        idx = pd.to_datetime(dict(year=f.YEAR, month=f.MO, day=f.DY, hour=f.HR), utc=True)
        s = pd.Series(f.PRECTOTCORR.values.astype(float), index=idx)
        parts.append(s.where(s > -990))  # -999 fill -> NaN
        provs.append(dict(path=str(path), header=header[:12], **prov))
    rain = pd.concat(parts).sort_index()
    rain = rain[~rain.index.duplicated()]
    return rain, dict(source='NASA POWER hourly PRECTOTCORR (UTC, mm/h)', files=provs, licence=LICENCES['nasa_power'])


def tmy_rain(months, site=DUBAI, cache='data/v8energy/cache', offline=False):
    """Rain for a TMY: each month taken from the same source year PVGIS selected for that month."""
    years = sorted({m['year'] for m in months})
    rain, meta = fetch_nasa_rain(site, years, cache, offline)
    out = []
    for m in months:
        s = rain[(rain.index.year == m['year']) & (rain.index.month == m['month'])]
        s = s[~((s.index.month == 2) & (s.index.day == 29))]
        out.append(pd.Series(s.values, index=s.index.map(lambda x: x.replace(year=1990))))
    meta['assembly'] = 'TMY month-by-month from the PVGIS-selected source year'
    return pd.concat(out).sort_index(), meta


# ---------------------------------------------------------------- canonical frame, QA, CSV
def combine(irr: pd.DataFrame, irr_meta: dict, rain: pd.Series | None, rain_meta: dict | None):
    df = irr.copy()
    df['poa_global'] = df[['beam_poa', 'sky_poa', 'ground_poa']].sum(axis=1)
    if rain is None:
        df['rain_mm'] = np.nan
    else:
        df['rain_mm'] = rain.reindex(df.index).values
    meta = dict(irr_meta, rain=rain_meta or dict(source='none'))
    return df, meta


def qa(df: pd.DataFrame, meta: dict, clearsky_factor=1.25, clearsky_margin=50.0):
    """Timestamp and irradiance quality checks. Adds a ``qa`` column (``;``-joined flags) and returns a report.

    Raises WeatherError for structural failures (non-UTC, duplicate, non-hourly, mixed sample minutes).
    Value problems are flagged, never silently changed.
    """
    idx = df.index
    if idx.tz is None or idx.tz.utcoffset(None) != dt.timedelta(0):
        raise WeatherError('index must be UTC')
    if idx.has_duplicates or not idx.is_monotonic_increasing:
        raise WeatherError('duplicate or unsorted timestamps')
    steps = np.diff(idx.asi8) / 1e9
    gaps = int(np.sum(steps != 3600))
    if gaps:
        raise WeatherError(f'{gaps} non-hourly steps')
    sample = pd.DatetimeIndex(df['sample_utc'])
    offs = sorted(set(((sample - idx).total_seconds() / 60).astype(int)))
    if len(offs) != 1 or not 0 <= offs[0] < 60:
        raise WeatherError(f'inconsistent sample offsets {offs}')
    site = meta['site']
    loc = pvlib.location.Location(site['lat'], site['lon'], 'UTC', site.get('altitude_m', 0))
    sp = loc.get_solarposition(sample)
    sp_start = loc.get_solarposition(idx)
    missing = (sp['elevation'].values > 5) & (df['poa_global'].values <= 0) & (df['solar_elevation'].values <= 0)
    day = (sp['elevation'].values > 5) & ~missing
    d_sample = np.abs(df['solar_elevation'].values - sp['elevation'].values)[day]
    d_start = np.abs(df['solar_elevation'].values - sp_start['elevation'].values)[day]
    cs = loc.get_clearsky(sample, model='ineichen', solar_position=sp)
    poa_cs = pvlib.irradiance.get_total_irradiance(
        meta['tilt_deg'], meta['azimuth_deg'], sp['apparent_zenith'], sp['azimuth'], cs['dni'], cs['ghi'],
        cs['dhi'], model='isotropic', albedo=0.2)['poa_global'].fillna(0).values
    extra = pvlib.irradiance.get_extra_radiation(sample).values
    g = df['poa_global'].values
    comp = df[['beam_poa', 'sky_poa', 'ground_poa']].values
    flags = [[] for _ in range(len(df))]

    def mark(mask, name):
        for i in np.flatnonzero(mask):
            flags[i].append(name)
    mark(~np.isfinite(comp).all(1), 'nonfinite')
    mark((comp < 0).any(1), 'negative')
    mark((sp['elevation'].values < -1) & (g > 5), 'night_irradiance')
    mark(g > clearsky_factor * poa_cs + clearsky_margin, 'above_clearsky')
    mark(df['beam_poa'].values > extra, 'beam_above_extraterrestrial')
    mark(df['reconstructed'].values != 0, 'pvgis_reconstructed')
    mark(missing, 'daytime_missing')
    rain = df['rain_mm'].values
    mark(~np.isfinite(rain), 'rain_missing')
    mark(np.isfinite(rain) & (rain < 0), 'rain_negative')
    df['qa'] = [';'.join(f) for f in flags]
    years = {}
    for y, part in df.groupby(df.index.year):
        years[int(y)] = dict(hours=len(part), poa_kwh_m2=round(float(part.poa_global.sum() / 1000), 2),
                             beam_share=round(float(part.beam_poa.sum() / max(part.poa_global.sum(), 1e-9)), 4),
                             rain_mm=round(float(np.nansum(part.rain_mm)), 2),
                             rain_hours=int((part.rain_mm > 0.1).sum()),
                             wet_days_6mm=int((part.rain_mm.resample('D').sum() > 6).sum()))
    counts = {}
    for f in flags:
        for k in f:
            counts[k] = counts.get(k, 0) + 1
    ratio = np.divide(g, poa_cs, out=np.full_like(g, np.nan), where=poa_cs > 200)
    rep = dict(rows=len(df), start=str(idx[0]), end=str(idx[-1]), hourly_gaps=gaps, sample_offset_min=offs[0],
               elevation_check=dict(
                   note='PVGIS H_sun vs pvlib SPA true elevation, daylight rows excluding daytime_missing; small '
                        'error at sample_utc and larger at hour start confirms the stamp convention',
                   at_sample_mean_abs_deg=round(float(d_sample.mean()), 3),
                   at_sample_max_abs_deg=round(float(d_sample.max()), 3),
                   at_hour_start_mean_abs_deg=round(float(d_start.mean()), 3)),
               clearsky_ratio=dict(p50=round(float(np.nanpercentile(ratio, 50)), 3),
                                   p99=round(float(np.nanpercentile(ratio, 99)), 3),
                                   max=round(float(np.nanmax(ratio)), 3)),
               flags=counts, years=years,
               pass_=bool(gaps == 0 and d_sample.max() < 1.5 and counts.get('nonfinite', 0) == 0
                          and counts.get('negative', 0) == 0 and counts.get('night_irradiance', 0) == 0))
    rep['pass'] = rep.pop('pass_')
    return rep


def fill_gaps(df: pd.DataFrame, meta: dict, max_hours=3):
    """Opt-in: fill ``daytime_missing`` rows by interpolating each component's clear-sky index in time.

    Returns a copy; filled rows get ``filled_synthetic`` in ``qa``. The CSV on disk keeps the raw zeros.
    """
    out = df.copy()
    if 'qa' not in out:
        qa(out, meta)
    gap = out['qa'].str.contains('daytime_missing').values
    if not gap.any():
        return out, []
    site = meta['site']
    loc = pvlib.location.Location(site['lat'], site['lon'], 'UTC', site.get('altitude_m', 0))
    sample = pd.DatetimeIndex(out['sample_utc'])
    sp = loc.get_solarposition(sample)
    cs = loc.get_clearsky(sample, model='ineichen', solar_position=sp)
    poa = pvlib.irradiance.get_total_irradiance(
        meta['tilt_deg'], meta['azimuth_deg'], sp['apparent_zenith'], sp['azimuth'], cs['dni'], cs['ghi'],
        cs['dhi'], model='isotropic', albedo=0.2)
    ref = dict(beam_poa=poa['poa_direct'], sky_poa=poa['poa_sky_diffuse'], ground_poa=poa['poa_ground_diffuse'])
    for k, c in ref.items():
        c = c.fillna(0).values
        ratio = pd.Series(np.where(c > 10, out[k].values / np.where(c > 10, c, 1), np.nan), index=out.index)
        ratio[gap] = np.nan
        ratio = ratio.interpolate(limit=max_hours, limit_area='inside')
        fill = (ratio.values * c)
        ok = gap & np.isfinite(fill)
        out.loc[ok, k] = fill[ok].clip(0)
    out['poa_global'] = out[['beam_poa', 'sky_poa', 'ground_poa']].sum(axis=1)
    out.loc[gap, 'qa'] = out.loc[gap, 'qa'] + ';filled_synthetic'
    return out, [t.isoformat() for t in out.index[gap]]


def to_csv(df: pd.DataFrame, meta: dict, path, qa_report: dict | None = None):
    """Write the canonical offline CSV plus a JSON sidecar (same stem). Missing rain is written as 0 and flagged."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    out = df.copy()
    if 'qa' not in out:
        out['qa'] = ''
    out['rain_mm'] = out['rain_mm'].fillna(0.0)
    out.insert(0, 'utc', [t.isoformat() for t in out.index])
    out['sample_utc'] = [pd.Timestamp(t).isoformat() for t in out['sample_utc']]
    text = out[COLUMNS].to_csv(index=False, float_format='%.4f', lineterminator='\n')
    path.write_text(text)
    side = dict(meta, csv_sha256=_sha(text.encode()), columns=COLUMNS, qa=qa_report,
                written_utc=_now(), writer='v8/energy/weather.py')
    path.with_suffix('.json').write_text(json.dumps(side, indent=1, default=str))
    return path


def load_csv(path, verify_hash=True):
    """Load an offline weather CSV + sidecar. Works without network. Returns (DataFrame indexed by UTC, meta)."""
    path = Path(path)
    raw = path.read_bytes()
    meta = json.loads(path.with_suffix('.json').read_text())
    for k in REQUIRED_META:
        if k not in meta:
            raise WeatherError(f'sidecar missing {k}')
    if meta['type'] not in ('historical', 'typical', 'synthetic'):
        raise WeatherError('type must be historical, typical or synthetic')
    if verify_hash and meta.get('csv_sha256') and meta['csv_sha256'] != _sha(raw):
        raise WeatherError('CSV hash does not match sidecar')
    df = pd.read_csv(io.BytesIO(raw), keep_default_na=False, na_values=[''])
    idx = pd.DatetimeIndex(pd.to_datetime(df.pop('utc'), utc=False))
    if idx.tz is None or any(t.utcoffset() != dt.timedelta(0) for t in idx[:1]):
        raise WeatherError('utc column must carry +00:00')
    df.index = idx.tz_convert('UTC')
    df['sample_utc'] = pd.to_datetime(df['sample_utc']).dt.tz_convert('UTC')
    df['qa'] = df['qa'].fillna('').astype(str)
    if np.any(np.diff(df.index.asi8) != 3600 * 10**9):
        raise WeatherError('rows must be contiguous hourly')
    for k in ('beam_poa', 'sky_poa', 'ground_poa', 'rain_mm'):
        v = df[k].values.astype(float)
        if not np.all(np.isfinite(v)) or np.any(v < 0):
            raise WeatherError(f'{k} must be finite and non-negative')
    meta['csv_sha256'] = _sha(raw)
    meta['path'] = str(path)
    return df, meta


def assert_no_second_cloud(meta: dict, cloud_model) -> None:
    """Refuse a statistical cloud multiplier (e.g. Studio ``cloud_sigma``) on all-sky measured weather."""
    if meta.get('sky') == 'all-sky' and cloud_model not in (None, 0, 0.0, False):
        raise WeatherError('all-sky weather already contains clouds; a second cloud loss would double count')


def subhourly(df: pd.DataFrame, minutes=5, method='hold'):
    """Synthetic sub-hourly POA that conserves each hour's mean exactly. Labelled ``synthetic`` per row.

    ``hold`` repeats the hourly value; ``ramp`` linearly interpolates hour centres then rescales each hour so its
    mean equals the source (negative values clipped before rescale).
    """
    if 60 % minutes:
        raise ValueError('minutes must divide 60')
    n = 60 // minutes
    t = pd.date_range(df.index[0], periods=len(df) * n, freq=f'{minutes}min', tz='UTC')
    out = pd.DataFrame(index=t)
    for k in ('beam_poa', 'sky_poa', 'ground_poa'):
        h = df[k].values.astype(float)
        if method == 'hold':
            v = np.repeat(h, n)
        elif method == 'ramp':
            x = (np.arange(len(h)) + .5) * n
            v = np.interp(np.arange(len(h) * n) + .5, x, h).clip(0).reshape(-1, n)
            m = v.mean(1, keepdims=True)
            v = np.where(m > 0, v * (h[:, None] / np.where(m > 0, m, 1)), h[:, None]).reshape(-1)
        else:
            raise ValueError(method)
        out[k] = v
    out['synthetic'] = True
    check_conservation(df, out)
    return out


def check_conservation(hourly: pd.DataFrame, sub: pd.DataFrame, tol=1e-6):
    for k in ('beam_poa', 'sky_poa', 'ground_poa'):
        m = sub[k].resample('h').mean().reindex(hourly.index).values
        err = np.nanmax(np.abs(m - hourly[k].values))
        if not err <= tol * max(1.0, float(np.nanmax(hourly[k].values))):
            raise WeatherError(f'sub-hourly {k} breaks hourly energy conservation by {err:.3g} W/m2')
    return True


def build_site_weather(out_dir='data/v8energy/weather', cache='data/v8energy/cache', site=DUBAI,
                       years=(2023,), tilt=25.0, azimuth=180.0, database='PVGIS-SARAH3', offline=False,
                       with_tmy=True):
    """Fetch (or reuse cache), combine, QA and write historical and typical-year CSVs. Returns written paths."""
    paths = {}
    for y in years:
        irr, im = fetch_pvgis_hourly(site, y, y, tilt, azimuth, database, True, cache, offline)
        rain, rm = fetch_nasa_rain(site, (y,), cache, offline)
        df, meta = combine(irr, im, rain, rm)
        rep = qa(df, meta)
        tag = database.replace('PVGIS-', '').lower()
        paths[f'historical_{y}'] = str(to_csv(df, meta, Path(out_dir) / f"{site['name']}_{tag}_{y}.csv", rep))
    if with_tmy:
        irr, im = fetch_pvgis_tmy(site, tilt=tilt, azimuth=azimuth, cache=cache, offline=offline)
        rain, rm = tmy_rain(im['months_selected'], site, cache, offline)
        df, meta = combine(irr, im, rain, rm)
        rep = qa(df, meta)
        paths['typical'] = str(to_csv(df, meta, Path(out_dir) / f"{site['name']}_tmy.csv", rep))
    return paths
