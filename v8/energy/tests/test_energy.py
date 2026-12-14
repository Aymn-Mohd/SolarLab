"""Self-contained tests for v8/energy (no network, synthetic clear-sky fixture). Run: python -m pytest v8/energy/tests -q"""
import json
import math

import numpy as np
import pandas as pd
import pvlib
import pytest

from v8.energy import electrical as el
from v8.energy import study as st
from v8.energy import weather as wx

SITE = dict(wx.DUBAI)


def fixture(days=3, start='2023-03-10', tilt=25.0, az=180.0, rain_day=None):
    idx = pd.date_range(start, periods=24 * days, freq='h', tz='UTC')
    sample = idx + pd.Timedelta(minutes=8)
    loc = pvlib.location.Location(SITE['lat'], SITE['lon'], 'UTC', 0)
    sp = loc.get_solarposition(sample)
    cs = loc.get_clearsky(sample, solar_position=sp)
    poa = pvlib.irradiance.get_total_irradiance(tilt, az, sp.apparent_zenith, sp.azimuth, cs.dni, cs.ghi, cs.dhi,
                                                model='isotropic', albedo=0.2)
    df = pd.DataFrame(index=idx)
    df['sample_utc'] = sample
    df['beam_poa'] = poa.poa_direct.fillna(0).clip(0).values
    df['sky_poa'] = poa.poa_sky_diffuse.fillna(0).clip(0).values
    df['ground_poa'] = poa.poa_ground_diffuse.fillna(0).clip(0).values
    df['temp_air'] = 25.0
    df['wind_speed'] = 3.0
    df['solar_elevation'] = sp.elevation.values
    df['reconstructed'] = 0
    rain = pd.Series(0.0, index=idx)
    if rain_day is not None:
        rain.iloc[24 * rain_day + 3] = 12.0
    meta = dict(source='test fixture', type='synthetic', horizon='none', tilt_deg=tilt, azimuth_deg=az,
                convention='UTC hour start; sample HH:08', units='W/m2', sky='all-sky', site=SITE)
    return wx.combine(df, meta, rain, dict(source='fixture'))


@pytest.fixture(scope='module')
def plant():
    return st.Plant(el.cec_module())


# ---------------------------------------------------------------- weather
def test_csv_roundtrip_and_hash(tmp_path):
    df, meta = fixture()
    rep = wx.qa(df, meta)
    assert rep['pass'] and rep['sample_offset_min'] == 8
    assert rep['elevation_check']['at_sample_max_abs_deg'] < 0.05
    p = wx.to_csv(df, meta, tmp_path / 'w.csv', rep)
    d2, m2 = wx.load_csv(p)
    assert np.allclose(d2.beam_poa.values, df.beam_poa.values, atol=1e-4)
    assert str(d2.index.tz) == 'UTC' and d2.index[0] == df.index[0]
    p.write_text(p.read_text().replace('0.0000', '0.0001', 1))
    with pytest.raises(wx.WeatherError):
        wx.load_csv(p)


def test_compatible_with_v8_pv_hourly(tmp_path):
    pv = pytest.importorskip('v8.pv')
    df, meta = fixture(days=1)
    p = wx.to_csv(df, meta, tmp_path / 'w.csv', wx.qa(df, meta))
    info, rows = pv.hourly(p)
    assert len(rows) == 24 and info['type'] == 'synthetic'


def test_qa_structural_failures():
    df, meta = fixture()
    with pytest.raises(wx.WeatherError):
        wx.qa(df.drop(df.index[5]), meta)  # gap
    bad = df.copy()
    bad.index = bad.index.tz_convert('Asia/Dubai')
    with pytest.raises(wx.WeatherError):
        wx.qa(bad, meta)
    mixed = df.copy()
    mixed.iloc[3, mixed.columns.get_loc('sample_utc')] = mixed.index[3] + pd.Timedelta(minutes=30)
    with pytest.raises(wx.WeatherError):
        wx.qa(mixed, meta)


def test_qa_value_flags():
    df, meta = fixture()
    night = int(np.flatnonzero(df.solar_elevation.values < -10)[0])
    df.iloc[night, df.columns.get_loc('poa_global')] = 300.0
    noon = int(df.poa_global.values.argmax())
    df.iloc[noon, df.columns.get_loc('poa_global')] = 2500.0
    rep = wx.qa(df, meta)
    assert rep['flags']['night_irradiance'] == 1 and rep['flags']['above_clearsky'] >= 1 and not rep['pass']
    assert 'night_irradiance' in df.qa.iloc[night]


def test_daytime_missing_flag_and_fill():
    df, meta = fixture(days=2)
    noon = int(df.poa_global.values.argmax())
    raw = df.beam_poa.iloc[noon]
    for k in ('beam_poa', 'sky_poa', 'ground_poa', 'poa_global', 'solar_elevation'):
        df.iloc[noon, df.columns.get_loc(k)] = 0.0
    rep = wx.qa(df, meta)
    assert rep['flags']['daytime_missing'] == 1 and rep['pass']
    filled, rows = wx.fill_gaps(df, meta)
    assert len(rows) == 1 and abs(filled.beam_poa.iloc[noon] / raw - 1) < 0.05
    assert 'filled_synthetic' in filled.qa.iloc[noon] and df.beam_poa.iloc[noon] == 0


