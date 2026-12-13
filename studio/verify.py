"""Standard-library audit for a SolarLab Studio ZIP. No extraction or pip required."""
import csv
import hashlib
import io
import json
import math
import sys
from zipfile import ZipFile


def verify(path):
    with ZipFile(path) as z:
        m = json.loads(z.read('manifest.json'))
        spec = json.loads(z.read('experiment.json'))
        layout = json.loads(z.read('layout.json'))
        config = spec['config']
        assert config['seed'] >= 5 and m['seed'] == config['seed']
        assert m['layout_sha256'] == hashlib.sha256(z.read('layout.json')).hexdigest()
        for name, value in m['sha256'].items():
            assert hashlib.sha256(z.read(name)).hexdigest() == value, name

        def records(table):
            with z.open(table + '.csv') as f:
                for row in csv.DictReader(io.TextIOWrapper(f, encoding='utf8')):
                    assert row['run'] == m['run']
                    for k, v in row.items():
                        if k not in ('run','utc','status','panel_id'):
                            assert math.isfinite(float(v)), (k, v)
                    yield row

        def check(x, y):
            assert math.isclose(float(x), float(y), rel_tol=1e-9, abs_tol=1e-6), (x,y)

        expected = list(range(0, spec['duration'], spec['interval'])) + [spec['duration']]
        ids = {p['id']:p['row'] for p in layout['panels']}
        assert len(ids) == config['rows']*config['columns']
        farm = list(records('farm'))
        mission = list(records('mission'))
        assert [int(r['t_s']) for r in farm] == expected == [int(r['t_s']) for r in mission]
        assert len(farm) == m['samples']
        panel_iter, row_iter = records('panels'), records('rows')
        for f, rover in zip(farm, mission):
            check(float(rover['used_wh'])+float(rover['battery_wh']), config['battery'])
            check(float(f['ac_wh'])+float(f['soiling_loss_wh']), f['clean_ac_wh'])
            check(float(f['ac_wh'])+float(f['cloud_delta_wh']), f['clear_sky_wh'])
            seen = set()
            ac = wh = dc = 0.
            for i in range(config['rows']):
                r = next(row_iter)
                assert (r['t_s'],int(r['row'])) == (f['t_s'],i)
                watts = 0.
                if i == 0:
                    check(r['sr'], 1.)
                for _ in range(config['columns']):
                    p = next(panel_iter)
                    key = p['panel_id']
                    assert p['t_s'] == f['t_s'] and int(p['row']) == ids[key] == i
                    assert key not in seen
                    seen.add(key)
                    check(p['sr'],r['sr'])
                    check(float(p['clean_dc_w'])*float(p['sr']),p['dc_w'])
                    watts += float(p['dc_w'])
                check(watts,r['dc_w'])
                ac += float(r['ac_w'])
                dc += watts
                wh += float(r['ac_wh'])
            check(f['dc_w'],dc)
            check(f['ac_w'],ac)
            check(f['ac_wh'],wh)
        assert next(row_iter,None) is None and next(panel_iter,None) is None
        assert m['rows'] == len(farm)*config['rows'] and m['panels'] == len(farm)*len(ids)
        check(m['ac_wh'],farm[-1]['ac_wh'])
        check(m['rover_wh'],mission[-1]['used_wh'])
        print('PASS',m['run'],m['panels'],'panel records',round(m['ac_wh']/1000,6),'kWh AC')


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Verification requires Python assertions enabled')
    verify(sys.argv[1])
