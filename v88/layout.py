"""SolarLab v0.8.8 park presets: one deterministic layout.json per (preset, seed, stage). CPU only.

    .cpu/bin/python -m v88.layout --preset dubai|tracker|europe|agrisolar --seed 100 \
        [--stage seedling|mid|mature|harvested] --out OUTDIR      # writes OUTDIR/layout.json

Frames and conventions follow v8/farm/layout.py: ENU metres (X east, Y north, Z up), degrees; a panel is a box of
size [width, length, thickness] rotated by tilt_deg about local +X, then yaw_deg about +Z (face points south at
yaw 0). Catalogue entries carry id, kind, center, size, tilt_deg, yaw_deg; panels also row, column, row_id, string,
supports. Every preset is built in a local frame (u along rows, v across rows), rotated by ``frame_yaw_deg`` into
ENU (0 deg for fixed south-facing rows, 90 deg for the N-S tracker rows).

``farm_config`` in the output is a valid ``v8.farm.Farm(config)``: its terrain height/normal/texture are exactly the
ones used here. For ``dubai`` its panels are identical to the catalogue panels; for the other presets the catalogue
is authoritative for objects and Farm(farm_config) is used only for the terrain surface.
"""
import argparse
import copy
import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np

from v8.farm import Farm, footprint, obb_overlap
from v8.farm.layout import corners
from v8.farm.rng import stream
from v8.farm.terrain import Terrain
from . import power

VERSION = 'v88-layout 1.0.0'
PRESETS = ('dubai', 'tracker', 'europe', 'agrisolar')
STAGES = ('seedling', 'mid', 'mature', 'harvested')
CFG_DIR = Path(__file__).resolve().parent / 'configs'
MODULE = dict(width=1.134, length=2.278, thickness=0.03, gap=0.02)
ROVER = dict(width_m=0.55, length_m=0.70, margin_m=0.2, clear_height_m=1.2, min_straight_m=10.0)
SURFACE = ('road', 'lane')
FLAT = ('irrigation',)
SOLID = power.SOLID
VEHICLE_CLEAR_M = 2.5          # panels lower than this must not overhang roads, lanes or crops
SOLID_CLEARANCE_M = 0.2         # minimum gap between two solid fixtures
SPECIES = dict(lettuce='Lactuca sativa', wheat='Triticum aestivum', vine='Vitis vinifera')
# Per-stage canopy dimensions [along row, across row, height] in metres. Typical agronomic ranges, not calibrated.
CROP_SIZE = dict(
    lettuce=dict(seedling=[.08, .08, .05], mid=[.18, .18, .12], mature=[.28, .28, .20], harvested=[.10, .10, .03]),
    wheat=dict(seedling=[1.9, .05, .10], mid=[1.9, .10, .45], mature=[1.9, .14, .85], harvested=[1.9, .12, .15]),
    vine=dict(seedling=[.30, .20, .90], mid=[.90, .45, 1.60], mature=[1.0, .55, 2.0], harvested=[1.0, .55, 2.0]))
CROP_SPACING = dict(lettuce=dict(row=.45, plant=.30, edge=.20), wheat=dict(row=.20, plant=2.0, edge=.15),
                    vine=dict(row=None, plant=1.20, edge=.60))


class LayoutError(ValueError):
    """Overlap, clearance or route violation."""


def load_config(preset):
    if preset not in PRESETS:
        raise ValueError(f'preset must be one of {PRESETS}')
    return json.loads((CFG_DIR / f'{preset}.json').read_text())


def _r6(v):
    return [round(float(x), 6) for x in v]


def _wrap(a):
    return round((float(a) + 180.) % 360. - 180., 6)


