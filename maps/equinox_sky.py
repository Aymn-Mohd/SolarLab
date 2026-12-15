"""Compute unified single-date pvlib Ineichen clear-sky tables for all 3 SolarLab sites (B1 fix).

Uses one shared equinox date (2027-03-20) and true site coordinates:
  - Sand (Dubai):               25.20 N, 55.27 E, alt   5 m, Asia/Dubai
  - Europe (Freiburg):          47.99 N,  7.84 E, alt 280 m, Europe/Berlin
  - Agrisolar (Lake Constance): 47.60 N,  9.40 E, alt 400 m, Europe/Berlin
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any

import pandas as pd
import pvlib

SHARED_DATE = "2027-03-20"

SITES: dict[str, dict[str, Any]] = {
    "sand": {
        "park_prefix": "dubai-100-",
        "label": "Sand (Dubai)",
        "lat": 25.20,
        "lon": 55.27,
        "alt": 5.0,
        "tz": "Asia/Dubai",
        "date": SHARED_DATE,
    },
    "europe": {
        "park_prefix": "europe-100-",
        "label": "Europe (Freiburg)",
        "lat": 47.99,
        "lon": 7.84,
        "alt": 280.0,
        "tz": "Europe/Berlin",
        "date": SHARED_DATE,
    },
    "agri": {
        "park_prefix": "agrisolar-100-",
        "label": "Agrisolar (Lake Constance)",
        "lat": 47.60,
        "lon": 9.40,
        "alt": 400.0,
        "tz": "Europe/Berlin",
        "date": SHARED_DATE,
    },
}


def compute_site_sky(lat: float, lon: float, alt: float, tz: str, date_str: str) -> list[dict[str, float]]:
    """Compute 24 hourly clear-sky entries matching maps/model.mjs schema."""
    loc = pvlib.location.Location(lat, lon, tz=tz, altitude=alt)
    times = pd.date_range(f"{date_str} 00:00", periods=24, freq="1h", tz=tz)
    sp = loc.get_solarposition(times)
    cs = loc.get_clearsky(times, model="ineichen")
    am_rel = pvlib.atmosphere.get_relative_airmass(sp["apparent_zenith"])
    am_abs = pvlib.atmosphere.get_absolute_airmass(am_rel, pvlib.atmosphere.alt2pres(alt))

    sky: list[dict[str, float]] = []
    for i, t in enumerate(times):
        el = float(sp["apparent_elevation"].iloc[i])
        az = float(sp["azimuth"].iloc[i])
        el_r = math.radians(el)
        az_r = math.radians(az)
        east = math.cos(el_r) * math.sin(az_r)
        north = math.cos(el_r) * math.cos(az_r)
        up = math.sin(el_r)
        dni = float(max(0.0, cs["dni"].iloc[i])) if el > 0 else 0.0
        dhi = float(max(0.0, cs["dhi"].iloc[i])) if el > 0 else 0.0
        am_val = float(am_abs.iloc[i]) if (el > 0 and math.isfinite(float(am_abs.iloc[i]))) else 38.0
        sky.append(
            {
                "hour": int(t.hour),
                "elevation": round(el, 4),
                "azimuth": round(az, 4),
                "dni": round(dni, 3),
                "dhi": round(dhi, 3),
                "east": east,
                "north": north,
                "up": up,
                "am": am_val,
            }
        )
    return sky


def build_equinox_sky(out_path: Path) -> dict[str, Any]:
    out: dict[str, Any] = {"date": SHARED_DATE, "sites": {}}
    for key, cfg in SITES.items():
        sky = compute_site_sky(cfg["lat"], cfg["lon"], cfg["alt"], cfg["tz"], cfg["date"])
        noon_el = sky[12]["elevation"]
        max_el = max(h["elevation"] for h in sky)
        out["sites"][key] = {**cfg, "noon_elevation_deg": noon_el, "max_elevation_deg": max_el, "sky": sky}
        print(
            f"SKY {key:6s}: lat={cfg['lat']:.2f} lon={cfg['lon']:.2f} tz={cfg['tz']:13s} "
            f"date={cfg['date']} noon_el={noon_el:.2f} deg max_el={max_el:.2f} deg"
        )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, indent=2))
    return out


if __name__ == "__main__":
    dst = Path(sys.argv[1] if len(sys.argv) > 1 else "results/v09/equinox_sky.json")
    build_equinox_sky(dst)