def test_subhourly_conserves_hourly_energy():
    df, _ = fixture(days=1)
    for method in ('hold', 'ramp'):
        sub = wx.subhourly(df, 5, method)
        assert sub.synthetic.all() and len(sub) == 24 * 12
        assert wx.check_conservation(df, sub)


def test_no_second_cloud_loss():
    _, meta = fixture(days=1)
    wx.assert_no_second_cloud(meta, None)
    with pytest.raises(wx.WeatherError):
        wx.assert_no_second_cloud(meta, 0.35)


# ---------------------------------------------------------------- electrical
@pytest.fixture(scope='module')
def sm():
    return el.StringModel(el.cec_module(), 12)


def test_stc_matches_datasheet(sm):
    m = el.cec_module()
    p = el.mpp(sm.I, sm.module(np.full(m.shape, 1000.0), 25.0)[0])
    assert abs(p['p'] / m.pmp_stc - 1) < 0.01
    s = el.mpp(sm.I, sm.string(np.full((12,) + m.shape, 1000.0), 25.0).v)
    assert abs(s['p'] / (12 * m.pmp_stc) - 1) < 0.01
    assert abs(s['v'] / (12 * m.params['V_mp_ref']) - 1) < 0.03


def test_uniform_transmission_no_bypass(sm):
    m = el.cec_module()
    c = sm.string(np.full((12,) + m.shape, 900.0), 25.0)
    k = el.mpp(sm.I, c.v)
    full = el.mpp(sm.I, sm.string(np.full((12,) + m.shape, 1000.0), 25.0).v)['p']
    assert 0.87 < k['p'] / full < 0.91
    assert not c.bypass[k['k']].any()


def test_one_shaded_cell_activates_bypass(sm):
    m = el.cec_module()
    maps = np.full((12,) + m.shape, 1000.0)
    maps[0, 5, 0] = 50.0  # one cell in substring 0 of module 0
    c = sm.string(maps, 25.0)
    k = el.mpp(sm.I, c.v)
    clean = el.mpp(sm.I, sm.string(np.full_like(maps, 1000.0), 25.0).v)['p']
    assert [0, 0] in [[int(a), int(b)] for a, b in zip(*np.nonzero(c.bypass[k['k']]))]
    loss = 1 - k['p'] / clean
    assert 0.02 < loss < 0.04  # ~1/36 of the string (one substring of 36) plus diode drop
    soft = el.StringModel(el.cec_module(), 12, breakdown=el.PVMISMATCH_BREAKDOWN)
    cs = soft.string(maps, 25.0)
    assert not cs.bypass[el.mpp(soft.I, cs.v)['k']].any()  # -5.5 V cell avalanches before the diode conducts


def test_half_cut_lower_edge_is_less_sensitive():
    full = el.StringModel(el.cec_module(topology='full72'), 1)
    half = el.StringModel(el.cec_module(topology='half144'), 1)
    mf = np.full((1, 12, 6), 1000.0)
    mf[:, -1, :] = 300.0
    mh = np.full((1, 24, 6), 1000.0)
    mh[:, -2:, :] = 300.0
    rf = el.mpp(full.I, full.string(mf, 25.).v)['p'] / el.mpp(full.I, full.string(np.full_like(mf, 1000.), 25.).v)['p']
    rh = el.mpp(half.I, half.string(mh, 25.).v)['p'] / el.mpp(half.I, half.string(np.full_like(mh, 1000.), 25.).v)['p']
    assert rh > rf + 0.1


def test_local_mppt_can_stick_on_shaded_string(sm):
    m = el.cec_module()
    maps = np.full((12,) + m.shape, 1000.0)
    maps[:5, :, :2] = 150.0  # five modules lose one substring each: two power peaks
    c = sm.string(maps, 25.0)
    g = el.mpp(sm.I, c.v)
    loc = el.local_mpp(sm.I, c.v, start_v=0.95 * c.v.max())
    assert loc['p'] <= g['p'] + 1e-6


def test_inverter_clipping_and_window():
    inv = el.Inverter()
    ac, un = inv.ac([500.0], [14000.0])
    assert ac <= inv.paco + 1e-6 and un > ac
    ac2, un2 = inv.ac([500.0], [3000.0])
    assert abs(ac2 - un2) < 1e-6 and 0.9 < ac2 / 3000 < 1.0
    pw = el.Inverter(model='pvwatts', pdc0=10000, eta=0.96)
    a3, u3 = pw.ac([500.0], [12000.0])
    assert a3 == pytest.approx(9600.0) and u3 > a3