class Builder:
    def __init__(self, cfg, seed, stage):
        if not 100 <= int(seed) <= 109:
            raise ValueError('v0.8.8 layouts use development seeds 100-109 only')
        if stage not in STAGES:
            raise ValueError(f'stage must be one of {STAGES}')
        self.cfg, self.seed, self.stage = cfg, int(seed), stage
        fc = copy.deepcopy(cfg['farm_config'])
        fc['seed'] = self.seed
        self.farm_config = fc
        self.terrain = Terrain(fc['terrain'], seed=self.seed, pitch=fc['pitch'], **fc.get('terrain_params', {}))
        self.rot = float(cfg.get('frame_yaw_deg', 0.))
        self.cat, self.tables, self.corridors, self.crop_rows, self.notes = [], [], [], {}, []
        self.dropped = 0

    # ---- frames
    def w(self, u, v):
        a = math.radians(self.rot)
        return math.cos(a) * u - math.sin(a) * v, math.sin(a) * u + math.cos(a) * v

    def z(self, x, y):
        return float(self.terrain.height(x, y))

    def box(self, oid, kind, u, v, size, yaw=0., base=None, **extra):
        x, y = self.w(u, v)
        z0 = self.z(x, y) if base is None else base
        e = dict(id=oid, kind=kind, center=_r6([x, y, z0 + size[2] / 2]), size=_r6(size),
                 yaw_deg=_wrap(self.rot + yaw), tilt_deg=0.0)
        e.update(extra)
        return e

    # ---- panels
    def dubai(self):
        farm = Farm(self.farm_config)
        self.cat += copy.deepcopy(farm.panels())
        c = farm.config
        half = c['length'] / 2 * math.cos(math.radians(c['tilt_deg']))
        u1 = farm._row_len(farm.blocks[0])
        for i in range(c['rows']):
            self.tables.append(dict(row=i, row_id=f'r{i:03}', v=i * c['pitch'], half=half, u0=0.0, u1=u1, low=c['low_edge']))

    def fixed_tables(self):
        c, M = self.cfg, MODULE
        w, L, th, gap = M['width'], M['length'], M['thickness'], M['gap']
        t = math.radians(c['tilt_deg'])
        tiers, tg = c['tiers'], c['tier_gap_m']
        D = tiers * L + (tiers - 1) * tg
        half = D / 2 * math.cos(t)
        cols = c['columns']
        sec = c['support_section_m']
        post_cols = set(range(0, cols, c['post_every'])) | {cols - 1}
        for i in range(c['rows']):
            vi = i * c['pitch_m']
            for j in range(cols):
                u = (j + .5) * (w + gap) - gap / 2
                fx, fy = self.w(u, vi - half)
                rx, ry = self.w(u, vi + half)
                g_front, g_rear = self.z(fx, fy), self.z(rx, ry)
                top = g_front + c['low_edge_m'] + D * math.sin(t)
                for k in range(tiers):
                    s = -D / 2 + k * (L + tg) + L / 2
                    x, y = self.w(u, vi + s * math.cos(t))
                    zc = g_front + c['low_edge_m'] + (s + D / 2) * math.sin(t)
                    sup = []
                    if j in post_cols and k == 0:
                        sup.append(dict(edge='low', xy=_r6([fx, fy]), ground_z=round(g_front, 6),
                                        top_z=round(g_front + c['low_edge_m'], 6), length=round(c['low_edge_m'], 6),
                                        section_m=sec))
                    if j in post_cols and k == tiers - 1:
                        sup.append(dict(edge='high', xy=_r6([rx, ry]), ground_z=round(g_rear, 6), top_z=round(top, 6),
                                        length=round(top - g_rear, 6), section_m=sec))
                    pid = f'r{i:03}_p{k * cols + j:03}'
                    clear = self._clearance(x, y, zc, t, w, L, th)
                    self.cat.append(dict(id=pid, kind='panel', center=_r6([x, y, zc]), size=_r6([w, L, th]),
                                         yaw_deg=_wrap(self.rot), tilt_deg=round(c['tilt_deg'], 6), row=i,
                                         column=j, tier=k, block=0, row_id=f'r{i:03}', string=f's{i:03}_{k:02}',
                                         supports=sup, min_clearance_m=round(clear, 6)))
            self.tables.append(dict(row=i, row_id=f'r{i:03}', v=vi, half=half, u0=0.0,
                                    u1=cols * (w + gap) - gap, low=c['low_edge_m']))

    def _clearance(self, x, y, zc, t, w, L, th):
        """Minimum underside-to-terrain clearance over a 3x3 grid (v8 buried-table check)."""
        a = math.radians(self.rot)
        ca, sa = math.cos(a), math.sin(a)
        us = np.array([-w / 2, 0, w / 2])[:, None]
        vs = np.array([-L / 2, 0, L / 2])[None, :]
        gx = x + ca * us - sa * vs * math.cos(t)
        gy = y + sa * us + ca * vs * math.cos(t)
        under = zc + vs * math.sin(t) - th / 2 * math.cos(t)
        return float((under - self.terrain.height_array(gx, gy)).min())

    def tracker(self):
        c, M = self.cfg, MODULE
        w, L, th, gap = M['width'], M['length'], M['thickness'], M['gap']
        n = c['modules_per_row']
        sec = c['support_section_m']
        for i in range(c['rows']):
            vi = i * c['pitch_m']
            for j in range(n):
                u = (j + .5) * (w + gap) - gap / 2 + (c['drive_gap_m'] if j >= n // 2 else 0.)
                x, y = self.w(u, vi)
                g = self.z(x, y)
                sup = []
                if j % c['pile_every'] == c['pile_every'] // 2:
                    sup.append(dict(edge='pile', xy=_r6([x, y]), ground_z=round(g, 6),
                                    top_z=round(g + c['hub_height_m'] - .1, 6), length=round(c['hub_height_m'] - .1, 6),
                                    section_m=sec))
                self.cat.append(dict(id=f'r{i:03}_p{j:03}', kind='panel', center=_r6([x, y, g + c['hub_height_m']]),
                                     size=_r6([w, L, th]), yaw_deg=90.0, tilt_deg=0.0, row=i, column=j, block=0,
                                     row_id=f'r{i:03}', string=f's{i:03}_00', supports=sup, tracking=True,
                                     axis='N-S horizontal'))
            ud = n // 2 * (w + gap) - gap + c['drive_gap_m'] / 2
            self.cat.append(self.box(f'drv_r{i:03}', 'tracker_drive', ud, vi, [.3, .3, c['hub_height_m'] + .2],
                                     row_id=f'r{i:03}'))
            self.tables.append(dict(row=i, row_id=f'r{i:03}', v=vi, half=L / 2, u0=0.0,
                                    u1=n * (w + gap) - gap + c['drive_gap_m'], low=c['hub_height_m'] - L / 2 * math.sin(
                                        math.radians(c['max_angle_deg']))))

    # ---- park fixtures shared by every preset
    def fixtures(self):
        c = self.cfg
        h, rw, mg = c['headland_m'], c['road_width_m'], c['fence_margin_m']
        T = self.tables
        uA, uB = min(t['u0'] for t in T), max(t['u1'] for t in T)
        vA, vB = min(t['v'] - t['half'] for t in T), max(t['v'] + t['half'] for t in T)
        rng = stream(self.seed, 'v88-fixtures')
        for t in T:
            strings = sorted({e['string'] for e in self.cat if e['kind'] == 'panel' and e['row'] == t['row']})
            self.cat.append(self.box(f"cb_{t['row_id']}", 'combiner', uB + .6, t['v'], [.6, .3, .8],
                                     row_id=t['row_id'], strings=strings))
        u_tray = uB + h - .5
        v_inv = vB + 1.0 + float(rng.uniform(0, .5))
        self.cat.append(self.box('inv_00', 'inverter', uB + h + 1.4, v_inv, [2.0, 1.2, 2.2], block=0,
                                 cabinet='string/central inverter cabinet'))
        n = max(1, int(math.ceil((v_inv - vA) / 4.0)))
        for k in range(n):
            v0, v1 = vA + (v_inv - vA) * k / n, vA + (v_inv - vA) * (k + 1) / n
            self.cat.append(self.box(f'ct_{k:03}', 'cable_tray', u_tray, (v0 + v1) / 2, [v1 - v0 - .02, .3, .12], yaw=90.,
                                     collision='solid'))
        # corridors (rover / machinery) between consecutive rows
        for a, b in zip(T, T[1:]):
            vc = (a['v'] + b['v']) / 2
            clear = (b['v'] - b['half']) - (a['v'] + a['half'])
            self.corridors.append(dict(id=f"c{a['row']:03}", rows=[a['row'], b['row']], v=vc, clear_width_m=round(clear, 6),
                                       start=_r6(self.w(uA - h / 2, vc)), end=_r6(self.w(uB + h / 2, vc))))
        # outer envelope, road (west in the local frame), fence with a gate on the south edge
        u_r = uA - h - .5 - rw / 2
        pe = self._local_bbox([e for e in self.cat if e['kind'] == 'panel'])
        fe = self._local_bbox([e for e in self.cat if e['kind'] != 'panel'], pad=.5)
        ext = [min(pe[0] - h, fe[0]), min(pe[1] - 1.5, fe[1]), max(pe[2] + h, fe[2]), max(pe[3] + 1.5, fe[3])]
        v_lo = min(ext[1] - mg, self.corridors[0]['v'] - (ROVER['min_straight_m'] + 1.5))
        v_hi = ext[3] + mg
        u_lo, u_hi = min(ext[0], u_r - rw / 2) - mg, ext[2] + mg
        self.road_u, self.fence = u_r, (u_lo, v_lo, u_hi, v_hi)
        n = max(1, int(math.ceil((ext[3] - v_lo) / 4.0)))
        for k in range(n):
            v0, v1 = v_lo + (ext[3] - v_lo) * k / n, v_lo + (ext[3] - v_lo) * (k + 1) / n
            x, y = self.w(u_r, (v0 + v1) / 2)
            self.cat.append(self.box(f'rd_{k:03}', 'road', u_r, (v0 + v1) / 2, [v1 - v0 + .02, rw, .05], yaw=90.,
                                     base=self.z(x, y) - .025, collision='surface', surface='dirt track'))
        gate_half = rw / 2 + .1
        self.cat.append(self.box('gate_00', 'gate', u_r, v_lo, [2 * gate_half, .06, 1.8], state='open',
                                 collision='none', note='open double gate; the access road ends at the fence line'))
        edges = [((u_lo, v_lo), (u_r - gate_half, v_lo)), ((u_r + gate_half, v_lo), (u_hi, v_lo)),
                 ((u_hi, v_lo), (u_hi, v_hi)), ((u_hi, v_hi), (u_lo, v_hi)), ((u_lo, v_hi), (u_lo, v_lo))]
        k = 0
        for (au, av), (bu, bv) in edges:
            length = math.hypot(bu - au, bv - av)
            m = max(1, int(math.ceil(length / 3.0)))
            yaw = math.degrees(math.atan2(bv - av, bu - au))
            for s in range(m):
                mu, mv = au + (bu - au) * (s + .5) / m, av + (bv - av) * (s + .5) / m
                self.cat.append(self.box(f'fn_{k:04}', 'fence', mu, mv, [length / m - .01, .05, 1.8], yaw=yaw))
                k += 1

    def _local_bbox(self, cat, pad=0.):
        a = math.radians(-self.rot)
        pts = []
        for e in cat:
            for x, y in corners(self._fp(e)):
                pts.append((math.cos(a) * x - math.sin(a) * y, math.sin(a) * x + math.cos(a) * y))
        us, vs = [p[0] for p in pts], [p[1] for p in pts]
        return [min(us) - pad, min(vs) - pad, max(us) + pad, max(vs) + pad]

    @staticmethod
    def _fp(e):
        if e.get('tracking'):
            e = dict(e, tilt_deg=0.0)  # stow (flat) is the largest footprint of any tracking pose
        return footprint(e)

    # ---- route
    def route(self):
        h = self.cfg['headland_m']
        T = self.tables
        uA, uB = min(t['u0'] for t in T), max(t['u1'] for t in T)
        u_lo, v_lo, _, _ = self.fence
        pts = [(self.road_u, v_lo + 1.0), (self.road_u, self.corridors[0]['v'])]
        ends = (uB + h / 2, uA - h / 2)
        for k, c in enumerate(self.corridors):
            if k:
                pts.append((ends[(k + 1) % 2], c['v']))
            pts.append((ends[k % 2], c['v']))
        out = []
        for (a, b), (cc, d) in zip(pts, pts[1:]):
            n = max(1, int(math.ceil(math.hypot(cc - a, d - b) / 1.0)))
            for s in range(n):
                out.append((a + (cc - a) * s / n, b + (d - b) * s / n))
        out.append(pts[-1])
        self.route_local = pts
        world = []
        for u, v in out:
            x, y = self.w(u, v)
            world.append(_r6([x, y, self.z(x, y)]))
        return world

    # ---- agrisolar: lanes, beds, crops, irrigation
    def agri(self):
        c = self.cfg
        T = self.tables
        h, lw = c['headland_m'], c['lane_width_m']
        uA, uB = min(t['u0'] for t in T), max(t['u1'] for t in T)
        rw = c['road_width_m']
        for k, cor in enumerate(self.corridors):
            u0, u1 = self.road_u + rw / 2, uB + h / 2 + 1.5
            n = max(1, int(math.ceil((u1 - u0) / 4.0)))
            for s in range(n):
                a, b = u0 + (u1 - u0) * s / n, u0 + (u1 - u0) * (s + 1) / n
                x, y = self.w((a + b) / 2, cor['v'])
                self.cat.append(self.box(f'ln_{k:02}_{s:02}', 'lane', (a + b) / 2, cor['v'], [b - a + .02, lw, .04],
                                         base=self.z(x, y) - .02, collision='surface', surface='machinery lane'))
        v0, v1 = self.corridors[0]['v'] - lw / 2, self.corridors[-1]['v'] + lw / 2
        x, y = self.w(uB + h / 2, (v0 + v1) / 2)
        self.cat.append(self.box('ln_east', 'lane', uB + h / 2, (v0 + v1) / 2, [v1 - v0, 3.0, .04], yaw=90.,
                                 base=self.z(x, y) - .02, collision='surface', surface='machinery headland lane'))
        buf = c['post_buffer_m'] + c['support_section_m'] / 2
        beds = []
        for t in T:
            beds.append((t['v'] - t['half'] + buf, t['v'] + t['half'] - buf, t['row_id'], 'under'))
        for t, cor in zip(T, self.corridors):
            nxt = T[t['row'] + 1]
            beds.append((t['v'] + t['half'] + buf, cor['v'] - lw / 2 - .3, t['row_id'], 'gap_south'))
            beds.append((cor['v'] + lw / 2 + .3, nxt['v'] - nxt['half'] - buf, nxt['row_id'], 'gap_north'))
        beds.sort()
        order = stream(self.seed, 'v88-crops', 'species').permutation(len(c['crops']))
        bu0, bu1 = uA + .6, uB - .6
        for b, (lo, hi, near, where) in enumerate(beds):
            crop = c['crops'][order[b % len(order)]]
            self._bed(b, crop, lo, hi, bu0, bu1, near, where)
            hx, hy = self.w(uA + .3, (lo + hi) / 2)
            self.cat.append(self.box(f'ir_hd_{b:02}', 'irrigation', uA + .3, (lo + hi) / 2, [.05, hi - lo, .05], yaw=0.,
                                     subtype='header pipe', collision='none', bed=b))
        for t in T:
            self.cat.append(self.box(f"vb_{t['row_id']}", 'valve_box', uA - 1.5, t['v'], [.6, .4, .5],
                                     subtype='irrigation valve box'))
        self.beds = beds

    def _bed(self, b, crop, lo, hi, u0, u1, near, where):
        sp = CROP_SPACING[crop]
        width = hi - lo
        if crop == 'vine':
            vs = [(lo + hi) / 2] if width >= 1.0 else []
        else:
            n = int(math.floor((width - 2 * sp['edge']) / sp['row'] + 1e-9)) + 1
            span = (n - 1) * sp['row']
            vs = [(lo + hi) / 2 - span / 2 + r * sp['row'] for r in range(n)]
        size0 = CROP_SIZE[crop][self.stage]
        for r, v in enumerate(vs):
            rid = f'cr{b:02}_{r:02}'
            rng = stream(self.seed, 'v88-crops', b, r)
            n = int(math.floor((u1 - u0 - 2 * sp['edge']) / sp['plant'] + 1e-9)) + 1
            phase = float(rng.uniform(0, .5 * sp['plant'])) if crop != 'wheat' else 0.
            jit = rng.uniform(-1, 1, (n, 2)) * (.03 if crop == 'lettuce' else .01)
            scale = rng.uniform(.9, 1.1, n)
            miss = rng.uniform(0, 1, n) < (.04 if crop == 'lettuce' else .0)
            pts = []
            us = [u0 + sp['edge'] + k * sp['plant'] + phase for k in range(n)]
            us = [u for u in us if u <= u1 - sp['edge'] + 1e-9]
            for k, u in enumerate(us):
                if miss[k]:
                    continue
                sz = [size0[0] * (scale[k] if crop == 'lettuce' else 1.), size0[1] * scale[k], size0[2] * scale[k]]
                yaw = 0. if crop != 'lettuce' else float(stream(self.seed, 'v88-crop-yaw', b, r, k).uniform(-90, 90))
                e = self.box(f'{rid}_{k:03}', 'crop', u + jit[k, 0], v + jit[k, 1], sz, yaw=yaw, crop=crop,
                             species=SPECIES[crop], stage=self.stage, row_id=rid, bed=b, bed_position=where,
                             collision='soft', residue=(self.stage == 'harvested' and crop != 'vine'),
                             fruit=(crop == 'vine' and self.stage == 'mature'))
                pts.append(e)
            self.cat += pts
            if crop == 'vine':
                for k in range(2, len(us) - 1, 5):
                    um = (us[k] + us[k + 1]) / 2
                    self.cat.append(self.box(f'tr_{rid}_{k:03}', 'trellis', um, v, [.08, .08, 2.1], row_id=rid,
                                             subtype='VSP trellis post'))
            x0, y0 = self.w(u0 + .2, v)
            self.cat.append(self.box(f'ir_{rid}', 'irrigation', (u0 + .2 + u1) / 2, v, [u1 - u0 - .2, .016, .016],
                                     subtype='drip line', collision='none', row_id=rid, bed=b))
            # crop light sample points every 1 m along the row at canopy-top height of this stage
            su = np.arange(u0 + .5, u1, 1.0)
            P = []
            for u in su:
                x, y = self.w(u, v)
                P.append([x, y, self.z(x, y) + size0[2]])
            self.crop_rows[rid] = np.array(P)

    def drop_conflicting_crops(self):
        crops = [e for e in self.cat if e['kind'] == 'crop']
        if not crops:
            return
        obst = [self._fp(e) for e in self.cat if e['kind'] in SOLID + SURFACE and e['kind'] != 'trellis']
        obst += support_fps(self.cat)
        bad = set(i for i, _ in pairs([self._fp(e) for e in crops], obst, inflate=.05))
        if bad:
            ids = {crops[i]['id'] for i in bad}
            self.cat = [e for e in self.cat if e['id'] not in ids]
            self.dropped = len(ids)


# ----------------------------------------------------------------- overlap engine
def support_fps(cat):
    out = []
    for e in cat:
        if e['kind'] != 'panel':
            continue
        for s in e.get('supports', ()):
            sec = s.get('section_m', .1)
            out.append((s['xy'][0], s['xy'][1], sec / 2, sec / 2, math.radians(e['yaw_deg'])))
    return out


def _aabb(F):
    F = np.asarray(F, float).reshape(-1, 5)
    c, s = np.abs(np.cos(F[:, 4])), np.abs(np.sin(F[:, 4]))
    ex, ey = c * F[:, 2] + s * F[:, 3], s * F[:, 2] + c * F[:, 3]
    return F[:, 0] - ex, F[:, 1] - ey, F[:, 0] + ex, F[:, 1] + ey


def pairs(A, B, inflate=0., same=False):
    """Index pairs (i, j) whose oriented footprints overlap after growing each half-size by ``inflate``."""
    if not len(A) or not len(B):
        return []
    A = [(f[0], f[1], f[2] + inflate, f[3] + inflate, f[4]) for f in A]
    B = [(f[0], f[1], f[2] + inflate, f[3] + inflate, f[4]) for f in B]
    a0, a1, a2, a3 = _aabb(A)
    b0, b1, b2, b3 = _aabb(B)
    out = []
    for i0 in range(0, len(A), 512):
        sl = slice(i0, i0 + 512)
        m = (a0[sl, None] < b2[None]) & (b0[None] < a2[sl, None]) & (a1[sl, None] < b3[None]) & (b1[None] < a3[sl, None])
        for i, j in zip(*np.nonzero(m)):
            i = int(i) + i0
            j = int(j)
            if same and j <= i:
                continue
            if obb_overlap(A[i], B[j]):
                out.append((i, j))
    return out


def seg_fp(a, b, width):
    (x0, y0), (x1, y1) = a[:2], b[:2]
    L = math.hypot(x1 - x0, y1 - y0)
    return ((x0 + x1) / 2, (y0 + y1) / 2, L / 2 + width / 2, width / 2, math.atan2(y1 - y0, x1 - x0))


def panel_low_z(e, max_angle=None):
    t = math.radians(max_angle if (e.get('tracking') and max_angle is not None) else e['tilt_deg'])
    return e['center'][2] - e['size'][1] / 2 * math.sin(t) - e['size'][2] / 2 * math.cos(t)


def validate(doc, cfg):
    """All overlap / clearance / route rules. Returns a list of violation strings (empty = pass)."""
    cat = doc['catalogue']
    v = []
    ids = [e['id'] for e in cat]
    if len(set(ids)) != len(ids):
        v.append('duplicate ids')
    fp = Builder._fp
    maxang = cfg.get('max_angle_deg')
    panels = [e for e in cat if e['kind'] == 'panel']
    solids = [e for e in cat if e['kind'] in SOLID]
    surfaces = [e for e in cat if e['kind'] in SURFACE]
    crops = [e for e in cat if e['kind'] == 'crop']
    sup = support_fps(cat)
    P = [fp(e) for e in panels]
    S = [fp(e) for e in solids]
    for i, j in pairs(P, P, same=True):
        v.append(f'panel overlap {panels[i]["id"]} {panels[j]["id"]}')
    fence = ('fence', 'gate')
    for i, j in pairs(S, S, inflate=SOLID_CLEARANCE_M / 2, same=True):
        a, b = solids[i], solids[j]
        if (a['kind'] in fence and b['kind'] in fence) or a['kind'] == b['kind'] == 'cable_tray':
            continue  # continuous runs: abutting fence panels / gate, abutting tray sections
        v.append(f'solid clearance {a["id"]} {b["id"]}')
    for i, j in pairs(P, S):
        p, s = panels[i], solids[j]
        if s['center'][2] + s['size'][2] / 2 < panel_low_z(p, maxang) - .3:
            continue
        if s['kind'] == 'tracker_drive' and s.get('row_id') == p['row_id']:
            continue
        v.append(f'panel/solid overlap {p["id"]} {s["id"]}')
    R = [fp(e) for e in surfaces]
    for i, j in pairs(R, S):
        if solids[j]['kind'] in fence:
            continue
        v.append(f'road/lane blocked {surfaces[i]["id"]} {solids[j]["id"]}')
    for i, j in pairs(R, sup):
        v.append(f'road/lane blocked by support {surfaces[i]["id"]}')
    for i, j in pairs(R, P):
        if panel_low_z(panels[j], maxang) < VEHICLE_CLEAR_M:
            v.append(f'road/lane under low panel {surfaces[i]["id"]} {panels[j]["id"]}')
    if crops:
        C = [fp(e) for e in crops]
        for i, j in pairs(C, S + R + sup, inflate=.02):
            v.append(f'crop on fixture/road {crops[i]["id"]}')
        for i, j in pairs(C, P):
            if panel_low_z(panels[j], maxang) < VEHICLE_CLEAR_M:
                v.append(f'crop under low panel {crops[i]["id"]}')
    # route protection: swept rover corridor vs solids, supports, crops and low panels
    need = ROVER['width_m'] + 2 * ROVER['margin_m']
    route = doc['route']
    segs = [seg_fp(a, b, need) for a, b in zip(route, route[1:]) if math.hypot(b[0] - a[0], b[1] - a[1]) > 1e-9]
    low = [fp(e) for e in panels if panel_low_z(e, maxang) < ROVER['clear_height_m']]
    obst = S + sup + low + ([fp(e) for e in crops] if crops else [])
    names = solids + ['support'] * len(sup) + ['panel'] * len(low) + ['crop'] * (len(obst) - len(S) - len(sup) - len(low))
    for i, j in pairs(segs, obst):
        o = names[j]
        if isinstance(o, dict) and o['kind'] == 'gate':
            continue
        v.append(f'route segment {i} blocked by {o["id"] if isinstance(o, dict) else o}')
    # first straight drive
    d0 = np.array(route[0][:2])
    hd = None
    straight = 0.
    for a, b in zip(route, route[1:]):
        d = np.array(b[:2]) - np.array(a[:2])
        L = float(np.hypot(*d))
        if L < 1e-9:
            continue
        hd = d / L if hd is None else hd
        u = d / L
        if abs(float(hd[0] * u[1] - hd[1] * u[0])) > 1e-6 or float(hd @ u) < 0:
            break
        straight += L
    if straight < ROVER['min_straight_m'] - 1e-6:
        v.append(f'first straight drive {straight:.2f} m < {ROVER["min_straight_m"]}')
    # supports and terrain clearance
    lim = cfg.get('max_support_m', 3.0)
    for e in panels:
        if e.get('min_clearance_m', 1.0) < .3:
            v.append(f'underside clearance {e["id"]} {e["min_clearance_m"]}')
        for s in e.get('supports', ()):
            if not .3 <= s['length'] <= lim + 1e-9:
                v.append(f'support length {e["id"]} {s["length"]}')
    return v, dict(first_straight_m=round(straight, 3))


# ----------------------------------------------------------------- top level
def build(preset, seed, stage='mature', cfg=None):
    cfg = cfg or load_config(preset)
    B = Builder(cfg, seed, stage)
    getattr(B, {'farm': 'dubai', 'tables': 'fixed_tables', 'tracker': 'tracker'}[cfg['kind']])()
    B.fixtures()
    if preset == 'agrisolar':
        B.agri()
        B.drop_conflicting_crops()
    route = B.route()
    # power: noon catalogue, hourly tracking poses
    poses = None
    if cfg['kind'] == 'tracker':
        sk = power.sky(cfg, power.times(cfg))
        gcr = MODULE['length'] / cfg['pitch_m']
        ang = power.tracker_angles(sk, gcr, cfg['max_angle_deg'], cfg['backtrack'])
        ids = [e['id'] for e in B.cat if e['kind'] == 'panel']
        poses = [{i: a for i in ids} for a in ang]
        for e in B.cat:
            if e['kind'] == 'panel':
                e['yaw_deg'], e['tilt_deg'] = ang[12]
    records, rating = power.hourly(B.cat, cfg, poses=poses, crop_rows=B.crop_rows or None,
                                   section=cfg['support_section_m'])
    cat = sorted(B.cat, key=lambda e: e['id'])
    pts = [p for e in cat for p in corners(Builder._fp(e))]
    bounds = _r6([min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts)])
    panels = [e for e in cat if e['kind'] == 'panel']
    counts = {}
    for e in cat:
        counts[e['kind']] = counts.get(e['kind'], 0) + 1
    pitch = cfg.get('pitch_m', cfg['farm_config']['pitch'])
    depth = (MODULE['length'] * cfg.get('tiers', 1) + MODULE['gap'] * (cfg.get('tiers', 1) - 1))
    doc = dict(preset=preset, seed=B.seed, stage=stage, terrain=B.farm_config['terrain'], catalogue=cat, route=route,
               power=records, bounds=bounds, farm_config=B.farm_config)
    meta = dict(generator=VERSION, description=cfg['description'], site=cfg['site'], date=cfg['date'],
                time_convention='local standard time, instantaneous values at HH:00; noon layout = hour 12',
                units='m, deg, W, W/m2', frame='ENU, X east, Y north, Z up',
                panel_convention='size [width,length,thickness]; tilt about local +X then yaw about +Z; '
                                 'panel_poses [x,y,z,yaw_deg,tilt_deg]',
                frame_yaw_deg=B.rot, counts=counts, modules=len(panels), dc_kwp=round(rating['pdc0_w'] / 1000, 3),
                ac_kw=round(rating['pac0_w'] / 1000, 3), module=dict(MODULE, **cfg['module']),
                gcr=round(depth / pitch, 4), pitch_m=pitch,
                corridors=B.corridors, route_local_waypoints=[_r6(p) for p in B.route_local],
                rover=ROVER, dropped_crops=B.dropped,
                daily_dc_kwh=round(sum(r['dc_w'] for r in records) / 1000, 3),
                daily_ac_kwh=round(sum(r['ac_w'] for r in records) / 1000, 3),
                farm_config_note=('Farm(farm_config).panels() equals the catalogue panels' if cfg['kind'] == 'farm' else
                                  'use Farm(farm_config) only for terrain height/normal/texture; catalogue is authoritative'),
                limitations=LIMITATIONS)
    if B.crop_rows:
        daily = {}
        for r in sorted(B.crop_rows):
            g = sum(rec['crop_light'].get(r, {}).get('ground_w_m2', 0.) for rec in records)
            o = sum(rec['ghi_w_m2'] for rec in records)
            daily[r] = dict(ground_wh_m2=round(g, 2), open_wh_m2=round(o, 2), fraction=round(g / o, 5))
        meta['crop_light_daily'] = daily
        meta['beds'] = [dict(bed=b, v_local=[round(lo, 4), round(hi, 4)], near_row=n, position=w,
                             crop=next((e['crop'] for e in cat if e['kind'] == 'crop' and e['bed'] == b), None))
                        for b, (lo, hi, n, w) in enumerate(B.beds)]
    if cfg.get('annual_sanity'):
        tc = load_config('tracker')
        meta['annual_sanity'] = power.annual_sanity(cfg['site'], gcr=MODULE['length'] / tc['pitch_m'],
                                                    max_angle=tc['max_angle_deg'])
    viol, info = validate(doc, cfg)
    meta.update(info)
    w, h = bounds[2] - bounds[0], bounds[3] - bounds[1]
    meta['extent_m'] = [round(w, 3), round(h, 3)]
    meta['compact_40m'] = bool(w <= 40 + 1e-9 and h <= 40 + 1e-9)
    meta['violations'] = viol
    doc['meta'] = meta
    if viol:
        raise LayoutError(f'{preset}/{seed}/{stage}: {len(viol)} violations: {viol[:20]}')
    return doc


