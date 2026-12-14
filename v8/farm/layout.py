"""Seeded solar farm generator: one global catalogue in ENU metres.

Frames: ENU (X east, Y north, Z up), metres, degrees. A block's local frame has
columns along +X and rows along +Y, rotated by the block yaw (counter-clockwise
about +Z) and translated to the block origin. A panel is a rigid box of size
[width, length, thickness] along its local X, Y, Z axes, rotated first by
tilt_deg about local +X (so the +Y edge rises and the face points to -Y, i.e.
south when yaw is 0) and then by yaw_deg about world +Z. This matches the
existing RotateXYZ(tilt, 0, yaw) USD convention in v6/render.py.
"""
import copy
import hashlib
import json
import math
import numpy as np
from .rng import stream
from .terrain import Terrain

VERSION = 'v8-farm 0.1.0'

DEFAULTS = dict(
    seed=100, rows=5, columns=12, pitch=6.0, terrain='flat', terrain_params={},
    width=1.134, length=2.278, thickness=0.03, tilt_deg=25.0, gap=0.02, low_edge=0.6,
    origin=[0.0, 0.0], yaw_deg=0.0,
    jitter=dict(position_m=0.0, yaw_deg=0.0, tilt_deg=0.0),
    column_gap_every=0, column_gap_m=0.0, string_size=None, headland_m=4.0,
    blocks=None,
    features=dict(markers=False, combiners=False, inverters=False, roads=False, fence=False,
                  vegetation_per_100m2=0.0, rocks_per_100m2=0.0),
    road=dict(width_m=3.5, offset_m=1.0, curve_m=0.0, segment_m=4.0),
    fence=dict(margin_m=3.0, height_m=1.8, segment_m=3.0),
    rover=dict(width_m=0.55, length_m=0.70, margin_m=0.2, turn_width_m=1.5, max_slope_deg=12.0),
    limits=dict(min_clearance_m=0.3, min_support_m=0.3, max_support_m=3.0, max_block_yaw_deg=20.0,
                pitch_m=[3.0, 15.0], max_position_jitter_m=0.05, max_yaw_jitter_deg=2.0,
                max_tilt_jitter_deg=2.0, max_rows=1000, max_columns=200),
    on_reject='raise',
)
BLOCK_KEYS = ('rows', 'columns', 'pitch', 'origin', 'yaw_deg', 'column_gap_every', 'column_gap_m', 'string_size')


class FarmError(ValueError):
    """Raised for overlapping, buried or rover-infeasible structured layouts."""


