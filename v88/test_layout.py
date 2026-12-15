"""v0.8.8 layout preset checks: .cpu/bin/python -m pytest -q v88/test_layout.py"""
import copy
import functools
import math
import sys
import types

import numpy as np
import pytest

from v8.farm import Farm
from v88 import layout as L
from v88 import power as P

KEYS = {'preset', 'seed', 'stage', 'terrain', 'catalogue', 'route', 'power', 'bounds', 'farm_config', 'meta'}
FIXTURES = {'fence', 'gate', 'road', 'inverter', 'combiner', 'cable_tray'}


@functools.lru_cache(maxsize=None)
def built(preset, seed=100, stage='mature'):
    return L.build(preset, seed, stage)


@pytest.mark.parametrize('preset', L.PRESETS)
def test_schema_fixtures_and_rules(preset):
    d = built(preset)
    assert set(d) == KEYS
    assert d['meta']['violations'] == []
    kinds = {e['kind'] for e in d['catalogue']}
    assert FIXTURES <= kinds and 'panel' in kinds
    assert len(d['power']) == 24 and [r['hour'] for r in d['power']] == list(range(24))
    for r in d['power']:
        assert {'hour', 'dc_w', 'ac_w', 'crop_light', 'panel_poses'} <= set(r)
        assert 0 <= r['ac_w'] <= r['dc_w'] + 1e-9
        assert abs(sum(r['row_dc_w'].values()) - r['dc_w']) < 1e-2
    assert max(r['dc_w'] for r in d['power']) > 0.5 * d['meta']['dc_kwp'] * 1000
    assert d['power'][0]['dc_w'] == 0
    x0, y0, x1, y1 = d['bounds']
    assert x1 - x0 <= 40 and y1 - y0 <= 40
    assert d['meta']['first_straight_m'] >= 10
    for e in d['catalogue']:
        assert {'id', 'kind', 'center', 'size', 'tilt_deg', 'yaw_deg'} <= set(e)
    for e in d['catalogue']:
        if e['kind'] == 'panel':
            assert {'row', 'column', 'supports', 'string', 'row_id'} <= set(e)


@pytest.mark.parametrize('preset', L.PRESETS)
def test_determinism(preset):
    a = L.dumps(built(preset))
    b = L.dumps(L.build(preset, 100, 'mature'))
    assert a == b


@pytest.mark.parametrize('preset', L.PRESETS)
def test_farm_config_terrain(preset):
    d = built(preset)
    farm = Farm(d['farm_config'])
    assert farm.terrain.mode == d['terrain']
    pts = np.array([p[:2] for p in d['route']])
    assert np.allclose(farm.terrain.height_array(pts[:, 0], pts[:, 1]), [p[2] for p in d['route']], atol=1e-6)
    assert d['terrain'] == ('rolling' if preset == 'europe' else 'flat')


def test_dubai_geometry_unmodified():
    d = built('dubai')
    farm = Farm(dict(seed=100, rows=5, columns=12, pitch=6.0, terrain='flat'))
    mine = sorted((e for e in d['catalogue'] if e['kind'] == 'panel'), key=lambda e: e['id'])
    ref = sorted(farm.panels(), key=lambda e: e['id'])
    assert mine == ref and len(mine) == 60


def test_tracker_follows_sun_and_backtracks():
    d = built('tracker')
    poses = [r['panel_poses'] for r in d['power']]
    assert all(len(p) == 80 for p in poses)
    tilts = [next(iter(p.values()))[4] for p in poses]
    yaws = [next(iter(p.values()))[3] for p in poses]
    assert max(tilts) <= 60 + 1e-9 and max(tilts) > 45
    assert 90.0 in yaws and -90.0 in yaws  # east in the morning, west in the afternoon
    noon = {e['id']: [*e['center'], e['yaw_deg'], e['tilt_deg']] for e in d['catalogue'] if e['kind'] == 'panel'}
    assert noon == poses[12]
    # backtracking: no panel-on-panel beam shading in any daylight hour (fixtures excluded)
    cfg = L.load_config('tracker')
    sk = P.sky(cfg, P.times(cfg))
    panels = [e for e in d['catalogue'] if e['kind'] == 'panel']
    for h, r in enumerate(d['power']):
        if sk['elevation'].iloc[h] <= 2:
            continue
        posed = [dict(e, yaw_deg=poses[h][e['id']][3], tilt_deg=poses[h][e['id']][4]) for e in panels]
        B = P.boxes(posed)
        sun = P.sun_vector(sk['azimuth'].iloc[h], sk['elevation'].iloc[h])
        assert sum(P.panel_shade(e, k, B, sun).sum() for k, e in enumerate(posed)) == 0, h