LIMITATIONS = [
    'Clear-sky (Ineichen, Linke turbidity climatology) single day; no clouds, soiling, availability or DC wiring loss.',
    'Beam shading is geometric per cell (12x6) against panels and solid fixtures; diffuse is not masked by '
    'neighbouring rows for the modules (crop light uses a geometric sky-view factor).',
    'String model is the v8/pv.py piecewise I-V with bypass diodes; module rating 550 W, gamma -0.35 %/K are generic.',
    'One central PVWatts inverter per park; AC is the sum, no per-row inverter.',
    'Crop light is horizontal irradiance at canopy top; crops do not shade each other; no yield model.',
    'Crop sizes and spacings are typical agronomic values, not calibrated to a site.',
]


def dumps(doc):
    return json.dumps(doc, sort_keys=True, separators=(',', ':'))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--preset', required=True, choices=PRESETS)
    ap.add_argument('--seed', type=int, default=100)
    ap.add_argument('--stage', default='mature', choices=STAGES)
    ap.add_argument('--out', required=True)
    a = ap.parse_args(argv)
    doc = build(a.preset, a.seed, a.stage)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    text = dumps(doc)
    tmp = out / 'layout.json.tmp'
    tmp.write_text(text)
    tmp.replace(out / 'layout.json')
    m = doc['meta']
    print(json.dumps(dict(path=str(out / 'layout.json'), sha256=hashlib.sha256(text.encode()).hexdigest(),
                          counts=m['counts'], bounds=doc['bounds'], extent_m=m['extent_m'], dc_kwp=m['dc_kwp'],
                          daily_ac_kwh=m['daily_ac_kwh'], first_straight_m=m['first_straight_m'],
                          violations=len(m['violations']))))
    return 0


if __name__ == '__main__':
    sys.exit(main())
