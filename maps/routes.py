"""Shared multi-corridor ground-truth trajectories for all three SolarLab maps."""
from pathlib import Path
import math, yaml, numpy as np
from scipy import ndimage as nd
from v88.site import Site as Park
from maps.farm import Farm
from v8.poses import basepose

# Default benchmark distances (metres): full serpentine patrols on sand & agri,
# and the 3-corridor loop (with gate return) on the 4.46 km converted Europe farm.
DEFAULT_LENGTH_M = dict(sand=None, agri=None, europe=235.0)


def load_site(key, cfg=None):
    cfg = cfg or yaml.safe_load(open('configs/maps.yaml'))
    if key not in cfg['maps']:
        raise ValueError(f"Unknown map '{key}'. Choose: {', '.join(cfg['maps'])}")
    return Farm(Path(cfg['out']) / key) if key == 'europe' else Park(cfg['maps'][key]['site'])


class Route:
    """Arc-length parameterized, terrain-aligned, smooth multi-corridor route."""

    def __init__(self, key, cfg=None, max_length_m=None, smooth_m=0.6):
        self.key = key
        self.site = load_site(key, cfg)
        raw = np.asarray(self.site.route if key == 'europe' else self.site.layout['route'], float)[:, :2]
        # Resample densely at 0.10 m and apply light Gaussian smoothing at corners for continuous IMU/yaw.
        seg = np.linalg.norm(np.diff(raw, axis=0), axis=1)
        s0 = np.r_[0.0, np.cumsum(seg)]
        keep = np.r_[True, seg > 1e-6]
        raw, s0 = raw[keep], s0[keep]
        total = float(s0[-1])
        limit = DEFAULT_LENGTH_M[key] if max_length_m is None else max_length_m
        if limit is not None and limit < total:
            total = float(limit)
        n = max(20, int(round(total / 0.10)) + 1)
        grid = np.linspace(0.0, total, n)
        xy = np.column_stack([np.interp(grid, s0, raw[:, 0]), np.interp(grid, s0, raw[:, 1])])
        if smooth_m > 0 and key != 'europe':
            sig = smooth_m / 0.10
            sm = np.column_stack([nd.gaussian_filter1d(xy[:, 0], sig, mode='nearest'),
                                  nd.gaussian_filter1d(xy[:, 1], sig, mode='nearest')])
            # Pin endpoints so start/end match the authored route exactly.
            sm[0], sm[-1] = xy[0], xy[-1]
            xy = sm
        step = np.linalg.norm(np.diff(xy, axis=0), axis=1)
        self.s = np.r_[0.0, np.cumsum(step)]
        self.xy = xy
        self.length = float(self.s[-1])
        dxy = np.gradient(xy, axis=0)
        self.yaw = np.unwrap(np.arctan2(dxy[:, 1], dxy[:, 0]))
        self._row_ys = self._corridor_centers()

    def _corridor_centers(self):
        """Mid-y positions of panel corridors for wrong-row place-recognition scoring."""
        if self.key == 'europe':
            # 3 benchmarked corridors in the first 235 m loop (y ≈ 2.3, 9.5, 16.7 m) plus southern gate lane.
            return np.array([-5.8, 2.3, 9.5, 16.7])
        ys = sorted(set(round(float(p['center'][1]), 1) for p in self.site.catalogue if p['kind'] == 'panel'))
        if self.key == 'agri':
            # Two elevated tiers per table; take table row centers then corridor midpoints.
            rows = sorted(set(round(float(np.mean([p['center'][1] for p in self.site.catalogue
                                                   if p['kind'] == 'panel' and p['row'] == r])), 2)
                              for r in set(p['row'] for p in self.site.catalogue if p['kind'] == 'panel')))
            ys = rows
        return np.array([(ys[i] + ys[i + 1]) / 2.0 for i in range(len(ys) - 1)])

    def pose(self, d, offset=0.0):
        d = float(np.clip(d, 0.0, self.length))
        x = float(np.interp(d, self.s, self.xy[:, 0]))
        y = float(np.interp(d, self.s, self.xy[:, 1]))
        a = float(np.interp(d, self.s, self.yaw))
        return basepose(x - offset * math.sin(a), y + offset * math.cos(a), a, self.site)

    def corridor_id(self, xy):
        """Assign nearest corridor index (-1 if on a north-south headland turn)."""
        x, y = float(xy[0]), float(xy[1])
        if self.key == 'europe':
            if x < -4.0:
                return -1
        elif self.key == 'sand':
            if x < -1.0 or x > 14.0:
                return -1
        elif self.key == 'agri':
            if x < -1.0 or x > 18.0:
                return -1
        idx = int(np.argmin(np.abs(self._row_ys - y)))
        return idx if abs(self._row_ys[idx] - y) < 3.8 else -1