def test_annual_tracker_vs_fixed():
    a = built('tracker')['meta']['annual_sanity']
    assert a['pass'] and 1.10 <= a['tracker_over_fixed_ac'] <= 1.40
    assert 1700 <= a['fixed']['ac_kwh_per_kwp'] <= 2300


def test_europe_2p_rolling():
    d = built('europe')
    panels = [e for e in d['catalogue'] if e['kind'] == 'panel']
    assert {e['tier'] for e in panels} == {0, 1} and len(panels) == 72
    zs = [e['center'][2] for e in panels if e['tier'] == 0]
    assert max(zs) - min(zs) > 0.05  # follows rolling ground
    assert min(e['min_clearance_m'] for e in panels) >= 0.3


def test_agrisolar_crops_stages():
    docs = {s: built('agrisolar', 100, s) for s in L.STAGES}
    ids = {s: sorted(e['id'] for e in d['catalogue'] if e['kind'] == 'crop') for s, d in docs.items()}
    assert ids['seedling'] == ids['mid'] == ids['mature'] == ids['harvested'] and ids['mature']
    d = docs['mature']
    crops = [e for e in d['catalogue'] if e['kind'] == 'crop']
    assert {e['crop'] for e in crops} == {'lettuce', 'wheat', 'vine'}
    assert {e['species'] for e in crops} == set(L.SPECIES.values())
    kinds = {e['kind'] for e in d['catalogue']}
    assert {'irrigation', 'lane', 'trellis'} <= kinds
    low = min(L.panel_low_z(e) for e in d['catalogue'] if e['kind'] == 'panel')
    assert 4.0 <= low <= 5.0
    hgt = {s: {c: np.mean([e['size'][2] for e in docs[s]['catalogue'] if e.get('crop') == c]) for c in L.SPECIES}
           for s in L.STAGES}
    for c in ('lettuce', 'wheat', 'vine'):
        assert hgt['seedling'][c] < hgt['mid'][c] < hgt['mature'][c]
    assert hgt['harvested']['wheat'] < hgt['mature']['wheat'] and hgt['harvested']['lettuce'] < hgt['mature']['lettuce']
    lit = [r for r in d['power'] if r['crop_light']]
    assert lit and set(lit[0]['crop_light']) == set(d['meta']['crop_light_daily'])
    for r in lit:
        for v in r['crop_light'].values():
            assert 0 <= v['fraction'] <= 1.0 + 1e-9
    assert d['meta']['dropped_crops'] == 0


def test_seeds_differ_and_guard():
    a, b = built('agrisolar', 100), built('agrisolar', 101)
    ca = [(e['id'], e['crop'], e['center']) for e in a['catalogue'] if e['kind'] == 'crop']
    cb = [(e['id'], e['crop'], e['center']) for e in b['catalogue'] if e['kind'] == 'crop']
    assert ca != cb
    with pytest.raises(ValueError):
        L.build('dubai', 3)


def test_validator_catches_violations():
    d = copy.deepcopy(built('dubai'))
    cfg = L.load_config('dubai')
    x, y, _ = d['route'][3]
    d['catalogue'].append(dict(id='bad_inv', kind='inverter', center=[x, y, 1.1], size=[2, 1.2, 2.2], yaw_deg=0., tilt_deg=0.))
    v, _ = L.validate(d, cfg)
    assert any('route' in s for s in v)
    road = next(e for e in d['catalogue'] if e['kind'] == 'road')
    d['catalogue'].append(dict(id='bad_crop', kind='crop', center=road['center'], size=[.3, .3, .2], yaw_deg=0., tilt_deg=0.))
    v, _ = L.validate(d, cfg)
    assert any('crop on fixture/road' in s for s in v)


def test_vectorised_shade_matches_v8():
    # v8.sensors needs cv2 and pxr (absent in .cpu); stub only its normal() with the documented Rz(yaw) @ Rx(tilt),
    # so this compares the v8 slab/ray logic itself against the vectorised version.
    sys.modules.setdefault('v8.sensors', types.SimpleNamespace(normal=lambda o: P.rot(o['yaw_deg'], o['tilt_deg'])))
    from v8 import pv
    R = P.rot(0., 25.)
    assert abs((R @ [0, 1, 0])[2] - math.sin(math.radians(25))) < 1e-12 and (R[:, 2] @ [0, -1, 0]) > 0  # faces south
    d = built('europe')
    objs = [e for e in d['catalogue'] if e['kind'] == 'panel']
    B = P.boxes(objs)
    for az, el in ((100., 8.), (135., 20.), (250., 12.)):
        sun = P.sun_vector(az, el)
        for k in (0, 5, 30, 50):
            assert (P.panel_shade(objs[k], k, B, sun) == pv.shade(objs[k], objs, az, el)).all()
