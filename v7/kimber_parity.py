"""Parity of the v0.7 Studio/twin Kimber default against pvlib.soiling.kimber (actual .cpu pvlib).

Run from the repo root on CPU: .cpu/bin/python v7/kimber_parity.py [--fixture]
Writes data/v7/kimber/parity.json and parity_engine.csv. --fixture also rewrites
studio/kimber.fixture.json, the pvlib reference the node tests replay.
"""
import json, subprocess, sys, tempfile
from pathlib import Path
import numpy as np, pandas as pd, pvlib

OUT = Path('data/v7/kimber'); OUT.mkdir(parents=True, exist_ok=True)
TZ = 'Asia/Dubai'
TOL = 1e-12


def node(sc):
    with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as f:
        json.dump(sc, f)
    return json.loads(subprocess.check_output(['node', 'v7/kimber_run.mjs', f.name]))


def kimber(rain_mm, dt, rate, initial, wash_idx=(), start='2027-01-01'):
    idx = pd.date_range(start, periods=len(rain_mm), freq=pd.Timedelta(seconds=dt), tz=TZ)
    wash = [idx[i] for i in wash_idx] or None
    return pvlib.soiling.kimber(pd.Series(rain_mm, index=idx), cleaning_threshold=6,
                                soiling_loss_rate=np.asarray(rate, float), grace_period=14,
                                max_soiling=0.3, manual_wash_dates=wash, initial_soiling=initial,
                                rain_accum_period=24).values


