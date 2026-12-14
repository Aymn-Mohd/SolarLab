"""CLI: python -m v8.energy {fetch,qa,paired,annual,example} ... (run from the SolarLab checkout root)."""
import argparse
import json
import sys
import time
from pathlib import Path

from . import study, weather


def main(argv=None):
    ap = argparse.ArgumentParser(prog='python -m v8.energy')
    sub = ap.add_subparsers(dest='cmd', required=True)
    f = sub.add_parser('fetch', help='download (or reuse cache) PVGIS + NASA POWER and write offline CSVs')
    f.add_argument('--years', type=int, nargs='+', default=[2023])
    f.add_argument('--database', default='PVGIS-SARAH3')
    f.add_argument('--no-tmy', action='store_true')
    f.add_argument('--offline', action='store_true', help='fail instead of downloading')
    f.add_argument('--out', default='data/v8energy/weather')
    f.add_argument('--cache', default='data/v8energy/cache')
    q = sub.add_parser('qa', help='re-run timestamp/irradiance QA on an offline CSV')
    q.add_argument('csv')
    for name in ('paired', 'annual'):
        p = sub.add_parser(name)
        p.add_argument('csv')
        p.add_argument('--seed', type=int, default=100)
        p.add_argument('--out', required=True)
        p.add_argument('--topology', choices=['full72', 'half144'], default='full72')
        p.add_argument('--mppt', choices=['global', 'local'], default='global')
        p.add_argument('--no-fill', action='store_true', help='keep PVGIS daytime_missing rows as zeros')
        if name == 'paired':
            p.add_argument('--day', default=None, help='UTC date of day 0 (default: clearest March day)')
            p.add_argument('--horizon', type=int, default=7)
        else:
            p.add_argument('--wash-every-days', type=int, default=None)
            p.add_argument('--start', default=None)
            p.add_argument('--end', default=None)
    a = ap.parse_args(argv)
    t0 = time.time()
    if a.cmd == 'fetch':
        paths = weather.build_site_weather(a.out, a.cache, years=tuple(a.years), database=a.database,
                                           offline=a.offline, with_tmy=not a.no_tmy)
        print(json.dumps(paths, indent=1))
        return 0
    df, meta = weather.load_csv(a.csv)
    if a.cmd == 'qa':
        rep = weather.qa(df, meta)
        print(json.dumps(rep, indent=1))
        return 0 if rep['pass'] else 2
    filled = []
    if not a.no_fill:
        df, filled = weather.fill_gaps(df, meta)
    plant = study.Plant(study.el.cec_module(topology=a.topology),
                        inverter=study.el.Inverter(mppt_mode=a.mppt))
    if a.cmd == 'paired':
        res = study.run_paired(df, meta, a.seed, a.day, a.horizon, plant)
    else:
        if a.start or a.end:
            df = df.loc[a.start:a.end]
        res = study.run_annual(df, meta, a.seed, plant, a.wash_every_days)
    res['weather']['filled_rows_utc'] = filled
    res['weather']['fill'] = 'none' if a.no_fill else 'clear-sky-index interpolation (synthetic) for daytime_missing rows'
    res['runtime_s'] = round(time.time() - t0, 2)
    res['command'] = ' '.join(['python -m v8.energy', *sys.argv[1:]]) if argv is None else ' '.join(argv)
    path, sha = study.export_json(res, a.out)
    print(path, sha, res['runtime_s'], 's')
    return 0


if __name__ == '__main__':
    sys.exit(main())