# ---------------------------------------------------------------- geometry and study
def test_shadow_ray_box():
    pts = np.array([[[0.0, 0.0, 0.0]]])
    box = [dict(center=[0, 0, 2], size=[1, 1, 1])]
    assert st.beam_blocked(pts, box, np.array([0, 0, 1.0]))[0, 0]
    assert not st.beam_blocked(pts, box, np.array([0, 0, -1.0]))[0, 0]
    assert not st.beam_blocked(pts, box, st.sun_vector(180, 20))[0, 0]


def test_dust_maps_match_area_mean():
    for kind in st.DUST_CASES:
        for seed in (100, 101):
            t = st.dust_map(kind, (12, 6), 12, seed)
            assert np.allclose(t.mean((1, 2)), 0.9)
    e = st.edge_from_soiling(0.2, (12, 6), 12)
    assert np.isclose(e.mean(), 0.8) and e.min() >= 0.4 - 1e-9


def test_seed_guard():
    for bad in (0, 4, 99, 110):
        with pytest.raises(ValueError):
            st.check_seed(bad)


def test_soiling_enters_once(plant):
    df, meta = fixture(days=1)
    h = max(st.hours_for(df, meta), key=lambda h: h.beam)
    ones = np.ones((12,) + plant.module.shape)
    with pytest.raises(ValueError):
        plant.evaluate(h, ones, ones * 0.9, mode='detailed', sr=0.9)
    with pytest.raises(ValueError):
        plant.evaluate(h, ones, ones * 0.9, mode='legacy_sr', sr=0.9)
    a = plant.evaluate(h, ones, ones * 0.9)
    b = plant.evaluate(h, ones, ones, mode='legacy_sr', sr=0.9)
    assert abs(a['dc'] / b['dc'] - 1) < 0.02  # uniform dust ~ SR multiplier; edge deposits are not


def test_waterfall_closes(plant):
    df, meta = fixture(days=1)
    for h in st.hours_for(df, meta):
        if h.beam + h.diffuse <= 0:
            continue
        r = plant.evaluate(h, np.ones((12,) + plant.module.shape), st.dust_map('edge_deposit', plant.module.shape, 12, 100))
        assert abs(sum(r[k] for k in st.STAGES) + r['ac'] - r['p0']) < 1e-6 * r['p0'] + 1e-9


@pytest.fixture(scope='module')
def paired(plant):
    df, meta = fixture(days=3, start='2023-03-10')
    return st.run_paired(df, meta, seed=100, day='2023-03-10', horizon=2, plant=plant)


def test_paired_study_physics(paired):
    c = paired['cases']
    assert c['clean']['electrical_ratio_day0'] == pytest.approx(1.0)
    for k in st.DUST_CASES:
        assert c[k]['dust_transmission_area_mean'] == pytest.approx(0.9)
        assert c[k]['wash_recovery_kwh_horizon'] > 0
    for k in ('clean', 'passing_cloud', 'structural_shadow', 'moving_rover', 'blind_shadow'):
        assert c[k]['wash_recovery_kwh_horizon'] == 0
    # same optical transmission, different electrical outcome: edge deposits cost more than uniform dust
    assert c['edge_deposit']['electrical_ratio_day0'] < c['uniform_dust']['electrical_ratio_day0']
    assert c['blind_shadow']['electrical_ratio_ref_hour'] == pytest.approx(c['uniform_dust']['electrical_ratio_ref_hour'], abs=2e-3)
    assert c['passing_cloud']['electrical_ratio_day0'] < 1
    assert 'transient_worst_minute' in c['moving_rover'] and 'low_sun_hour' in c['structural_shadow']


def test_paired_policies_and_determinism(paired, plant):
    rows = paired['policies']
    assert {r['mode'] for r in rows} == {'power', 'image', 'fusion'}
    assert all(r['unnecessary'] == 0 for r in rows if r['mode'] == 'fusion' and r['case'] in ('structural_shadow', 'blind_shadow', 'clean'))
    df, meta = fixture(days=3, start='2023-03-10')
    again = st.run_paired(df, meta, seed=100, day='2023-03-10', horizon=2, plant=plant)
    strip = lambda r: json.dumps({k: v for k, v in r.items() if k not in ('created_utc', 'code')}, sort_keys=True, default=str)
    assert strip(again) == strip(paired)


def test_export_strict_json(paired, tmp_path):
    p, sha = st.export_json(paired, tmp_path / 'r.json')
    data = json.loads(open(p).read())
    assert data['schema'] == st.SCHEMA and len(sha) == 64


def test_annual_kimber_and_rain_resets(plant):
    df, meta = fixture(days=4, start='2023-06-01', rain_day=2)
    res = st.run_annual(df, meta, seed=101, plant=plant, cases=['legacy_sr', 'uniform', 'edge'])
    t = res['cases']
    assert t['edge']['total']['ac'] <= t['uniform']['total']['ac'] + 1e-6
    for c in t.values():
        tot = c['total']
        assert abs(tot['p0'] - sum(tot[k] for k in st.STAGES) - tot['ac']) < 1e-2
