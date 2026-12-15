"""SolarLab v0.8.4 optional energy extension (CPU only, opt-in; never replaces the Studio reference or v8/pv.py).

Callable interface::

    from v8.energy import load_weather, run_paired, run_annual, export_json, Plant, cec_module

    df, meta = load_weather('data/v8energy/weather/dubai_sarah3_2023.csv')   # offline, hash-checked
    res = run_paired(df, meta, seed=100)            # shade vs dust vs cloud on one string, wash replay, policies
    export_json(res, 'data/v8energy/results/paired-100.json')
    yr = run_annual(df, meta, seed=100, wash_every_days=14)   # Kimber soiling, monthly reconciled waterfall

    # electrical building blocks
    sm = StringModel(cec_module(), modules_per_string=12)
    curve = sm.string(maps, tc=45.0)                 # maps: (12, 12, 6) W/m2 per cell
    mpp(sm.I, curve.v)                               # {'p', 'v', 'i', 'k'}; curve.bypass[k] -> (modules, 3)

    # weather building blocks (network only when not cached)
    build_site_weather(years=(2023,))               # PVGIS SARAH3 + NASA POWER rain -> CSV + JSON sidecar
    subhourly(df, minutes=5, method='ramp')          # synthetic, conserves each hourly mean

Dev seeds 100-109 only. See README.md for units, conventions, provenance and limitations.
"""
from .electrical import (Inverter, Module, StringModel, cec_inverter, cec_module, local_mpp, mpp, parallel)
from .study import (CASES, DUST_CASES, Plant, Shade, Site, VERSION, dust_map, edge_from_soiling, export_json,
                    run_annual, run_paired)
from .weather import (DUBAI, WeatherError, assert_no_second_cloud, build_site_weather, check_conservation, fill_gaps,
                      load_csv as load_weather, qa, subhourly, to_csv)

__all__ = ['Inverter', 'Module', 'StringModel', 'cec_inverter', 'cec_module', 'local_mpp', 'mpp', 'parallel',
           'CASES', 'DUST_CASES', 'Plant', 'Shade', 'Site', 'VERSION', 'dust_map', 'edge_from_soiling',
           'export_json', 'run_annual', 'run_paired', 'DUBAI', 'WeatherError', 'assert_no_second_cloud',
           'build_site_weather', 'check_conservation', 'fill_gaps', 'load_weather', 'qa', 'subhourly', 'to_csv']