def _merge(base, over):
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if k not in base:
            raise ValueError(f'unknown farm config key {k!r}')
        if isinstance(base[k], dict) and k != 'terrain_params':
            unknown = set(v) - set(base[k])
            if unknown:
                raise ValueError(f'unknown {k} keys {sorted(unknown)}')
            out[k].update(v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def _rot(yaw_deg):
    a = math.radians(yaw_deg)
    return math.cos(a), math.sin(a)


def _r6(v):
    return [round(float(x), 6) for x in v]


def footprint(entry):
    """2-D oriented footprint (cx, cy, half_x, half_y, yaw_rad) of a catalogue entry."""
    w, l, _ = entry['size']
    l_proj = l * math.cos(math.radians(entry.get('tilt_deg', 0.0)))
    return entry['center'][0], entry['center'][1], w / 2, l_proj / 2, math.radians(entry['yaw_deg'])


def corners(fp):
    cx, cy, hx, hy, a = fp
    c, s = math.cos(a), math.sin(a)
    return [(cx + c * u - s * v, cy + s * u + c * v) for u, v in ((-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy))]


def obb_overlap(f, g, tol=1e-9):
    """Separating-axis test for two oriented rectangles; touching is not overlap."""
    P, Q = corners(f), corners(g)
    for a in (f[4], f[4] + math.pi / 2, g[4], g[4] + math.pi / 2):
        ax, ay = math.cos(a), math.sin(a)
        p = [x * ax + y * ay for x, y in P]
        q = [x * ax + y * ay for x, y in Q]
        if min(p) >= max(q) - tol or min(q) >= max(p) - tol:
            return False
    return True


def half_extent(entry):
    cx, cy, hx, hy, _ = footprint(entry)
    return math.hypot(hx, hy)


class Farm:
    """Generate a farm from a config dict. See README.md for the full schema."""

    def __init__(self, config=None):
        c = _merge(DEFAULTS, config)
        self.config = c
        self.seed = int(c['seed'])
        if self.seed in range(0, 5):
            raise ValueError('seeds 0-4 are reserved for the held-out study; use 100-109 for development')
        self.terrain = Terrain(c['terrain'], seed=self.seed, pitch=c['pitch'], **c['terrain_params'])
        self.rejected = []
        self.stats = dict(scatter_candidates=0, scatter_rejected=0)
        self.blocks = self._blocks()
        self.catalogue = []
        self.corridors = []
        self.strings = {}
        self._build()
        self.by_id = {e['id']: e for e in self.catalogue}
        if len(self.by_id) != len(self.catalogue):
            raise FarmError('duplicate object IDs')

    # ---- public helpers -------------------------------------------------
    def height(self, x, y):
        return self.terrain.height(x, y)

    def normal(self, x, y):
        return self.terrain.normal(x, y)

    def texture(self, x, y):
        return self.terrain.texture(x, y)

    def panels(self):
        return [e for e in self.catalogue if e['kind'] == 'panel']

    def route(self, block=None):
        """Serpentine inspection route through corridors: list of [x, y] world waypoints."""
        pts = []
        for b in self.blocks:
            if block is not None and b['index'] != block:
                continue
            for k, cor in enumerate(c for c in self.corridors if c['block'] == b['index']):
                a, e = cor['start'][:2], cor['end'][:2]
                pts += [a, e] if k % 2 == 0 else [e, a]
        return [_r6(p) for p in pts]

    def to_json(self, **kw):
        return json.dumps(self.catalogue, sort_keys=True, **kw)

    @property
    def digest(self):
        """SHA-256 of the canonical catalogue JSON. Cached: the catalogue is treated as immutable once built; the
        cache is dropped if the list is replaced or changes length (in-place edits of entries are not tracked)."""
        key = (id(self.catalogue), len(self.catalogue))
        cached = getattr(self, '_digest', None)
        if cached is None or cached[0] != key:
            cached = (key, hashlib.sha256(self.to_json(separators=(',', ':')).encode()).hexdigest())
            self._digest = cached
        return cached[1]

    def manifest(self):
        kinds = {}
        for e in self.catalogue:
            kinds[e['kind']] = kinds.get(e['kind'], 0) + 1
        return dict(generator=VERSION, seed=self.seed, units='m, deg', frame='ENU, X east, Y north, Z up',
                    panel_convention='size [width,length,thickness] in local axes; tilt about local +X then yaw about +Z',
                    config=self.config, terrain=self.terrain.describe(), counts=kinds,
                    corridors=len(self.corridors), strings=len(self.strings), rejected=self.rejected,
                    stats=self.stats, catalogue_sha256=self.digest)

    def index(self):
        """Lightweight lookup of row, string, panel, landmark and corridor IDs."""
        rows = {}
        for e in self.panels():
            rows.setdefault(e['row_id'], []).append(e['id'])
        return dict(rows=rows, strings=self.strings,
                    landmarks=[e['id'] for e in self.catalogue if e['kind'] == 'landmark'],
                    corridors=[c['id'] for c in self.corridors])

    # ---- generation -----------------------------------------------------
    def _blocks(self):
        c, lim = self.config, self.config['limits']
        specs = c['blocks'] or [{}]
        out = []
        for k, spec in enumerate(specs):
            unknown = set(spec) - set(BLOCK_KEYS)
            if unknown:
                raise ValueError(f'unknown block keys {sorted(unknown)}')
            b = {key: copy.deepcopy(spec.get(key, c[key])) for key in BLOCK_KEYS}
            b['index'] = k
            b['prefix'] = '' if len(specs) == 1 else f'b{k:02}_'
            b['string_size'] = int(b['string_size'] or b['columns'])
            if not (1 <= b['rows'] <= lim['max_rows'] and 1 <= b['columns'] <= lim['max_columns']):
                raise ValueError(f'block {k}: rows/columns outside limits')
            if not lim['pitch_m'][0] <= b['pitch'] <= lim['pitch_m'][1]:
                raise ValueError(f'block {k}: pitch {b["pitch"]} outside {lim["pitch_m"]}')
            if abs(b['yaw_deg']) > lim['max_block_yaw_deg']:
                raise ValueError(f'block {k}: yaw {b["yaw_deg"]} exceeds ±{lim["max_block_yaw_deg"]}')
            out.append(b)
        j = c['jitter']
        if (abs(j['position_m']) > lim['max_position_jitter_m'] or abs(j['yaw_deg']) > lim['max_yaw_jitter_deg']
                or abs(j['tilt_deg']) > lim['max_tilt_jitter_deg']):
            raise ValueError('jitter exceeds limits')
        return out

    def _reject(self, oid, reason):
        self.rejected.append(dict(id=oid, reason=reason))
        if self.config['on_reject'] == 'raise':
            raise FarmError(f'{oid}: {reason}')

    def _world(self, b, u, v):
        c, s = _rot(b['yaw_deg'])
        return b['origin'][0] + c * u - s * v, b['origin'][1] + s * u + c * v

    def _col_x(self, b, j):
        c = self.config
        x = (j + .5) * (c['width'] + c['gap']) - c['gap'] / 2
        if b['column_gap_every']:
            x += (j // b['column_gap_every']) * b['column_gap_m']
        return x

    def _row_len(self, b):
        return self._col_x(b, b['columns'] - 1) + self.config['width'] / 2

    def _box(self, oid, kind, x, y, size, yaw, base=None, **extra):
        """Ground-anchored box: bottom on terrain at its centre unless base given."""
        z0 = self.terrain.height(x, y) if base is None else base
        e = dict(id=oid, kind=kind, center=_r6([x, y, z0 + size[2] / 2]), size=_r6(size),
                 yaw_deg=round(float(yaw), 6), tilt_deg=0.0)
        e.update(extra)
        return e

    def _panel(self, b, i, j):
        g = self._panel_geom(b, i, j)
        T = self.terrain
        return self._panel_entry(g, T.height(*g['low']), T.height(*g['high']), T.height_array(g['gx'], g['gy']))

    def _panel_rows(self, b):
        """All panels of block ``b`` (rows of columns); terrain heights for every panel in one batched query."""
        geo = [self._panel_geom(b, i, j) for i in range(b['rows']) for j in range(b['columns'])]
        n = len(geo)
        xs = np.concatenate([[g['low'][0] for g in geo], [g['high'][0] for g in geo],
                             np.stack([g['gx'] for g in geo]).ravel()])
        ys = np.concatenate([[g['low'][1] for g in geo], [g['high'][1] for g in geo],
                             np.stack([g['gy'] for g in geo]).ravel()])
        h = self.terrain.height_array(xs, ys)
        grid = h[2 * n:].reshape(n, 3, 3)
        flat = [self._panel_entry(g, float(h[k]), float(h[n + k]), grid[k]) for k, g in enumerate(geo)]
        return [flat[i * b['columns']:(i + 1) * b['columns']] for i in range(b['rows'])]

    def _panel_geom(self, b, i, j):
        c = self.config
        pid = f"{b['prefix']}r{i:03}_p{j:03}"
        rng = stream(self.seed, 'jitter', pid)
        jit = c['jitter']
        du, dv, dyaw, dtilt = rng.uniform(-1, 1, 4) * [jit['position_m'], jit['position_m'], jit['yaw_deg'], jit['tilt_deg']]
        tilt = c['tilt_deg'] + dtilt
        yaw = b['yaw_deg'] + dyaw
        t = math.radians(tilt)
        w, L = c['width'], c['length']
        u, v = self._col_x(b, j) + du, i * b['pitch'] + dv
        x, y = self._world(b, u, v)
        cy, sy = _rot(yaw)
        hl = L / 2 * math.cos(t)
        low = (x + sy * hl, y - cy * hl)
        high = (x - sy * hl, y + cy * hl)
        # Underside clearance grid (3x3 over the module) for the buried-table check.
        us = np.array([-w / 2, 0, w / 2])[:, None]
        vs = np.array([-L / 2, 0, L / 2])[None, :]
        gx = x + cy * us - sy * vs * math.cos(t)
        gy = y + sy * us + cy * vs * math.cos(t)
        return dict(b=b, i=i, j=j, pid=pid, tilt=tilt, yaw=yaw, t=t, x=x, y=y, low=low, high=high, vs=vs, gx=gx, gy=gy)

    def _panel_entry(self, g, g_low, g_high, ground):
        c = self.config
        b, i, j, pid, tilt, yaw, t, x, y = (g[k] for k in ('b', 'i', 'j', 'pid', 'tilt', 'yaw', 't', 'x', 'y'))
        low, high, vs = g['low'], g['high'], g['vs']
        w, L, th = c['width'], c['length'], c['thickness']
        z = g_low + c['low_edge'] + L / 2 * math.sin(t)
        top_high = z + L / 2 * math.sin(t)
        supports = [dict(edge='low', xy=_r6(low), ground_z=round(g_low, 6), top_z=round(g_low + c['low_edge'], 6),
                         length=round(c['low_edge'], 6)),
                    dict(edge='high', xy=_r6(high), ground_z=round(g_high, 6), top_z=round(top_high, 6),
                         length=round(top_high - g_high, 6))]
        k = j // b['string_size']
        sid = f"{b['prefix']}s{i:03}_{k:02}"
        e = dict(id=pid, kind='panel', center=_r6([x, y, z]), size=_r6([w, L, th]), yaw_deg=round(yaw, 6),
                 tilt_deg=round(tilt, 6), row=i, column=j, block=b['index'], row_id=f"{b['prefix']}r{i:03}",
                 string=sid, supports=supports)
        lim = c['limits']
        for s in supports:
            if not lim['min_support_m'] <= s['length'] <= lim['max_support_m']:
                self._reject(pid, f"support {s['edge']} length {s['length']:.3f} m outside "
                                  f"[{lim['min_support_m']}, {lim['max_support_m']}]")
        under = z + vs * math.sin(t) - th / 2 * math.cos(t)
        clear = float((under - ground).min())
        e['min_clearance_m'] = round(clear, 6)
        if clear < lim['min_clearance_m']:
            self._reject(pid, f'underside clearance {clear:.3f} m < {lim["min_clearance_m"]} (buried table)')
        return e

    def _build(self):
        c, f = self.config, self.config['features']
        cat = []
        for b in self.blocks:
            rows = self._panel_rows(b)
            for r in rows:
                for e in r:
                    cat.append(e)
                    self.strings.setdefault(e['string'], []).append(e['id'])
            self._corridors(b, rows)
            L = self._row_len(b)
            for i in range(b['rows']):
                rid = f"{b['prefix']}r{i:03}"
                if f['markers']:
                    x, y = self._world(b, -0.5, i * b['pitch'])
                    cat.append(self._box(f"{b['prefix']}lm_r{i:03}", 'landmark', x, y, [.1, .1, 1.5], b['yaw_deg'], row_id=rid))
                if f['combiners']:
                    x, y = self._world(b, L + .6, i * b['pitch'])
                    strings = sorted({e['string'] for e in rows[i]})
                    cat.append(self._box(f"{b['prefix']}cb_r{i:03}", 'combiner', x, y, [.6, .3, .8], b['yaw_deg'],
                                         row_id=rid, strings=strings))
            if f['inverters']:
                hl = c['length'] * math.cos(math.radians(c['tilt_deg'])) / 2
                x, y = self._world(b, L / 2, (b['rows'] - 1) * b['pitch'] + hl + c['headland_m'] / 2)
                cat.append(self._box(f"inv_b{b['index']:02}", 'inverter', x, y, [2.0, 1.2, 2.2], b['yaw_deg'], block=b['index']))
        self._extent = self._bbox(cat, c['headland_m'])
        if f['roads']:
            cat += self._roads()
        if f['fence']:
            cat += self._fence(cat)
        self._check_overlap(cat)
        cat += self._scatter(cat)
        self.catalogue = cat

    def _corridors(self, b, rows):
        c, rv = self.config, self.config['rover']
        need = rv['width_m'] + 2 * rv['margin_m']
        x0, x1 = -c['headland_m'] / 2, self._row_len(b) + c['headland_m'] / 2
        if c['features']['combiners']:
            usable = c['headland_m'] - 0.9
            if usable < rv['turn_width_m']:
                self._reject(f"{b['prefix']}headland", f'usable headland {usable:.2f} m < turn width {rv["turn_width_m"]}')
        elif c['headland_m'] < rv['turn_width_m']:
            self._reject(f"{b['prefix']}headland", f'headland {c["headland_m"]} m < turn width {rv["turn_width_m"]}')
        for i in range(b['rows'] - 1):
            gaps = []
            for p, q in zip(rows[i], rows[i + 1]):
                def proj(e, sign):
                    hl = e['size'][1] * math.cos(math.radians(e['tilt_deg'])) / 2
                    dyaw = math.radians(e['yaw_deg'] - b['yaw_deg'])
                    reach = hl * math.cos(dyaw) + e['size'][0] / 2 * abs(math.sin(dyaw))
                    cs, sn = _rot(-b['yaw_deg'])
                    vloc = sn * (e['center'][0] - b['origin'][0]) + cs * (e['center'][1] - b['origin'][1])
                    return vloc + sign * reach
                gaps.append(proj(q, -1) - proj(p, +1))
            clear = min(gaps)
            cid = f"{b['prefix']}c{i:03}"
            v = (i + .5) * b['pitch']
            a, e = self._world(b, x0, v), self._world(b, x1, v)
            n = max(2, int(math.ceil(abs(x1 - x0))) + 1)
            xs = np.linspace(a[0], e[0], n)
            ys = np.linspace(a[1], e[1], n)
            slope = float(self.terrain.slope_deg(xs, ys).max())
            self.corridors.append(dict(id=cid, block=b['index'], rows=[i, i + 1],
                                       start=_r6([a[0], a[1], self.terrain.height(*a)]),
                                       end=_r6([e[0], e[1], self.terrain.height(*e)]),
                                       heading_deg=b['yaw_deg'], clear_width_m=round(clear, 6),
                                       max_slope_deg=round(slope, 3)))
            if clear < need:
                self._reject(cid, f'corridor clear width {clear:.3f} m < rover need {need:.3f} m')
            if slope > rv['max_slope_deg']:
                self._reject(cid, f'corridor slope {slope:.1f} deg > {rv["max_slope_deg"]}')

    @staticmethod
    def _bbox(cat, pad):
        pts = [p for e in cat for p in corners(footprint(e))]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        return [min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad]

    def _roads(self):
        c, r = self.config, self.config['road']
        x0, y0, _, y1 = self._extent
        xr = x0 - r['offset_m'] - r['width_m'] / 2
        n = max(1, int(math.ceil((y1 - y0) / r['segment_m'])))
        ys = np.linspace(y0, y1, n + 1)
        # Curves bend the road centreline (a gentle outward bow); panels stay rigid.
        xs = xr - r['curve_m'] * np.sin(np.pi * (ys - y0) / max(y1 - y0, 1e-9))
        out = []
        for k in range(n):
            dx, dy = xs[k + 1] - xs[k], ys[k + 1] - ys[k]
            mx, my = (xs[k] + xs[k + 1]) / 2, (ys[k] + ys[k + 1]) / 2
            out.append(self._box(f'rd_{k:03}', 'road', mx, my, [math.hypot(dx, dy) + .02, r['width_m'], .05],
                                 math.degrees(math.atan2(dy, dx)), base=self.terrain.height(mx, my) - .025,
                                 collision='surface'))
        self._road_x = float(xs.min()) - r['width_m'] / 2
        return out

    def _fence(self, cat):
        fc = self.config['fence']
        x0, y0, x1, y1 = self._extent
        if self.config['features']['roads']:
            x0 = min(x0, self._road_x)
        x0, y0, x1, y1 = x0 - fc['margin_m'], y0 - fc['margin_m'], x1 + fc['margin_m'], y1 + fc['margin_m']
        out, k = [], 0
        for (ax, ay), (bx, by) in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
            length = math.hypot(bx - ax, by - ay)
            n = max(1, int(math.ceil(length / fc['segment_m'])))
            for s in range(n):
                mx, my = ax + (bx - ax) * (s + .5) / n, ay + (by - ay) * (s + .5) / n
                out.append(self._box(f'fn_{k:04}', 'fence', mx, my, [length / n, .05, fc['height_m']],
                                     math.degrees(math.atan2(by - ay, bx - ax))))
                k += 1
        self._fence_box = [x0, y0, x1, y1]
        return out

    def _check_overlap(self, cat):
        cell = 4.0
        grid = {}
        for idx, e in enumerate(cat):
            if e['kind'] == 'road':
                continue  # Road segments abut each other; checked against others below.
            fp = footprint(e)
            r = half_extent(e)
            keys = [(gx, gy) for gx in range(int(math.floor((fp[0] - r) / cell)), int(math.floor((fp[0] + r) / cell)) + 1)
                    for gy in range(int(math.floor((fp[1] - r) / cell)), int(math.floor((fp[1] + r) / cell)) + 1)]
            seen = set()
            for k in keys:
                for jdx in grid.get(k, ()):
                    if jdx in seen:
                        continue
                    seen.add(jdx)
                    o = cat[jdx]
                    if e['kind'] == 'fence' and o['kind'] == 'fence':
                        continue
                    if obb_overlap(fp, footprint(o)):
                        self._reject(e['id'], f"overlaps {o['id']}")
                grid.setdefault(k, []).append(idx)
        # Roads against everything else: candidates from the same grid (every non-road object is registered in
        # each cell its bounding circle touches, so any overlapping object shares a cell with the road's circle),
        # visited in catalogue order so recorded rejections keep their order.
        for rd in (e for e in cat if e['kind'] == 'road'):
            fp = footprint(rd)
            r = half_extent(rd)
            near = set()
            for gx in range(int(math.floor((fp[0] - r) / cell)), int(math.floor((fp[0] + r) / cell)) + 1):
                for gy in range(int(math.floor((fp[1] - r) / cell)), int(math.floor((fp[1] + r) / cell)) + 1):
                    near.update(grid.get((gx, gy), ()))
            for jdx in sorted(near):
                o = cat[jdx]
                if o['kind'] not in ('road', 'fence') and abs(o['center'][0] - fp[0]) < 6 + half_extent(o) \
                        and abs(o['center'][1] - fp[1]) < 6 + half_extent(o) and obb_overlap(fp, footprint(o)):
                    self._reject(rd['id'], f"overlaps {o['id']}")

    def _scatter(self, cat):
        """Optional low vegetation and rocks, drawn per 10 m world cell (spatially keyed streams)."""
        f = self.config['features']
        layers = [('vegetation', f['vegetation_per_100m2']), ('rocks', f['rocks_per_100m2'])]
        if not any(d for _, d in layers):
            return []
        x0, y0, x1, y1 = getattr(self, '_fence_box', self._extent)
        fps = [footprint(e) for e in cat if e['kind'] != 'fence']
        cell = 10.0
        grid = {}
        for k, fp in enumerate(fps):
            r = math.hypot(fp[2], fp[3]) + .5
            for gx in range(int(math.floor((fp[0] - r) / cell)), int(math.floor((fp[0] + r) / cell)) + 1):
                for gy in range(int(math.floor((fp[1] - r) / cell)), int(math.floor((fp[1] + r) / cell)) + 1):
                    grid.setdefault((gx, gy), []).append(k)
        drive = [self._extent]  # rover operating area: blocks plus headlands
        out = []
        for layer, density in layers:
            if not density:
                continue
            for cx in range(int(math.floor(x0 / cell)), int(math.floor(x1 / cell)) + 1):
                for cy in range(int(math.floor(y0 / cell)), int(math.floor(y1 / cell)) + 1):
                    rng = stream(self.seed, layer, cx, cy)
                    n = rng.poisson(density)
                    pts = rng.uniform(0, cell, (n, 2)) + [cx * cell, cy * cell]
                    sizes = rng.uniform(.15, .45, n) if layer == 'rocks' else rng.uniform(.2, .6, n)
                    yaws = rng.uniform(-180, 180, n)
                    for q, ((px, py), s, yaw) in enumerate(zip(pts, sizes, yaws)):
                        self.stats['scatter_candidates'] += 1
                        if not (x0 < px < x1 and y0 < py < y1):
                            continue
                        if layer == 'rocks':
                            if any(a[0] <= px <= a[2] and a[1] <= py <= a[3] for a in drive):
                                self.stats['scatter_rejected'] += 1
                                continue
                            size = [s, s * .8, s * .5]
                        else:
                            size = [s, s, .1 + .3 * s]
                        fp = (px, py, size[0] / 2, size[1] / 2, math.radians(yaw))
                        near = grid.get((int(math.floor(px / cell)), int(math.floor(py / cell))), ())
                        if any(obb_overlap(fp, fps[k]) for k in near):
                            self.stats['scatter_rejected'] += 1
                            continue
                        tag = 'veg' if layer == 'vegetation' else 'rk'
                        out.append(self._box(f'{tag}_{cx}_{cy}_{q:02}', 'vegetation' if layer == 'vegetation' else 'rock',
                                             px, py, size, yaw, collision='none' if layer == 'vegetation' else 'solid'))
        return out