def module_cases():
    h = 60 * 24 + 1
    c = {}
    r = np.zeros(h); r[47:49] = 3; r[49] = .1; r[960] = 7
    c['v6_reference_hourly'] = dict(dt=3600, rain=r, rate=np.full(h, .0015), initial=.12, wash=[720])
    r = np.zeros(h); r[100] = 6.0; r[200] = 3; r[223] = 3; r[300] = 3; r[323] = 3.01; r[400] = 3; r[424] = 3.01
    c['threshold_and_window_edges'] = dict(dt=3600, rain=r, rate=np.full(h, .003), initial=0)
    r = np.zeros(h); r[1000] = 8  # grace ends at hour 1023 + 336
    c['saturation_then_grace_end'] = dict(dt=3600, rain=r, rate=np.full(h, .01), initial=.05)
    rng = np.random.default_rng(100)
    rate = np.repeat(rng.uniform(0, .004, h // 24 + 1), 24)[:h]
    r = np.zeros(h); r[rng.choice(np.arange(1, h), 25, replace=False)] = rng.uniform(.5, 5, 25)
    c['varying_rate_random_rain'] = dict(dt=3600, rain=r, rate=rate, initial=.02, wash=[333, 1222])
    c['initial_above_max'] = dict(dt=3600, rain=np.zeros(h), rate=np.full(h, .002), initial=.35)
    n = 20 * 1440 + 1  # one-minute steps, local midnight at multiples of 1440 from 00:00
    r = np.zeros(n); r[1320 + 1:1320 + 241] = 2 / 60  # 2 mm/h 22:00-02:00 (8 mm across midnight)
    r[10 * 1440 + 1:10 * 1440 + 181] = 1.5 / 60       # 4.5 mm, below threshold
    c['minute_midnight_spanning'] = dict(dt=60, rain=r, rate=np.full(n, .0015), initial=.1)
    return c


def run_module():
    res, fixture = {}, {}
    for name, sc in module_cases().items():
        ref = kimber(sc['rain'], sc['dt'], sc['rate'], sc['initial'], sc.get('wash', ()))
        js = np.array(node(dict(mode='module', dt=sc['dt'], rain=sc['rain'].tolist(), rate=sc['rate'].tolist(),
                                initial=sc['initial'], wash=sc.get('wash', [])))['loss'])
        err = float(np.abs(js - ref).max())
        res[name] = dict(steps=len(ref) - 1, dt_s=sc['dt'], max_abs_loss_error=err, pass_=err < TOL,
                         cleanings=int(((ref[1:] == 0) & (ref[:-1] > 0)).sum()), final_sr=float(1 - ref[-1]))
        if sc['dt'] == 3600 and name != 'varying_rate_random_rain':
            fixture[name] = dict(dt=sc['dt'], initial=sc['initial'], wash=sc.get('wash', []),
                                 rain=sc['rain'].tolist(), rate=float(sc['rate'][0]),
                                 loss=[float('%.15g' % x) for x in ref])
    return res, fixture


def engine_case(name, config, events, duration, every=60):
    js = node(dict(mode='engine', config=config, events=events, duration=duration, every=every))
    c, f = js['c'], np.array(js['factors'])
    n = duration + 1
    keys = ['rain', 'rate', 'soil', 'wind', 'moisture']
    cur = {k: c[k] for k in keys}
    per = {k: np.zeros(n) for k in keys}
    wash, k, ev = [], 0, events
    for t in range(n):
        for key in keys: per[key][t] = cur[key]      # in effect during (t, t+1]
        while k < len(ev) and ev[k]['t'] == t:
            e = ev[k]; k += 1
            if e.get('action') == 'wash': wash.append(t)
            elif e.get('action'): raise ValueError('only wash has pvlib semantics')
            else: cur.update({x: v for x, v in e['patch'].items() if x in keys})
            for key in keys: per[key][t] = cur[key]
    # step i covers (i-1, i] under the conditions in effect after events at i-1
    shift = {key: np.concatenate([[0.], per[key][:-1]]) for key in keys}
    rain_mm = shift['rain'] * 1 / 3600
    rain_mm[0] = 0
    samples = np.array(js['samples'])
    t_idx = samples[:, 0].astype(int)
    err, rows = 0., []
    initial = np.clip(f * c['dust'] / 100, 0, .3)
    for r in range(len(f)):
        rate = c['rate'] / 100 * f[r] * shift['soil'] * (.5 + shift['wind'] / 4) * (1 - shift['moisture'] / 100)
        start = pd.Timestamp(c['date']) + pd.Timedelta(hours=c['hour'])
        ref = kimber(rain_mm, 1, rate, initial[r], wash, start=start)
        e = np.abs(samples[:, 1 + r] - ref[t_idx])
        err = max(err, float(e.max()))
        rows.append(ref[t_idx])
    table = pd.DataFrame({'t_s': t_idx, **{f'js_loss_r{r}': samples[:, 1 + r] for r in range(len(f))},
                          **{f'pvlib_loss_r{r}': rows[r] for r in range(len(f))}})
    table.insert(0, 'case', name)
    return dict(steps=duration, sample_every_s=every, rows=len(f), max_abs_loss_error=err, pass_=err < 1e-9,
                min_sr_row1=float(1 - samples[:, 2].max()), final_sr_row1=float(1 - samples[-1, 2])), table


def run_engine():
    res, tables = {}, []
    d = 3 * 86400
    ev = [dict(t=7200, patch=dict(rain=2)), dict(t=21600, patch=dict(rain=0)),     # 8 mm across local midnight
          dict(t=100000, action='wash'), dict(t=120000, patch=dict(wind=8, moisture=20)),
          dict(t=200000, patch=dict(rain=36)), dict(t=200600, patch=dict(rain=0)),  # exactly 6 mm: no clean
          dict(t=230000, patch=dict(rain=36)), dict(t=230700, patch=dict(rain=0))]  # 7 mm: clean
    for name, cfg in {'engine_seed100_flat': dict(seed=100, hour=20, dust=12, rate=.4),
                      'engine_seed101_silt': dict(seed=101, hour=20, dust=20, rate=.8, soil=1.6, wind=5)}.items():
        res[name], t = engine_case(name, cfg, ev, d)
        tables.append(t)
    pd.concat(tables).to_csv(OUT / 'parity_engine.csv', index=False)
    return res


def run_clock():
    """Twin clock (variable dt ticks <= 1 s) against pvlib at 1 s, sampled each period."""
    ev = [dict(t=7200, patch=dict(rain=2)), dict(t=21600, patch=dict(rain=0)), dict(t=50000, action='wash'),
          dict(t=60000, patch=dict(wind=6))]
    cfg = dict(seed=100, duration=86400 + 7200, period=600, events=ev, studio=dict(hour=20, dust=12, rate=.4))
    with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as f:
        json.dump(cfg, f)
    lines = [json.loads(x) for x in subprocess.check_output(['node', 'twin/clock.mjs', f.name]).splitlines()]
    eng = node(dict(mode='engine', config=dict(seed=100, hour=20, dust=12, rate=.4), events=ev,
                    duration=cfg['duration'], every=600))
    js = np.array([[1 - r['sr'] for r in l['s']['rows']] for l in lines])
    err_engine = float(np.abs(js - np.array(eng['samples'])[:, 1:]).max())
    res, _ = engine_case('clock', dict(seed=100, hour=20, dust=12, rate=.4), ev, cfg['duration'], 600)
    law = lines[-1]['checkpoint']['state']['law']
    return dict(samples=len(lines), law=law, max_abs_loss_error_vs_engine=err_engine,
                engine_vs_pvlib=res['max_abs_loss_error'], pass_=err_engine < 1e-12 and res['pass_']
                and law == 'pvlib-kimber-rolling-24h')


if __name__ == '__main__':
    module, fixture = run_module()
    report = dict(pvlib=pvlib.__version__, pandas=pd.__version__, python=sys.version.split()[0],
                  reference='pvlib.soiling.kimber(cleaning_threshold=6, grace_period=14, max_soiling=0.3, rain_accum_period=24)',
                  module=module, engine=run_engine(), clock=run_clock())
    ok = all(v['pass_'] for v in report['module'].values()) and all(v['pass_'] for v in report['engine'].values()) and report['clock']['pass_']
    report['pass'] = ok
    (OUT / 'parity.json').write_text(json.dumps(report, indent=1) + '\n')
    if '--fixture' in sys.argv:
        Path('studio/kimber.fixture.json').write_text(json.dumps(dict(pvlib=pvlib.__version__, cases=fixture)) + '\n')
    print(json.dumps(report, indent=1))
    assert ok
