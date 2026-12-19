"""SolarLab multi-modal solar-park localizer: LiDAR + odometry + prior map, with optional guarded VPR.

Pure NumPy/SciPy, no Isaac/ROS at import time. World frame is the site ENU frame (metres) used by
maps/routes.py; panel rows run along +x and corridors are indexed by y, exactly like Route.corridor_id.

Two layers:
  ParkStructureMap   2D structure occupancy -> distance field (point-to-grid Gauss-Newton) and a Gaussian
                     likelihood field (correlative search), plus corridor geometry and landmarks.
  SolarParkLocalizer odometry-increment prediction (ds, dyaw: speed/dt invariant, reverse-safe),
                     iterated-EKF scan-to-map refinement with Huber loss and covariance gating,
                     a discrete row-shift belief that catches corridor aliasing, a particle global search
                     for cold start / kidnapping, and RowGuardV2 VPR fusion when daytime RGB is usable.

The localizer never receives ground truth: only odometry, gyro, LiDAR points, an optional VPR descriptor
and the known dock / start pose.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field

import numpy as np
from scipy import ndimage as nd

LIDAR_Z = 0.85  # T_BASE_LIDAR z in maps/live_slam.py (sensor axes aligned with base)
VELO_DTYPE = np.dtype([('x', '<f4'), ('y', '<f4'), ('z', '<f4'),
                       ('intensity', '<f4'), ('time', '<f4'), ('ring', '<u2'), ('pad', '<u2')])
STATIC_SKIP = {'road', 'crop', 'ground', 'marker', 'route'}  # not hit by LiDAR or not static
CHI2_2D_3SIG = 11.83
CHI2_3D_GATE = 16.27


def wrap(a):
    return (np.asarray(a) + np.pi) % (2.0 * np.pi) - np.pi


def _yaw_of(item):
    if 'yaw_deg' in item:
        return math.radians(float(item['yaw_deg']))
    return float(item.get('yaw', 0.0))


# --------------------------------------------------------------------------------------------- map
class ParkStructureMap:
    """2D/2.5D structure map of a park: occupancy, distance field, likelihood field, corridors."""

    def __init__(self, occ, x0, y0, res, rows=None, landmarks=(), like_sigma=0.25):
        self.occ = np.asarray(occ, bool)
        self.x0, self.y0, self.res = float(x0), float(y0), float(res)
        self.h, self.w = self.occ.shape
        self.dist = nd.distance_transform_edt(~self.occ) * self.res
        self.dist[[0, -1], :] = self.dist[:, [0, -1]].max() if self.dist.size else 0.0
        self.dist[:, [0, -1]] = self.dist.max()
        self.like = np.exp(-0.5 * (self.dist / like_sigma) ** 2)
        # blurred field for global search: far points are not punished for small yaw errors
        self.like_coarse = np.exp(-0.5 * (self.dist / (2.5 * like_sigma)) ** 2)
        for g in (self.like, self.like_coarse):
            g[[0, -1], :] = 0.0
            g[:, [0, -1]] = 0.0
        self.landmarks = list(landmarks)
        self._set_rows(rows or [])

    # ---- construction
    @classmethod
    def from_boxes(cls, boxes, rows=None, res=0.1, margin=10.0, landmarks=None):
        """boxes: dicts with kind, center (x, y[, z]), size (sx, sy[, sz]) and yaw (rad) or yaw_deg."""
        boxes = [b for b in boxes if b.get('kind') not in STATIC_SKIP]
        if not boxes:
            raise ValueError('no static structure to build a map from')
        corners = np.concatenate([_box_corners(b) for b in boxes])
        lo = corners.min(0) - margin
        hi = corners.max(0) + margin
        w, h = int(math.ceil((hi[0] - lo[0]) / res)), int(math.ceil((hi[1] - lo[1]) / res))
        occ = np.zeros((h, w), bool)
        for b in boxes:
            _raster_box(occ, lo[0], lo[1], res, b)
        lm = landmarks if landmarks is not None else [
            dict(kind=b['kind'], center=list(map(float, b['center'][:2])), size=list(map(float, b['size'][:2])),
                 id=b.get('id', '')) for b in boxes if b['kind'] not in ('panel', 'post', 'support')]
        return cls(occ, lo[0], lo[1], res, rows=rows, landmarks=lm)

    @classmethod
    def from_catalogue(cls, catalogue, res=0.1, margin=10.0):
        """SolarLab layout.json catalogue (panels with tilt/supports, inverters, buildings, fences...)."""
        boxes, panels = [], []
        for it in catalogue:
            kind = it.get('kind')
            if kind in STATIC_SKIP:
                continue
            c, s = list(map(float, it['center'])), list(map(float, it['size']))
            yaw = _yaw_of(it)
            if kind == 'panel':
                tilt = math.radians(float(it.get('tilt_deg', 0.0)))
                b = dict(kind='panel', center=c, size=[s[0], s[1] * math.cos(tilt), s[2]], yaw=yaw)
                boxes.append(b)
                panels.append((it.get('row'), b))
                for sp in it.get('supports', ()):
                    sec = float(sp.get('section_m', 0.1))
                    boxes.append(dict(kind='post', center=list(map(float, sp['xy'])), size=[sec, sec], yaw=0.0))
            else:
                boxes.append(dict(kind=kind, center=c, size=s, yaw=yaw, id=it.get('id', '')))
        return cls.from_boxes(boxes, rows=_rows_from_panels(panels), res=res, margin=margin)

    @classmethod
    def from_points(cls, xyz, res=0.1, z_band=(0.25, 6.0), min_hits=2, rows=None, margin=5.0):
        """Occupancy from a reference cloud (e.g. fastlio_map.pcd moved into the site frame), z above ground."""
        p = np.asarray(xyz, float)
        p = p[(p[:, 2] >= z_band[0]) & (p[:, 2] <= z_band[1])]
        if len(p) < 10:
            raise ValueError('reference cloud has too few structure points')
        lo = p[:, :2].min(0) - margin
        hi = p[:, :2].max(0) + margin
        w, h = int(math.ceil((hi[0] - lo[0]) / res)), int(math.ceil((hi[1] - lo[1]) / res))
        ix = ((p[:, 0] - lo[0]) / res).astype(int)
        iy = ((p[:, 1] - lo[1]) / res).astype(int)
        cnt = np.zeros((h, w), np.int32)
        np.add.at(cnt, (iy, ix), 1)
        return cls(cnt >= min_hits, lo[0], lo[1], res, rows=rows)

    @classmethod
    def from_site(cls, site, map_key=None, pcd_path=None, pcd_origin=(0.0, 0.0, 0.0), res=0.1):
        """Build from a v88 Site (layout catalogue) or maps.farm.Farm (farm.json tables/fixtures), or a PCD."""
        cat = getattr(site, 'catalogue', None)
        layout = getattr(site, 'layout', {}) or {}
        if cat is None:
            cat = layout.get('catalogue')
        if cat is None and 'tables' in layout:  # converted Europe farm
            cat = [dict(kind='panel', row=t.get('row'), center=t['center'], size=[t['size'][0], t['size'][1], 0.05],
                        yaw_deg=t.get('yaw_deg', 0.0)) for t in layout['tables']]
            cat += [dict(f, yaw=f.get('yaw', 0.0)) for f in layout.get('fixtures', [])]
        if pcd_path is not None:
            xyz = read_pcd(pcd_path)
            ox, oy, oyaw = pcd_origin
            c, s = math.cos(oyaw), math.sin(oyaw)
            # camera_init origin is the IMU (0.40 m above base) -> heights above ground.
            xyz = np.column_stack([ox + c * xyz[:, 0] - s * xyz[:, 1], oy + s * xyz[:, 0] + c * xyz[:, 1],
                                   xyz[:, 2] + 0.40])
            rows = _rows_from_panels([(it.get('row'), dict(center=it['center'], size=it['size'], yaw=_yaw_of(it)))
                                      for it in (cat or []) if it.get('kind') == 'panel'])
            return cls.from_points(xyz, res=res, rows=rows)
        if not cat:
            raise ValueError(f'site {map_key!r} has no catalogue; pass pcd_path')
        return cls.from_catalogue(cat, res=res)

    # ---- corridors
    def _set_rows(self, rows):
        rows = sorted(rows, key=lambda r: r['y'])
        self.rows = rows
        ys = np.array([r['y'] for r in rows], float)
        self.row_pitch = float(np.median(np.diff(ys))) if len(ys) > 1 else 6.0
        cy, xb = [], []
        for a, b in zip(rows[:-1], rows[1:]):
            gap = (b['y'] - b['depth'] / 2) - (a['y'] + a['depth'] / 2)
            if gap < 1.0:  # tiers of one table, not a drivable corridor
                continue
            cy.append((a['y'] + b['y']) / 2.0)
            xb.append((min(a['x0'], b['x0']), max(a['x1'], b['x1'])))
        self.corridor_ys = np.array(cy, float)
        self.corridor_x_bounds = np.array(xb, float).reshape(-1, 2)

    def corridor_id(self, xy, x_margin=0.5):
        """Nearest corridor index for (2,) or (N,2) positions; -1 on headlands / outside the rows."""
        p = np.atleast_2d(np.asarray(xy, float))
        if len(self.corridor_ys) == 0:
            out = -np.ones(len(p), int)
        else:
            idx = np.argmin(np.abs(p[:, 1:2] - self.corridor_ys[None]), axis=1)
            half = 0.5 * self.row_pitch
            ok = (np.abs(p[:, 1] - self.corridor_ys[idx]) < half) \
                & (p[:, 0] >= self.corridor_x_bounds[idx, 0] - x_margin) \
                & (p[:, 0] <= self.corridor_x_bounds[idx, 1] + x_margin)
            out = np.where(ok, idx, -1)
        return int(out[0]) if np.ndim(xy) == 1 else out

    # ---- lookups
    def lookup(self, grid, x, y):
        ix = np.clip(np.floor((x - self.x0) / self.res).astype(np.int64), 0, self.w - 1)
        iy = np.clip(np.floor((y - self.y0) / self.res).astype(np.int64), 0, self.h - 1)
        return grid[iy, ix]

    def bilinear_dist(self, x, y):
        """Distance field and its gradient (bilinear on cell centres). valid=False outside the map."""
        fx = (x - self.x0) / self.res - 0.5
        fy = (y - self.y0) / self.res - 0.5
        valid = (fx >= 0) & (fy >= 0) & (fx < self.w - 2) & (fy < self.h - 2)
        i0 = np.clip(np.floor(fx).astype(np.int64), 0, self.w - 2)
        j0 = np.clip(np.floor(fy).astype(np.int64), 0, self.h - 2)
        tx, ty = np.clip(fx - i0, 0, 1), np.clip(fy - j0, 0, 1)
        D = self.dist
        d00, d10, d01, d11 = D[j0, i0], D[j0, i0 + 1], D[j0 + 1, i0], D[j0 + 1, i0 + 1]
        d = (1 - ty) * ((1 - tx) * d00 + tx * d10) + ty * ((1 - tx) * d01 + tx * d11)
        gx = ((1 - ty) * (d10 - d00) + ty * (d11 - d01)) / self.res
        gy = ((1 - tx) * (d01 - d00) + tx * (d11 - d10)) / self.res
        return d, gx, gy, valid

    def free_at(self, x, y, clear=0.3):
        return self.lookup(self.dist, np.asarray(x, float), np.asarray(y, float)) > clear


def _box_corners(b):
    c, s, yaw = b['center'], b['size'], _yaw_of(b)
    ca, sa = math.cos(yaw), math.sin(yaw)
    hx, hy = s[0] / 2.0, s[1] / 2.0
    loc = np.array([[-hx, -hy], [hx, -hy], [hx, hy], [-hx, hy]])
    return np.column_stack([c[0] + ca * loc[:, 0] - sa * loc[:, 1], c[1] + sa * loc[:, 0] + ca * loc[:, 1]])


def _raster_box(occ, x0, y0, res, b):
    cr = _box_corners(b)
    lo = np.floor((cr.min(0) - [x0, y0]) / res).astype(int)
    hi = np.ceil((cr.max(0) - [x0, y0]) / res).astype(int) + 1
    lo = np.maximum(lo, 0)
    hi = np.minimum(hi, [occ.shape[1], occ.shape[0]])
    if (hi <= lo).any():
        return
    gx, gy = np.meshgrid(x0 + (np.arange(lo[0], hi[0]) + 0.5) * res, y0 + (np.arange(lo[1], hi[1]) + 0.5) * res)
    yaw = _yaw_of(b)
    ca, sa = math.cos(yaw), math.sin(yaw)
    dx, dy = gx - b['center'][0], gy - b['center'][1]
    u, v = ca * dx + sa * dy, -sa * dx + ca * dy
    # half a cell of slack so thin posts / fences (< res) still occupy one cell
    hx, hy = b['size'][0] / 2.0 + res / 2.0, b['size'][1] / 2.0 + res / 2.0
    occ[lo[1]:hi[1], lo[0]:hi[0]] |= (np.abs(u) <= hx) & (np.abs(v) <= hy)


def _rows_from_panels(panels):
    """Group projected panel boxes into E-W rows (by `row` key, else 0.5 m y clusters)."""
    if not panels:
        return []
    groups = {}
    if all(r is not None for r, _ in panels):
        for r, b in panels:
            groups.setdefault(r, []).append(b)
    else:
        ys = sorted(panels, key=lambda rb: rb[1]['center'][1])
        k, last = -1, None
        for _, b in ys:
            if last is None or b['center'][1] - last > 0.5:
                k += 1
            groups.setdefault(k, []).append(b)
            last = b['center'][1]
    rows = []
    for r, bs in groups.items():
        cr = np.concatenate([_box_corners(b) for b in bs])
        rows.append(dict(row=r, y=float(np.mean([b['center'][1] for b in bs])),
                         depth=float(cr[:, 1].max() - cr[:, 1].min()), x0=float(cr[:, 0].min()), x1=float(cr[:, 0].max())))
    return rows


def read_pcd(path):
    """Minimal PCD reader (x y z [...], float32 fields, ascii or binary)."""
    raw = open(path, 'rb').read()
    head_end = raw.index(b'DATA')
    nl = raw.index(b'\n', head_end)
    header = raw[:nl].decode('ascii', 'replace').split('\n')
    meta = {ln.split()[0]: ln.split()[1:] for ln in header if ln and not ln.startswith('#')}
    fields, sizes = meta['FIELDS'], list(map(int, meta['SIZE']))
    n = int(meta['POINTS'][0])
    body = raw[nl + 1:]
    if meta['DATA'][0] == 'ascii':
        arr = np.loadtxt(body.decode().split('\n'), ndmin=2)[:n]
    else:
        if set(sizes) != {4} or set(meta['TYPE']) != {'F'}:
            raise ValueError('binary PCD must be float32 fields')
        arr = np.frombuffer(body[:n * 4 * len(fields)], '<f4').reshape(n, len(fields))
    ix = [fields.index(k) for k in 'xyz']
    out = np.asarray(arr[:, ix], float)
    return out[np.isfinite(out).all(1)]


# ------------------------------------------------------------------------------------------ scans
def prepare_scan(points, frame='lidar', max_range=45.0, voxel=0.25, max_points=360):
    """Ground-removed, 2D-voxelized structure points in the base frame (N,2).

    points: VELO_DTYPE structured array or (N,>=3) float array. frame='lidar' adds the 0.85 m mount height.
    """
    if points is None:
        return np.empty((0, 2))
    if getattr(points, 'dtype', None) is not None and points.dtype.names:
        xyz = np.column_stack([points['x'], points['y'], points['z']]).astype(float)
    else:
        xyz = np.asarray(points, float).reshape(-1, np.shape(points)[-1] if np.ndim(points) > 1 else 3)[:, :3]
    if len(xyz) == 0:
        return np.empty((0, 2))
    z = xyz[:, 2] + (LIDAR_Z if frame == 'lidar' else 0.0)
    r = np.hypot(xyz[:, 0], xyz[:, 1])
    # range-adaptive ground + crop canopy cut tolerates ~3 deg terrain slope and low agrisolar crops
    ok = np.isfinite(r) & (r > 0.6) & (r < max_range) & (z > 0.45 + 0.045 * r) & (z < 7.0)
    p = xyz[ok, :2]
    if len(p) == 0:
        return p
    k = np.floor(p / voxel).astype(np.int64)
    _, first = np.unique(k[:, 0] * 1_000_003 + k[:, 1], return_index=True)
    p = p[np.sort(first)]
    if len(p) > max_points:
        p = p[np.linspace(0, len(p) - 1, max_points).astype(int)]
    return p


# ---------------------------------------------------------------------------------------- outputs
@dataclass
class LocalizationState:
    x: float
    y: float
    z: float
    yaw: float
    cov_xy: np.ndarray
    corridor_id: int
    corridor_conf: float
    heading_sign: int
    scan_score: float
    vpr_used: bool
    mode: str
    converged: bool
    reverse_vpr: bool = False
    runtime_ms: float = 0.0


@dataclass
class NavTarget:
    x_goal: float
    y_goal: float
    next_wp: tuple
    reached: bool
    dist_m: float
    lateral_err_m: float
    path: list = field(default_factory=list)


@dataclass
class VPRDecision:
    used: bool
    reason: str
    idx: int = -1
    xy: np.ndarray | None = None
    corridor: int = -1
    z1: float = 0.0
    ratio: float = 0.0
    reverse: bool = False
    sigma: float = 0.0


@dataclass
class OdomDelta:
    """Measured body-frame increment since the previous step (metres, radians). ds<0 means reversing."""
    ds: float
    dyaw: float
    dlat: float = 0.0


# --------------------------------------------------------------------------------------------- VPR
class RowGuardV2:
    """Guarded VPR: displacement-conditioned, haze-robust (z-score + top1/top2 ratio), reverse-aware."""

    def __init__(self, db_desc, db_xy, db_yaw, db_corridor=None, one_way=True, z_min=3.0, ratio_min=1.12,
                 sigma_xy=1.0, exclude_m=4.0, dark_luma=12.0):
        D = np.asarray(db_desc, float)
        self.D = D / (np.linalg.norm(D, axis=1, keepdims=True) + 1e-12)
        self.xy = np.asarray(db_xy, float)
        self.yaw = np.asarray(db_yaw, float)
        self.corr = np.asarray(db_corridor if db_corridor is not None else -np.ones(len(D)), int)
        self.s = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(self.xy, axis=0), axis=1))]
        self.one_way, self.z_min, self.ratio_min = one_way, z_min, ratio_min
        self.sigma_xy, self.exclude_m, self.dark_luma = sigma_xy, exclude_m, dark_luma
        self.prev_s, self.travel, self.rejects = None, 0.0, 0

    def update(self, desc, est_xy, est_yaw, est_cov_xy, ds=0.0, luma=None, night=False):
        self.travel += abs(float(ds))
        if night or desc is None or (luma is not None and luma < self.dark_luma):
            return VPRDecision(False, 'dark')
        est_xy = np.asarray(est_xy, float)
        # 3) reverse travel: the rover's view direction disagrees with every nearby database frame
        near = np.linalg.norm(self.xy - est_xy, axis=1) < 3.0
        if near.any():
            ali = np.cos(wrap(self.yaw[near] - est_yaw))
            if self.one_way and ali.max() < 0.0:
                return VPRDecision(False, 'reverse', reverse=True)
        q = np.asarray(desc, float)
        sims = self.D @ (q / (np.linalg.norm(q) + 1e-12))
        # 2) per-query z-score is invariant to haze's affine compression of cosine scores
        z = (sims - sims.mean()) / (sims.std() + 1e-12)
        i1 = int(np.argmax(z))
        far = np.abs(self.s - self.s[i1]) > self.exclude_m
        z2 = float(z[far].max()) if far.any() else 0.0
        z1 = float(z[i1])
        ratio = z1 / max(z2, 1e-3)
        dec = VPRDecision(False, '', i1, self.xy[i1].copy(), int(self.corr[i1]), z1, ratio)
        if z1 < self.z_min or ratio < self.ratio_min:
            dec.reason = 'ambiguous'
            return dec
        if self.one_way and math.cos(float(wrap(self.yaw[i1] - est_yaw))) < 0.0:
            dec.reason, dec.reverse = 'reverse', True
            return dec
        S = np.asarray(est_cov_xy, float) + np.eye(2) * self.sigma_xy ** 2
        d = self.xy[i1] - est_xy
        if float(d @ np.linalg.solve(S, d)) > CHI2_2D_3SIG:
            dec.reason = 'inconsistent'  # contradicts LiDAR-inertial pose by > 3 sigma
            return dec
        # 1) temporal check in metres travelled, not frames or seconds
        if self.prev_s is not None and self.travel < 25.0:
            if abs(self.s[i1] - self.prev_s) > 1.5 + 0.15 * self.travel:
                self.rejects += 1
                if self.rejects < 5:
                    dec.reason = 'temporal'
                    return dec
        self.prev_s, self.travel, self.rejects = float(self.s[i1]), 0.0, 0
        dec.used, dec.reason = True, 'ok'
        dec.sigma = self.sigma_xy / min(1.0, 0.5 + 0.25 * (z1 - self.z_min))
        return dec


# --------------------------------------------------------------------------------------- localizer
class SolarParkLocalizer:
    # sigma_ds=0.3: skid-steer wheels on sand over-report travel by up to ~4x when stalled in a headland
    # turn (live PhysX run, Dec 2026); 0.05 let the odometry prior outvote the LiDAR fit.
    def __init__(self, smap: ParkStructureMap, init_pose=None, night_mode=False, height_fn=None,
                 sigma_ds=0.3, sigma_yaw_per_m=0.03, sigma_gyro=0.003, max_points=360, seed=0):
        self.map = smap
        self.night_mode = night_mode
        self.height_fn = height_fn
        self.sigma_ds, self.sigma_yaw_per_m, self.sigma_gyro = sigma_ds, sigma_yaw_per_m, sigma_gyro
        self.max_points = max_points
        self.rng = np.random.default_rng(seed)
        self.guard: RowGuardV2 | None = None
        # row-shift hypotheses span the whole park so any aliased corridor can be caught
        self.SHIFTS = np.arange(-max(2, len(smap.corridor_ys) - 1), max(2, len(smap.corridor_ys) - 1) + 1)
        self.reset(init_pose, global_search=init_pose is None)  # no dock pose -> cold-start global search

    @classmethod
    def from_site(cls, site, map_key=None, pcd_path=None, night_mode=False, init_pose=None, **kw):
        smap = ParkStructureMap.from_site(site, map_key, pcd_path=pcd_path)
        h = getattr(site, 'height', None)
        return cls(smap, init_pose=init_pose, night_mode=night_mode, height_fn=h, **kw)

    def attach_vpr(self, guard: RowGuardV2):
        self.guard = guard

    # ---- lifecycle
    def reset(self, init_pose=None, global_search=False, init_sigma=(0.3, 0.3, math.radians(3.0))):
        self._odom_prev = None
        self.lost = 0
        self.belief = np.zeros(len(self.SHIFTS))
        self.shift_streak = self.commit_streak = 0
        self.row_travel = self.gw_travel = 0.0
        self.row_sigma = self.map.row_pitch / 3.0  # dock start: rows known; after global search: flat
        self.last_score = 0.0
        self.need_search = True
        if init_pose is not None and not global_search:
            self.mode = 'track'
            self.x = np.array(init_pose, float)[:3]
            self.P = np.diag(np.square(init_sigma))
            return
        if init_pose is None and not global_search:
            raise ValueError('need init_pose or global_search=True')
        self._init_particles(init_pose)

    def _init_particles(self, around=None, n_max=6000):
        m = self.map
        pts = []
        if around is not None:  # seed extra particles around a last known pose (plus the whole park below)
            a = np.asarray(around, float)
            for dy in np.arange(-3, 4) * 0.5:
                for dx in np.arange(-6, 7) * 0.5:
                    for dyaw in np.radians([-10, 0, 10, 170, 180, 190]):
                        pts.append((a[0] + dx, a[1] + dy, a[2] + dyaw))
        # whole park: every corridor and both headlands, both headings
        for cy, (x0, x1) in zip(m.corridor_ys, m.corridor_x_bounds):
            for x in np.arange(x0 - 4.0, x1 + 4.0, 0.75):
                for oy in (-0.4, 0.0, 0.4):
                    for yaw in (0.0, math.pi):
                        pts.append((x, cy + oy, yaw))
        if len(m.corridor_ys):
            ylo, yhi = m.corridor_ys.min() - m.row_pitch, m.corridor_ys.max() + m.row_pitch
            for x in (m.corridor_x_bounds[:, 0].min() - 3.0, m.corridor_x_bounds[:, 1].max() + 3.0):
                for y in np.arange(ylo, yhi, 0.75):
                    for yaw in (math.pi / 2, -math.pi / 2):
                        pts.append((x, y, yaw))
        P = np.array(pts, float)
        P = P[m.free_at(P[:, 0], P[:, 1], 0.2)]
        if len(P) > n_max:
            P = P[self.rng.choice(len(P), n_max, replace=False)]
        self.seeds = P.copy()
        self.parts = P
        self.logw = np.zeros(len(P))
        self.travel_global = 0.0
        self.mode = 'global'
        self.x = P[0].copy() if len(P) else np.zeros(3)
        self.P = np.diag([25.0, 25.0, 1.0])

    # ---- odometry
    def _delta(self, odom):
        if isinstance(odom, OdomDelta):
            return odom.ds, odom.dlat, odom.dyaw
        a = np.asarray(odom, float)
        if a.shape == (2,):
            return float(a[0]), 0.0, float(a[1])
        if a.shape == (4, 4):
            pose = np.array([a[0, 3], a[1, 3], math.atan2(a[1, 0], a[0, 0])])
        elif a.shape in ((7,), (8,)):  # TUM [t] x y z qx qy qz qw
            q = a[-4:]
            yaw = math.atan2(2 * (q[3] * q[2] + q[0] * q[1]), 1 - 2 * (q[1] ** 2 + q[2] ** 2))
            pose = np.array([a[-7], a[-6], yaw])
        elif a.shape == (3,):  # absolute odom-frame (x, y, yaw)
            pose = a.copy()
        else:
            raise ValueError(f'odometry input shape {a.shape} not understood')
        prev, self._odom_prev = self._odom_prev, pose
        if prev is None:
            return 0.0, 0.0, 0.0
        c, s = math.cos(prev[2]), math.sin(prev[2])
        d = pose[:2] - prev[:2]
        return c * d[0] + s * d[1], -s * d[0] + c * d[1], float(wrap(pose[2] - prev[2]))

    def _predict(self, ds, dlat, dyaw, dt):
        th = self.x[2] + 0.5 * dyaw
        c, s = math.cos(th), math.sin(th)
        self.x = self.x + [c * ds - s * dlat, s * ds + c * dlat, dyaw]
        self.x[2] = float(wrap(self.x[2]))
        F = np.array([[1, 0, -s * ds - c * dlat], [0, 1, c * ds - s * dlat], [0, 0, 1.0]])
        G = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]])
        a = abs(ds) + abs(dlat)
        Q = np.diag([(self.sigma_ds * abs(ds) + 0.002) ** 2, (0.02 * a + 0.002) ** 2,
                     (self.sigma_yaw_per_m * a + self.sigma_gyro * math.sqrt(max(dt, 1e-3))) ** 2])
        self.P = F @ self.P @ F.T + G @ Q @ G.T
        self.row_travel += a
        self.gw_travel += a
        if self.mode == 'global' and len(self.parts):
            n = len(self.parts)
            dsn = ds * (1 + self.rng.normal(0, 0.03, n))
            dyn = dyaw + self.rng.normal(0, 0.01 + 0.02 * a, n)
            th = self.parts[:, 2] + 0.5 * dyn
            self.parts[:, 0] += np.cos(th) * dsn - np.sin(th) * dlat
            self.parts[:, 1] += np.sin(th) * dsn + np.cos(th) * dlat
            self.parts[:, 2] = wrap(self.parts[:, 2] + dyn)
            self.travel_global += a

    # ---- scoring
    def _scores(self, pts, poses, grid=None):
        """Mean likelihood-field score of scan pts (M,2) at K poses (K,3) -> (K,)."""
        c, s = np.cos(poses[:, 2])[:, None], np.sin(poses[:, 2])[:, None]
        wx = poses[:, 0:1] + c * pts[None, :, 0] - s * pts[None, :, 1]
        wy = poses[:, 1:2] + s * pts[None, :, 0] + c * pts[None, :, 1]
        return self.map.lookup(self.map.like if grid is None else grid, wx, wy).mean(axis=1)

    def _correlative(self, pts, center, win_xy, win_yaw, step_xy, step_yaw, prior_P=None):
        oxy = np.arange(-win_xy, win_xy + 1e-9, step_xy)
        oyaw = np.arange(-win_yaw, win_yaw + 1e-9, step_yaw) if win_yaw > 0 else np.zeros(1)
        gx, gy, gt = np.meshgrid(oxy, oxy, oyaw, indexing='ij')
        cand = np.column_stack([center[0] + gx.ravel(), center[1] + gy.ravel(), center[2] + gt.ravel()])
        sc = self._scores(pts, cand)
        obj = 30.0 * np.log(sc + 0.02)
        if prior_P is not None:
            d = cand - center
            obj -= 0.5 * np.einsum('ki,ij,kj->k', d, np.linalg.inv(prior_P), d)
        k = int(np.argmax(obj))
        return cand[k], float(sc[k])

    # ---- main step
    def step(self, odom_pose_or_delta, lidar_points_body=None, imu_gyr_z=None, rgb_desc=None, rgb_luma=None,
             dt=0.1, lidar_frame='lidar'):
        t0 = time.perf_counter()
        ds, dlat, dyaw = self._delta(odom_pose_or_delta)
        if imu_gyr_z is not None:
            dyaw = float(imu_gyr_z) * dt  # gyro beats wheel-differential yaw
        self._predict(ds, dlat, dyaw, dt)
        pts = prepare_scan(lidar_points_body, frame=lidar_frame, max_points=self.max_points)
        vpr_used = reverse = False
        if self.mode == 'global':
            self._global_update(pts)
        elif len(pts) >= 25:
            self._track_update(pts)
        else:
            self.last_score = 0.0  # sparse LiDAR: odometry only, covariance grows
        if self.mode == 'track' and self.guard is not None and not self.night_mode:
            dec = self.guard.update(rgb_desc, self.x[:2], self.x[2], self.P[:2, :2], ds, rgb_luma, self.night_mode)
            reverse = dec.reverse
            if dec.used:
                vpr_used = self._vpr_update(dec)
        st = self.state(vpr_used)
        st.reverse_vpr = reverse
        st.runtime_ms = (time.perf_counter() - t0) * 1e3
        return st

    def _track_update(self, pts):
        x_pred, P_pred = self.x.copy(), self.P.copy()
        sx = math.sqrt(max(np.linalg.eigvalsh(P_pred[:2, :2]).max(), 0.0))
        syaw = math.sqrt(P_pred[2, 2])
        center = x_pred
        if self.need_search or sx > 0.2 or syaw > math.radians(3):
            sub = pts[::max(1, len(pts) // 150)]
            win = float(np.clip(3 * sx, 0.3, 2.0))
            wyaw = float(np.clip(3 * syaw, math.radians(2), math.radians(15)))
            center, _ = self._correlative(sub, x_pred, win, wyaw, max(0.1, win / 10), max(math.radians(1), wyaw / 4),
                                          prior_P=P_pred + np.diag([0.05, 0.05, 1e-3]))
            self.need_search = False
        x_new, P_new, (ninl, frac), ok = self._refine(pts, center, x_pred, P_pred)
        e = x_new - x_pred
        e[2] = wrap(e[2])
        mahal = float(e @ np.linalg.solve(P_pred + np.diag([0.01, 0.01, 1e-4]), e))
        self.last_score = frac
        if not ok or frac < 0.22 or mahal > CHI2_3D_GATE:
            self.lost += 1
            self.P = P_pred + np.diag([0.002, 0.002, 1e-5])
            self.need_search = True
            # Only drop into park-wide global relocalization if persistently lost AND uncertainty is genuinely large.
            if self.lost > 120 and sx > 3.5:
                self._init_particles(self.x)
            return
        self.lost = 0
        self.x, self.P = x_new, 0.5 * (P_new + P_new.T)
        self._row_belief(pts)

    def _refine(self, pts, start, x_pred, P_pred, iters=8):
        """Iterated EKF / MAP from `start`: robust point-to-distance-field residuals + Gaussian prior at x_pred."""
        x = np.array(start, float)
        Pinv = np.linalg.inv(P_pred + np.eye(3) * 1e-9)
        px, py = pts[:, 0], pts[:, 1]
        H, stats = Pinv, (0, 0.0)
        for _ in range(iters):
            c, s = math.cos(x[2]), math.sin(x[2])
            d, gx, gy, valid = self.map.bilinear_dist(x[0] + c * px - s * py, x[1] + s * px + c * py)
            w = np.where(d < 0.15, 1.0, 0.15 / np.maximum(d, 1e-9)) * (d < 1.0) * valid
            ninl = int((w > 0).sum())
            stats = (ninl, float((d < 0.3).mean()))
            if ninl < 15:
                return x_pred, P_pred, stats, False
            sig2 = 0.16 ** 2 * max(1.0, ninl / 30.0)
            J = np.column_stack([gx, gy, gx * (-s * px - c * py) + gy * (c * px - s * py)])
            Jw = J * (w / sig2)[:, None]
            e = x - x_pred
            e[2] = wrap(e[2])
            H = Jw.T @ J + Pinv
            dx = -np.linalg.solve(H + np.eye(3) * 1e-6, Jw.T @ d + Pinv @ e)
            x = x + dx
            if abs(dx[0]) + abs(dx[1]) < 1e-3 and abs(dx[2]) < 1e-4:
                break
        x[2] = float(wrap(x[2]))
        return x, np.linalg.inv(H), stats, True

    def _row_belief(self, pts):
        """Discrete belief over 'my estimate is k rows off' — catches perfect-row-aliasing lock errors."""
        m = self.map
        if not len(m.corridor_ys) or self.row_travel < 0.25 or m.corridor_id(self.x[:2]) < 0:
            return
        self.row_travel = 0.0
        sub = pts[::max(1, len(pts) // 120)]
        sc = np.empty(len(self.SHIFTS))
        ylo, yhi = m.corridor_ys.min() - m.row_pitch / 2, m.corridor_ys.max() + m.row_pitch / 2
        for i, k in enumerate(self.SHIFTS):
            c = self.x + [0.0, k * m.row_pitch, 0.0]
            if k and (not ylo <= c[1] <= yhi or not m.free_at(c[0], c[1], 0.3)):
                sc[i] = 0.0
                continue
            # same small search for every hypothesis so the max-over-noise bias is shared
            _, sc[i] = self._correlative(sub, c, 0.3, math.radians(2), 0.1, math.radians(1))
        ll = np.clip(20.0 * (sc - sc[self.SHIFTS == 0][0]), -5.0, 5.0)
        self.belief = 0.95 * self.belief + ll
        sig_y2 = self.P[1, 1] + self.row_sigma ** 2
        logp = self.belief - (self.SHIFTS * m.row_pitch) ** 2 / (2 * sig_y2)
        p = np.exp(logp - logp.max())
        p /= p.sum()
        self.row_p = p
        best = int(np.argmax(p))
        k = int(self.SHIFTS[best])
        if k != 0 and p[best] > 0.97:
            self.shift_streak += 1
            if self.shift_streak >= 5:
                self.x[1] += k * m.row_pitch
                self.belief = np.zeros(len(self.SHIFTS))
                self.shift_streak = 0
                self.row_sigma = m.row_pitch / 3.0
                self.need_search = True
        else:
            self.shift_streak = 0
        # sustained support for the current row commits it (narrows the prior back to dock-level)
        self.commit_streak = self.commit_streak + 1 if (k == 0 and p[best] > 0.97) else 0
        if self.commit_streak >= 5:
            self.row_sigma = m.row_pitch / 3.0

    def _global_update(self, pts):
        if len(pts) < 25 or not len(self.parts) or self.gw_travel < 0.3:  # decorrelate: weigh per 0.3 m
            return
        self.gw_travel = 0.0
        sub = pts[::max(1, len(pts) // 100)]
        sc = self._scores(sub, self.parts, self.map.like_coarse)
        self.logw += 3.0 * np.log(sc + 0.02)
        self.logw -= self.logw.max()
        w = np.exp(self.logw)
        w /= w.sum()
        if 1.0 / np.sum(w ** 2) < 0.4 * len(w):  # systematic resampling with jitter
            n = min(len(w), 1500)
            u = (self.rng.random() + np.arange(n)) / n
            idx = np.minimum(np.searchsorted(np.cumsum(w), u), len(w) - 1)
            self.parts = self.parts[idx] + self.rng.normal(0, 1, (n, 3)) * [0.08, 0.08, math.radians(1.0)]
            # augmented MCL: re-inject 5% park-wide seeds so an evicted true mode can come back
            k = n // 20
            j = self.rng.choice(len(self.seeds), k, replace=False)
            self.parts[self.rng.choice(n, k, replace=False)] = self.seeds[j]
            self.logw = np.zeros(n)
            w = np.full(n, 1.0 / n)
        b = int(np.argmax(w))
        d = self.parts - self.parts[b]
        cl = (np.hypot(d[:, 0], d[:, 1]) < 1.0) & (np.abs(wrap(d[:, 2])) < math.radians(20))
        mass = float(w[cl].sum())
        ang = math.atan2(np.sum(w[cl] * np.sin(self.parts[cl, 2])), np.sum(w[cl] * np.cos(self.parts[cl, 2])))
        self.x = np.array([np.sum(w[cl] * self.parts[cl, 0]) / mass, np.sum(w[cl] * self.parts[cl, 1]) / mass, ang])
        self.global_mass = mass
        self.last_score = float(sc[b])
        if mass > 0.95 and self.travel_global > 10.0:
            self.mode = 'track'
            self.row_sigma = 10.0 * self.map.row_pitch  # row still unproven: flat prior over corridors
            self.P = np.diag([0.3 ** 2, 0.3 ** 2, math.radians(4) ** 2])
            self.need_search = True
            self.belief = np.zeros(len(self.SHIFTS))
            self.lost = 0
            self._track_update(pts)

    def _vpr_update(self, dec):
        Rm = np.eye(2) * dec.sigma ** 2
        S = self.P[:2, :2] + Rm
        nu = dec.xy - self.x[:2]
        if float(nu @ np.linalg.solve(S, nu)) > CHI2_2D_3SIG:
            return False
        K = self.P[:, :2] @ np.linalg.inv(S)
        self.x = self.x + K @ nu
        self.x[2] = float(wrap(self.x[2]))
        self.P = (np.eye(3) - K[:, :2] @ np.eye(2, 3)) @ self.P
        return True

    # ---- outputs
    def state(self, vpr_used=False):
        x, y, yaw = map(float, self.x)
        z = float(self.height_fn(x, y)) if self.height_fn is not None else 0.0
        cid = self.map.corridor_id(np.array([x, y]))
        if self.mode == 'global':
            conf = float(getattr(self, 'global_mass', 0.0))
        else:
            conf = float(self.row_p[self.SHIFTS == 0][0]) if hasattr(self, 'row_p') else 0.5
        conv = self.mode == 'track' and math.sqrt(max(self.P[0, 0], self.P[1, 1])) < 0.5 and conf > 0.6
        return LocalizationState(x, y, z, yaw, self.P[:2, :2].copy(), cid, conf, 1 if math.cos(yaw) >= 0 else -1,
                                 float(self.last_score), bool(vpr_used), self.mode, bool(conv))

    def navigate_to_row(self, target_row_id, current_est=None, tol=0.35, headland_clear=2.5, entry_m=1.0):
        """Next waypoint and arrival status for dispatch into corridor `target_row_id` via the nearest headland."""
        m = self.map
        if not 0 <= target_row_id < len(m.corridor_ys):
            raise ValueError(f'target corridor {target_row_id} not in 0..{len(m.corridor_ys) - 1}')
        est = current_est if current_est is not None else self.state()
        x, y = est.x, est.y
        ty = float(m.corridor_ys[target_row_id])
        x0, x1 = m.corridor_x_bounds[target_row_id]
        west = abs(x - x0) <= abs(x - x1)
        gx = x0 + entry_m if west else x1 - entry_m
        hx = (x0 - headland_clear) if west else (x1 + headland_clear)
        cur = m.corridor_id(np.array([x, y]))
        goal = (float(gx), ty)
        if cur == target_row_id:
            path = [goal]
        elif cur >= 0:  # leave current corridor to the headland, cross, enter
            path = [(float(hx), float(m.corridor_ys[cur])), (float(hx), ty), goal]
        elif abs(y - ty) > 0.4:
            path = [(float(hx), ty), goal]
        else:
            path = [goal]
        dist = math.hypot(x - goal[0], y - goal[1])
        return NavTarget(goal[0], goal[1], path[0], dist < tol, dist, y - ty, path)
