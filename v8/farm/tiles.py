"""Deterministic square-tile residency for a Farm catalogue.

Ownership: every catalogue object belongs to exactly one tile, the one containing
its centre, so an object straddling a tile edge is instantiated once. The required
set is every tile whose square comes within ``radius_m + pad`` of a query point,
where ``pad`` is the largest object footprint half-diagonal, so any object whose
footprint enters the sensor radius is resident even when its owner tile is outside.

update() is a synchronous load barrier: when it returns, every required tile is
resident. There is no background loading, no clock and no time jump. Prefetch
(along velocity plus braking distance) and hysteresis only add residency.
"""
import math
from collections import deque
from .layout import footprint, half_extent


class TileCache:
    def __init__(self, farm, tile_m=8.0, radius_m=10.0, *, hysteresis_m=None, prefetch_s=2.0,
                 brake_mps2=0.5, contact_m=1.0, shadow_offset=(0.0, 0.0), persistent_kinds=(),
                 max_prefetch_tiles=None, strict=True, log_limit=10000):
        if tile_m <= 0 or radius_m < 0:
            raise ValueError('tile_m must be > 0 and radius_m >= 0')
        self.farm = farm
        self.tile_m = float(tile_m)
        self.radius_m = float(radius_m)
        self.hysteresis_m = self.tile_m / 2 if hysteresis_m is None else float(hysteresis_m)
        self.prefetch_s = float(prefetch_s)
        self.brake_mps2 = float(brake_mps2)
        self.contact_m = float(contact_m)
        self.shadow_offset = tuple(map(float, shadow_offset))
        self.persistent_kinds = set(persistent_kinds)
        self.max_prefetch_tiles = max_prefetch_tiles
        self.strict = strict
        self.owner = {}
        self.tiles = {}
        self.persistent = []
        self.pad = 0.0
        for e in farm.catalogue:
            if e['kind'] in self.persistent_kinds:
                self.persistent.append(e['id'])
                continue
            k = self.key(e['center'][0], e['center'][1])
            self.owner[e['id']] = k
            self.tiles.setdefault(k, []).append(e['id'])
            self.pad = max(self.pad, half_extent(e))
        self.resident = set()
        self.objects = {}
        # Per-update records, newest last; bounded to the last ``log_limit`` updates (None = keep all).
        # Whole-run aggregates are kept in ``totals`` regardless of the bound.
        self.log = deque(maxlen=log_limit)
        self.totals = dict(updates=0, peak_objects=0, peak_tiles=0, loaded=0, unloaded=0)
        self.loaded_ids = []
        self.unloaded_ids = []
        self.misses = []
        self.step = 0

    def key(self, x, y):
        return (int(math.floor(x / self.tile_m)), int(math.floor(y / self.tile_m)))

    def _tiles_near(self, x, y, r):
        t = self.tile_m
        out = set()
        for i in range(int(math.floor((x - r) / t)), int(math.floor((x + r) / t)) + 1):
            for j in range(int(math.floor((y - r) / t)), int(math.floor((y + r) / t)) + 1):
                dx = max(i * t - x, 0.0, x - (i + 1) * t)
                dy = max(j * t - y, 0.0, y - (j + 1) * t)
                if dx * dx + dy * dy <= r * r:
                    out.add((i, j))
        return out

    def required(self, x, y):
        """Tiles that must be resident for sensing at (x, y): sensor disc, contact patch, shadow casters."""
        req = self._tiles_near(x, y, self.radius_m + self.pad)
        req |= self._tiles_near(x, y, self.contact_m + self.pad)
        sx, sy = self.shadow_offset
        if sx or sy:
            n = max(1, int(math.ceil(math.hypot(sx, sy) / (self.tile_m / 2))))
            for k in range(1, n + 1):
                req |= self._tiles_near(x + sx * k / n, y + sy * k / n, self.radius_m / 2 + self.pad)
        return req

    def prefetch(self, x, y, vx, vy):
        speed = math.hypot(vx, vy)
        if speed == 0:
            return set()
        reach = speed * self.prefetch_s + speed * speed / (2 * self.brake_mps2)
        ux, uy = vx / speed, vy / speed
        out = set()
        n = max(1, int(math.ceil(reach / (self.tile_m / 2))))
        for k in range(1, n + 1):
            d = reach * k / n
            out |= self._tiles_near(x + ux * d, y + uy * d, self.radius_m + self.pad)
        return out

    def _dist(self, k, x, y):
        t = self.tile_m
        i, j = k
        dx = max(i * t - x, 0.0, x - (i + 1) * t)
        dy = max(j * t - y, 0.0, y - (j + 1) * t)
        return math.hypot(dx, dy)

    def update(self, x, y, vx=0.0, vy=0.0):
        """Advance residency to pose (x, y) with planar velocity (vx, vy) in m/s.

        Returns the catalogue dicts loaded by this call (newly resident objects), in
        deterministic order. ``self.objects`` holds every resident object and
        ``self.unloaded_ids`` the IDs released by this call.
        """
        self.step += 1
        req = self.required(x, y)
        pre = self.prefetch(x, y, vx, vy) - req
        order = lambda k: (self._dist(k, x, y), k)
        pre = sorted(pre, key=order)
        deferred = []
        if self.max_prefetch_tiles is not None:
            new_pre = [k for k in pre if k not in self.resident]
            keep = set(new_pre[:self.max_prefetch_tiles])
            deferred = new_pre[self.max_prefetch_tiles:]
            pre = [k for k in pre if k in self.resident or k in keep]
        want = req | set(pre)
        keep_r = self.radius_m + self.pad + self.hysteresis_m
        drop = sorted(k for k in self.resident if k not in want and self._dist(k, x, y) > keep_r)
        add = sorted((k for k in want if k not in self.resident), key=order)
        loaded, unloaded = [], []
        if self.step == 1:
            for oid in self.persistent:
                self.objects[oid] = self.farm.by_id[oid]
                loaded.append(self.farm.by_id[oid])
        for k in drop:
            for oid in self.tiles.get(k, ()):
                del self.objects[oid]
                unloaded.append(oid)
            self.resident.discard(k)
        for k in add:
            for oid in self.tiles.get(k, ()):
                if oid in self.objects:
                    raise RuntimeError(f'duplicate load of {oid}')
                self.objects[oid] = self.farm.by_id[oid]
                loaded.append(self.farm.by_id[oid])
            self.resident.add(k)
        missing = req - self.resident
        if missing:
            self.misses.append(dict(step=self.step, missing=sorted(missing)))
            if self.strict:
                raise RuntimeError(f'load barrier missed tiles {sorted(missing)}')
        self.loaded_ids = [e['id'] for e in loaded]
        self.unloaded_ids = unloaded
        t = self.totals
        t['updates'] += 1
        t['peak_objects'] = max(t['peak_objects'], len(self.objects))
        t['peak_tiles'] = max(t['peak_tiles'], len(self.resident))
        t['loaded'] += len(loaded)
        t['unloaded'] += len(unloaded)
        self.log.append(dict(step=self.step, x=round(x, 4), y=round(y, 4), vx=round(vx, 4), vy=round(vy, 4),
                             tiles=len(self.resident), objects=len(self.objects), loaded=len(loaded),
                             unloaded=len(unloaded), tiles_loaded=[list(k) for k in add],
                             tiles_unloaded=[list(k) for k in drop], prefetch_deferred=len(deferred)))
        return loaded

    def visible(self, x, y, radius=None):
        """IDs of resident objects whose footprint comes within radius of (x, y)."""
        return sorted(self._within(self.objects.values(), x, y, self.radius_m if radius is None else radius))

    def reference(self, x, y, radius=None):
        """Same query against the full catalogue (fully loaded control)."""
        return sorted(self._within(self.farm.catalogue, x, y, self.radius_m if radius is None else radius))

    @staticmethod
    def _within(entries, x, y, r):
        for e in entries:
            cx, cy, hx, hy, a = footprint(e)
            c, s = math.cos(a), math.sin(a)
            u, v = c * (x - cx) + s * (y - cy), -s * (x - cx) + c * (y - cy)
            du, dv = max(abs(u) - hx, 0.0), max(abs(v) - hy, 0.0)
            if du * du + dv * dv <= r * r:
                yield e['id']

    def check(self):
        """Invariant: resident objects are exactly the union of resident tiles (+ persistent)."""
        expect = {oid for k in self.resident for oid in self.tiles.get(k, ())}
        if self.step:
            expect |= set(self.persistent)
        return expect == set(self.objects)
