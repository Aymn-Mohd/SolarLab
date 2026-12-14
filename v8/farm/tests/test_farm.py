"""CPU tests for v8.farm. Run: python3 -m pytest -q v8/farm/tests (or python3 -m unittest)."""
import json
import math
import unittest
from pathlib import Path
import numpy as np
from v8.farm import Farm, FarmError, SiteLedger, Terrain, TileCache
from v8.farm.cli import drive

ROOT = Path(__file__).resolve().parents[3]
CONFIGS = Path(__file__).resolve().parents[1] / 'configs'
BASE = dict(seed=100, rows=5, columns=12, pitch=6.0, terrain='flat')


def cfg(name):
    return json.loads((CONFIGS / name).read_text())


class DefaultContract(unittest.TestCase):
    def setUp(self):
        self.farm = Farm(dict(BASE))

    def test_panels(self):
        p = self.farm.panels()
        self.assertEqual(len(p), 60)
        self.assertEqual(len(self.farm.catalogue), 60)  # no extras by default
        z = .6 + 2.278 * math.sin(math.radians(25)) / 2
        for e in p:
            i, j = e['row'], e['column']
            self.assertEqual(e['id'], f'r{i:03}_p{j:03}')
            self.assertEqual(e['kind'], 'panel')
            self.assertAlmostEqual(e['center'][0], (j + .5) * 1.154 - .01, places=6)
            self.assertAlmostEqual(e['center'][1], i * 6.0, places=6)
            self.assertAlmostEqual(e['center'][2], z, places=6)
            self.assertEqual(e['size'], [1.134, 2.278, 0.03])
            self.assertEqual((e['yaw_deg'], e['tilt_deg']), (0.0, 25.0))
            self.assertAlmostEqual(e['supports'][0]['top_z'], .6, places=6)
        json.loads(self.farm.to_json())

    def test_flat_terrain(self):
        self.assertIsInstance(self.farm.height(3.2, -7.1), float)
        self.assertEqual(self.farm.height(3.2, -7.1), 0.0)
        self.assertEqual(self.farm.normal(1, 2), (0.0, 0.0, 1.0))

    def test_reference_layout(self):
        path = ROOT / 'data/v8/reference/layout.json'
        if not path.exists():
            self.skipTest('no v8 reference layout')
        ref = json.loads(path.read_text())
        farm = Farm(dict(BASE, rows=ref['depth'] // 6 + 1 if 'depth' in ref else 6))
        got = {e['id']: e['center'] for e in farm.panels()}
        n = 0
        for p in ref['panels']:
            if p['id'] in got:
                n += 1
                self.assertAlmostEqual(got[p['id']][0], p['x'], places=6)
                self.assertAlmostEqual(got[p['id']][1], p['y'], places=6)
                self.assertAlmostEqual(got[p['id']][2], p['z'], places=6)
        self.assertGreater(n, 0)
        self.assertEqual(farm.route()[:2], [[-2.0, 3.0], [round(ref['span'] + 2, 6), 3.0]])

    def test_reserved_seeds(self):
        for s in range(5):
            with self.assertRaises(ValueError):
                Farm(dict(BASE, seed=s))

    def test_unknown_keys(self):
        with self.assertRaises(ValueError):
            Farm(dict(BASE, colums=3))
        with self.assertRaises(ValueError):
            Farm(dict(BASE, terrain='hilly'))


class TerrainTests(unittest.TestCase):
    def test_twin_parity(self):
        try:
            import sys
            sys.path.insert(0, str(ROOT))
            from twin import terrain as twin
        except Exception as exc:  # pragma: no cover
            self.skipTest(f'twin unavailable: {exc}')
        c = dict(grade=3, cross=1.5, rollHeight=.14, rough=.014, rut=.026, terrainSeed=103, pitch=6.0)
        t = Terrain('twin', seed=100, pitch=6.0, **{k: v for k, v in c.items() if k != 'pitch'})
        x, y = np.meshgrid(np.linspace(-20, 40, 61), np.linspace(-10, 50, 57))
        np.testing.assert_allclose(t.height(x, y), twin.height(c, x, y), atol=1e-12)

    def test_rolling_properties(self):
        t = Farm(dict(BASE, terrain='rolling')).terrain
        x, y = np.meshgrid(np.linspace(-100, 100, 201), np.linspace(-100, 100, 201))
        z = t.height(x, y)
        self.assertLess(np.abs(z).max(), .45 + .08 + 1e-9)
        self.assertGreater(z.std(), .03)
        n = t.normal_array(x, y)
        np.testing.assert_allclose(np.linalg.norm(n, axis=-1), 1, atol=1e-12)
        self.assertTrue((n[..., 2] > .95).all())
        # Normal agrees with a coarse independent finite difference.
        h = 1e-3
        gx = (t.height(5.3 + h, 7.1) - t.height(5.3 - h, 7.1)) / (2 * h)
        nx, ny, nz = t.normal(5.3, 7.1)
        self.assertAlmostEqual(nx / nz, -gx, places=5)

    def test_shared_boundaries(self):
        t = Terrain('rolling', seed=101)
        xa, ya, za = t.grid(0, 0, 8, 8, .25)
        xb, yb, zb = t.grid(8, 0, 16, 8, .25)
        self.assertEqual(xa[-1], xb[0])
        np.testing.assert_array_equal(za[:, -1], zb[:, 0])

    def test_seed_and_texture(self):
        a, b = Terrain('rolling', seed=100), Terrain('rolling', seed=101)
        self.assertNotEqual(a.height(3, 4), b.height(3, 4))
        self.assertEqual(a.height(3, 4), Terrain('rolling', seed=100).height(3, 4))
        self.assertNotEqual(float(a.texture(3, 4)), 0.0)
        # Microtexture never enters the collision height.
        self.assertEqual(a.height(3, 4), Terrain('rolling', seed=100, microtexture_m=0.0).height(3, 4))

    def test_flat_controls_zero(self):
        t = Terrain('twin', seed=100)
        self.assertEqual(t.height(12.3, 4.5), 0.0)


class LayoutTests(unittest.TestCase):
    def test_rolling_anchoring(self):
        farm = Farm(cfg('rolling.json'))
        for e in farm.panels():
            low = e['supports'][0]
            self.assertAlmostEqual(low['top_z'] - farm.height(*low['xy']), .6, places=5)
            self.assertGreaterEqual(e['min_clearance_m'], .3)
            # Low edge sits on the panel plane: centre - L/2 sin(tilt).
            self.assertAlmostEqual(e['center'][2] - 2.278 / 2 * math.sin(math.radians(e['tilt_deg'])), low['top_z'], places=5)

    def test_determinism_and_stable_ids(self):
        a = Farm(cfg('site.json'))
        b = Farm(cfg('site.json'))
        self.assertEqual(a.digest, b.digest)
        self.assertEqual(len({e['id'] for e in a.catalogue}), len(a.catalogue))
        # Adding rows keeps every existing panel identical (spatially keyed streams).
        c1 = dict(BASE, terrain='rolling', jitter=dict(position_m=.004, yaw_deg=.1, tilt_deg=.3))
        small, big = Farm(c1), Farm(dict(c1, rows=9))
        for e in small.panels():
            self.assertEqual(e, big.by_id[e['id']])

    def test_layers_independent(self):
        c1 = cfg('site.json')
        base = Farm(c1)
        c2 = json.loads(json.dumps(c1))
        c2['jitter'] = dict(position_m=0, yaw_deg=0, tilt_deg=0)
        other = Farm(c2)
        veg = lambda f: [e for e in f.catalogue if e['kind'] in ('vegetation', 'rock')]
        # Scatter candidates are keyed by world cell, not by jitter; terrain is unchanged.
        self.assertEqual(base.height(10, 10), other.height(10, 10))
        ids_a = {e['id']: e for e in veg(base)}
        ids_b = {e['id']: e for e in veg(other)}
        common = set(ids_a) & set(ids_b)
        self.assertGreater(len(common), .9 * len(ids_a))
        for k in common:
            self.assertEqual(ids_a[k], ids_b[k])

    def test_site_features(self):
        farm = Farm(cfg('site.json'))
        kinds = {e['kind'] for e in farm.catalogue}
        self.assertTrue({'panel', 'landmark', 'combiner', 'inverter', 'road', 'fence', 'vegetation', 'rock'} <= kinds)
        self.assertTrue(farm.panels()[0]['id'].startswith('b00_r000_p000'))
        self.assertEqual(farm.rejected, [])
        idx = farm.index()
        self.assertEqual(len(idx['rows']), 8 + 6 + 5)
        self.assertEqual(len(idx['corridors']), 7 + 5 + 4)
        self.assertEqual(sum(len(v) for v in idx['strings'].values()), 8 * 24 + 6 * 18 + 5 * 12)
        for c in farm.corridors:
            self.assertGreaterEqual(c['clear_width_m'], .95)
        # Rocks never inside the rover operating area.
        x0, y0, x1, y1 = farm._extent
        for e in farm.catalogue:
            if e['kind'] == 'rock':
                x, y = e['center'][:2]
                self.assertFalse(x0 <= x <= x1 and y0 <= y <= y1)

    def test_rejections(self):
        with self.assertRaises(FarmError):
            Farm(dict(BASE, pitch=3.0))  # corridor narrower than rover
        with self.assertRaises(FarmError):
            Farm(dict(BASE, terrain='rolling', low_edge=0.25))  # buried / short supports
        with self.assertRaises(FarmError):
            Farm(dict(BASE, blocks=[dict(origin=[0, 0]), dict(origin=[5, 1])]))  # overlap
        f = Farm(dict(BASE, pitch=3.0, on_reject='record'))
        self.assertTrue(f.rejected)
        with self.assertRaises(ValueError):
            Farm(dict(BASE, jitter=dict(position_m=.5, yaw_deg=0, tilt_deg=0)))
        with self.assertRaises(ValueError):
            Farm(dict(BASE, yaw_deg=45))


class TileTests(unittest.TestCase):
    def test_interface(self):
        farm = Farm(dict(BASE))
        cache = TileCache(farm, tile_m=8., radius_m=10.)
        got = cache.update(5., 3., .4, 0.)
        self.assertIsInstance(got, list)
        self.assertTrue(all(isinstance(e, dict) and e['kind'] == 'panel' for e in got))
        self.assertTrue(all(isinstance(k, tuple) and len(k) == 2 for k in cache.resident))
        self.assertEqual(cache.update(5., 3., .4, 0.), [])  # nothing new at the same pose

    def test_route_equivalence(self):
        for name in ('flat.json', 'rolling.json', 'site.json'):
            farm = Farm(cfg(name))
            for tile in (4., 8., 16.):
                cache = TileCache(farm, tile_m=tile, radius_m=10.)
                r = drive(farm, cache, step_m=.5)
                self.assertEqual(r['mismatches'], 0, (name, tile))
                self.assertTrue(r['invariant'])
                self.assertEqual(r['misses'], 0)

    def test_each_object_once(self):
        farm = Farm(cfg('site.json'))
        cache = TileCache(farm, tile_m=8., radius_m=10.)
        owners = {}
        for k, ids in cache.tiles.items():
            for oid in ids:
                self.assertNotIn(oid, owners)
                owners[oid] = k
        self.assertEqual(set(owners), {e['id'] for e in farm.catalogue})
        # Road segments and fences straddle tiles but are owned once.
        loaded = []
        for x in np.arange(-15, 80, 1.0):
            loaded += [e['id'] for e in cache.update(float(x), 20., 1., 0.)]
            self.assertTrue(cache.check())
        self.assertEqual(len(cache.objects), len(set(cache.objects)))

    def test_hysteresis(self):
        farm = Farm(dict(BASE, rows=20, columns=30))
        cache = TileCache(farm, tile_m=8., radius_m=10.)
        cache.update(40., 60.)
        churn = 0
        for k in range(40):
            cache.update(40. + (.3 if k % 2 else -.3), 60.)
            churn += len(cache.loaded_ids) + len(cache.unloaded_ids)
        self.assertEqual(churn, 0)
        cache.update(200., 60.)  # far away: everything near the old pose goes
        self.assertFalse(any(abs(k[0] * 8 - 40) < 16 and abs(k[1] * 8 - 60) < 16 for k in cache.resident))

    def test_prefetch_and_budget(self):
        farm = Farm(dict(BASE, rows=20, columns=40))
        slow = TileCache(farm, tile_m=8., radius_m=10.)
        fast = TileCache(farm, tile_m=8., radius_m=10.)
        slow.update(5., 3., 0., 0.)
        fast.update(5., 3., 4., 0.)
        self.assertTrue(slow.resident < fast.resident)
        capped = TileCache(farm, tile_m=8., radius_m=10., max_prefetch_tiles=1)
        capped.update(5., 3., 4., 0.)
        self.assertEqual(capped.misses, [])
        self.assertGreater(capped.log[-1]['prefetch_deferred'], 0)
        self.assertTrue(slow.resident <= capped.resident < fast.resident)

    def test_persistent_and_shadow(self):
        farm = Farm(cfg('site.json'))
        cache = TileCache(farm, persistent_kinds=('landmark', 'inverter'))
        first = cache.update(0., 3.)
        n = sum(e['kind'] in ('landmark', 'inverter') for e in farm.catalogue)
        self.assertEqual(sum(e['kind'] in ('landmark', 'inverter') for e in first), n)
        cache.update(100., 100.)
        self.assertEqual(sum(e['kind'] in ('landmark', 'inverter') for e in cache.objects.values()), n)
        plain = TileCache(farm)
        shadow = TileCache(farm, shadow_offset=(0., -12.))
        plain.update(10., 20.)
        shadow.update(10., 20.)
        self.assertTrue(plain.resident < shadow.resident)

    def test_unload_advance_wash_reload(self):
        farm = Farm(cfg('rolling.json'))
        control, streamed = SiteLedger(farm), SiteLedger(farm)
        cache = TileCache(farm, tile_m=8., radius_m=6.)
        cache.update(2., 3.)
        row4 = [e['id'] for e in farm.panels() if e['row'] == 4]
        before = {k: farm.by_id[k] for k in row4}
        self.assertFalse(set(row4) & set(cache.objects))  # row 4 (y=24) not resident near y=3
        for led in (control, streamed):
            led.advance(10., 400.)
            led.wash(row4[:6])
            led.fault(row4[0], 'bypass_diode')
            led.advance(5., 300.)
        cache.update(2., 24.)
        self.assertTrue(set(row4[:3]) <= set(cache.objects))
        for k in row4:
            if k in cache.objects:
                self.assertIs(cache.objects[k], before[k])
        self.assertEqual(control.checksum(), streamed.checksum())
        self.assertEqual(streamed.state[row4[0]]['cleanings'], 1)


if __name__ == '__main__':
    unittest.main()
