"""Real-time weather & CAMS aerosol/dust fetcher for SolarLab Isaac Sim maps (Open-Meteo, no API key).

Usage (standalone test):
  python3 maps/live_weather.py sand --out /tmp/live_sand.json
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import urllib.parse
import urllib.request
from pathlib import Path

SITES = {
    'sand': dict(preset='dubai', name='Al Maktoum Solar Park, Dubai UAE', lat=24.755, lon=55.365, tz='Asia/Dubai', utc_offset_sec=14400),
    'dubai': dict(preset='dubai', name='Al Maktoum Solar Park, Dubai UAE', lat=24.755, lon=55.365, tz='Asia/Dubai', utc_offset_sec=14400),
    'europe': dict(preset='europe', name='Freiburg Solar Park, Germany', lat=47.999, lon=7.842, tz='Europe/Berlin', utc_offset_sec=3600),
    'agri': dict(preset='agrisolar', name='Lake Constance Agrisolar, Germany', lat=47.850, lon=9.180, tz='Europe/Berlin', utc_offset_sec=3600),
    'agrisolar': dict(preset='agrisolar', name='Lake Constance Agrisolar, Germany', lat=47.850, lon=9.180, tz='Europe/Berlin', utc_offset_sec=3600),
}


def solar_position(utc_dt: dt.datetime, lat_deg: float, lon_deg: float) -> dict:
    """Analytical NOAA/Spencer solar position (matches maps/live_weather.mjs)."""
    doy = utc_dt.timetuple().tm_yday
    utc_h = utc_dt.hour + utc_dt.minute / 60.0 + utc_dt.second / 3600.0
    gamma = (2.0 * math.pi / 365.0) * (doy - 1 + (utc_h - 12.0) / 24.0)
    eqtime = 229.18 * (
        0.000075 + 0.001868 * math.cos(gamma) - 0.032077 * math.sin(gamma)
        - 0.014615 * math.cos(2 * gamma) - 0.040849 * math.sin(2 * gamma)
    )
    decl = (
        0.006918 - 0.399912 * math.cos(gamma) + 0.070257 * math.sin(gamma)
        - 0.006758 * math.cos(2 * gamma) + 0.000907 * math.sin(2 * gamma)
        - 0.002697 * math.cos(3 * gamma) + 0.00148 * math.sin(3 * gamma)
    )
    tst = (utc_h * 60.0 + eqtime + 4.0 * lon_deg) % 1440.0
    ha = math.radians(tst / 4.0 - 180.0)
    lat = math.radians(lat_deg)
    sin_el = math.sin(lat) * math.sin(decl) + math.cos(lat) * math.cos(decl) * math.cos(ha)
    el_rad = math.asin(max(-1.0, min(1.0, sin_el)))
    el_deg = math.degrees(el_rad)
    cos_el = max(1e-6, math.cos(el_rad))
    cos_az = max(-1.0, min(1.0, (math.sin(decl) - math.sin(lat) * sin_el) / (math.cos(lat) * cos_el)))
    az_deg = math.degrees(math.acos(cos_az))
    if ha > 0:
        az_deg = 360.0 - az_deg
    az_rad = math.radians(az_deg)
    up = math.sin(el_rad)
    east = math.cos(el_rad) * math.sin(az_rad)
    north = math.cos(el_rad) * math.cos(az_rad)
    am = 1.0 / (up + 0.50572 * ((el_deg + 6.07995) ** -1.6364)) if el_deg > 0.5 else 38.0
    return dict(
        elevation=round(el_deg, 4),
        azimuth=round(az_deg, 4),
        east=round(east, 6),
        north=round(north, 6),
        up=round(up, 6),
        am=round(min(38.0, am), 4),
    )


def _get_json(url: str, timeout: float = 10.0, attempts: int = 3) -> dict:
    import time as _t
    last_exc = None
    for i in range(attempts):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'SolarLab-LiveWeather/1.0'})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode('utf-8'))
        except Exception as exc:
            last_exc = exc
            if i + 1 < attempts:
                _t.sleep(0.6 * (i + 1))
    raise last_exc


def _build_entry(time_iso: str, utc_offset_sec: int, lat: float, lon: float,
                 raw: dict, aod_val, dust_val, pm10_val) -> dict:
    local_dt = dt.datetime.fromisoformat(time_iso)
    utc_dt = local_dt - dt.timedelta(seconds=utc_offset_sec)
    sol = solar_position(utc_dt, lat, lon)
    temp_c = float(raw.get('temperature_2m', 25.0) or 25.0)
    rh_pct = float(raw.get('relative_humidity_2m', 40.0) or 40.0)
    cloud_pct = max(0.0, min(100.0, float(raw.get('cloud_cover', 0.0) or 0.0)))
    rain_mm_h = max(0.0, float(raw.get('rain', raw.get('precipitation', 0.0)) or 0.0))
    wind_mps = max(0.0, float(raw.get('wind_speed_10m', 1.5) or 1.5))
    wind_dir = float(raw.get('wind_direction_10m', 270.0) or 270.0)
    to_rad = math.radians((wind_dir + 180.0) % 360.0)
    wind_east = round(max(-1.0, min(1.0, math.sin(to_rad) * min(wind_mps, 8.0) / 8.0)), 2)
    ghi = max(0.0, float(raw.get('shortwave_radiation', 0.0) or 0.0))
    dni = max(0.0, float(raw.get('direct_normal_irradiance', 0.0) or 0.0))
    dhi = max(0.0, float(raw.get('diffuse_radiation', 0.0) or 0.0))
    aod = round(max(0.0, min(1.5, float(aod_val if aod_val is not None else 0.10))), 3)
    dust = round(max(0.0, float(dust_val if dust_val is not None else 0.0)), 1)
    pm10 = round(max(0.0, float(pm10_val if pm10_val is not None else 0.0)), 1)
    hr = local_dt.hour
    return dict(
        time=time_iso,
        hour=hr,
        temp_c=round(temp_c, 1),
        rh_pct=round(rh_pct),
        cloud_pct=round(cloud_pct),
        cloud=round(cloud_pct / 100.0, 3),
        rain_mm_h=round(rain_mm_h, 2),
        wind_mps=round(wind_mps, 2),
        wind_dir_deg=round(wind_dir),
        wind_east_mps=wind_east,
        ghi_w_m2=round(ghi, 1),
        dni_w_m2=round(dni, 1),
        dhi_w_m2=round(dhi, 1),
        aod=aod,
        dust_ug_m3=dust,
        pm10_ug_m3=pm10,
        sun=dict(hour=hr, **sol, dni=round(dni, 2), dhi=round(dhi, 2), ghi=round(ghi, 2), live_irradiance=True),
    )


def fetch_live_weather(map_key: str, live_hour: int | None = None, timeout: float = 10.0) -> dict:
    """Fetch live Open-Meteo weather + CAMS air quality for `map_key` ('sand', 'europe', 'agri').
    If `live_hour` (0..23) is specified, selects today's Open-Meteo hourly forecast for that local hour."""
    site = SITES.get(map_key, SITES['sand'])
    tz_q = urllib.parse.quote(site['tz'])
    wx_url = (
        f"https://api.open-meteo.com/v1/forecast?latitude={site['lat']}&longitude={site['lon']}"
        "&current=temperature_2m,relative_humidity_2m,precipitation,rain,cloud_cover,wind_speed_10m,wind_direction_10m,shortwave_radiation,direct_normal_irradiance,diffuse_radiation"
        "&hourly=temperature_2m,relative_humidity_2m,precipitation,rain,cloud_cover,wind_speed_10m,wind_direction_10m,shortwave_radiation,direct_normal_irradiance,diffuse_radiation"
        f"&wind_speed_unit=ms&forecast_days=1&timezone={tz_q}"
    )
    aq_url = (
        f"https://air-quality-api.open-meteo.com/v1/air-quality?latitude={site['lat']}&longitude={site['lon']}"
        "&current=aerosol_optical_depth,dust,pm10,pm2_5"
        f"&hourly=aerosol_optical_depth,dust,pm10&forecast_days=1&timezone={tz_q}"
    )
    wx = _get_json(wx_url, timeout=timeout)
    try:
        aq = _get_json(aq_url, timeout=timeout)
    except Exception:
        aq = None

    off = int(wx.get('utc_offset_seconds', site['utc_offset_sec']))
    cur_raw = wx.get('current', {})
    aq_cur = (aq or {}).get('current', {})
    current = _build_entry(
        cur_raw['time'], off, site['lat'], site['lon'], cur_raw,
        aq_cur.get('aerosol_optical_depth'), aq_cur.get('dust'), aq_cur.get('pm10'),
    )

    h_wx = wx.get('hourly', {})
    h_aq = (aq or {}).get('hourly', {})
    times = h_wx.get('time', [])
    hourly = []
    for i in range(min(24, len(times))):
        row = {k: h_wx[k][i] for k in (
            'temperature_2m', 'relative_humidity_2m', 'precipitation', 'rain', 'cloud_cover',
            'wind_speed_10m', 'wind_direction_10m', 'shortwave_radiation',
            'direct_normal_irradiance', 'diffuse_radiation',
        ) if k in h_wx}
        hourly.append(_build_entry(
            times[i], off, site['lat'], site['lon'], row,
            (h_aq.get('aerosol_optical_depth') or [None] * 24)[i] if h_aq else aq_cur.get('aerosol_optical_depth'),
            (h_aq.get('dust') or [None] * 24)[i] if h_aq else aq_cur.get('dust'),
            (h_aq.get('pm10') or [None] * 24)[i] if h_aq else aq_cur.get('pm10'),
        ))

    active = hourly[live_hour] if (live_hour is not None and 0 <= live_hour < len(hourly)) else current
    return dict(
        source='Open-Meteo + CAMS Air Quality (live)' if aq else 'Open-Meteo Weather (live)',
        license='CC-BY-4.0 (open-meteo.com)',
        map=map_key,
        site_name=site['name'],
        lat=site['lat'],
        lon=site['lon'],
        timezone=wx.get('timezone', site['tz']),
        tz_abbr=wx.get('timezone_abbreviation', ''),
        utc_offset_seconds=off,
        fetched_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
        mode=f'hourly_{live_hour:02d}' if live_hour is not None else 'realtime_now',
        observed_time=active['time'],
        active=active,
        current=current,
        hourly=hourly,
    )


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('map', nargs='?', default='sand', choices=['sand', 'europe', 'agri'])
    ap.add_argument('--live-hour', type=int, default=None, help='Preview today hourly forecast (0..23) instead of current clock')
    ap.add_argument('--out', type=Path, default=None)
    args = ap.parse_args()
    snap = fetch_live_weather(args.map, live_hour=args.live_hour)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(snap, indent=2))
    a = snap['active']
    print(
        f"LIVE_WEATHER {args.map} ({snap['site_name']}) | {snap['source']} | time={a['time']} {snap['tz_abbr']} | "
        f"T={a['temp_c']}C RH={a['rh_pct']}% Cloud={a['cloud_pct']}% Wind={a['wind_mps']}m/s Rain={a['rain_mm_h']}mm/h "
        f"AOD={a['aod']} Dust={a['dust_ug_m3']}ug/m3 | Sun el={a['sun']['elevation']}deg az={a['sun']['azimuth']}deg "
        f"DNI={a['dni_w_m2']} DHI={a['dhi_w_m2']} W/m2",
        flush=True,
    )
