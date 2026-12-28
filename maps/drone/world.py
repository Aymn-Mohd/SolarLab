"""What the drone can hit, and where the ground and landing pad are (metres, x east, y north, z up, z=0 at the pad)."""
from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Callable, Optional

import numpy as np
from scipy.spatial.transform import Rotation

SECTOR_M = 48.0  # a large park is flown as one sector of this size


@dataclass
class World:
    lo: np.ndarray                 # (N, 3) panel box minima
    hi: np.ndarray                 # (N, 3) panel box maxima
    pad_xy: np.ndarray             # (2,)
    ground: Callable[[float, float], float] = lambda x, y: 0.0
    ground_z: float = 0.0          # map height of this frame's z = 0
    margin_m: float = 8.0          # geofence around the panels and the pad
    bounds: tuple = field(init=False)

    def __post_init__(self):
        xy_lo = np.minimum(self.lo[:, :2].min(0), self.pad_xy)
        xy_hi = np.maximum(self.hi[:, :2].max(0), self.pad_xy)
        self.bounds = (*(xy_lo - self.margin_m), *(xy_hi + self.margin_m))

    @property
    def top(self) -> float:
        return float(self.hi[:, 2].max())

    def collision(self, pos, radius: float, half_height: float) -> str:
        """'' when clear. Panel boxes reach down to the ground, which covers the posts and tables."""
        x0, y0, x1, y1 = self.bounds
        if not (x0 - 1 <= pos[0] <= x1 + 1 and y0 - 1 <= pos[1] <= y1 + 1):
            return 'out_of_bounds'
        hit = ((pos[0] + radius >= self.lo[:, 0]) & (pos[0] - radius <= self.hi[:, 0])
               & (pos[1] + radius >= self.lo[:, 1]) & (pos[1] - radius <= self.hi[:, 1])
               & (pos[2] - half_height <= self.hi[:, 2]))
        return 'panel_collision' if hit.any() else ''

    def surface_below(self, pos) -> float:
        over = ((pos[0] >= self.lo[:, 0]) & (pos[0] <= self.hi[:, 0]) & (pos[1] >= self.lo[:, 1])
                & (pos[1] <= self.hi[:, 1]) & (self.hi[:, 2] <= pos[2] + 0.05))
        ground = self.ground(float(pos[0]), float(pos[1]))
        return max(ground, float(self.hi[over, 2].max())) if over.any() else ground


def _boxes(centers, sizes, rotations):
    half = np.array([np.abs(r) @ (0.5 * s) for r, s in zip(rotations, sizes)])
    return centers - half, centers + half


def from_farm(seed: int = 100, farm_cfg: Optional[dict] = None) -> World:
    """SolarLab's synthetic farm (sim.layout), for flying without Isaac Sim. Needs pandas and pvlib."""
    import sim

    cfg = copy.deepcopy(sim.DEFAULT if farm_cfg is None else farm_cfg)
    sim.validate(cfg)
    panels, _digest, _mission = sim.layout(cfg, sim.streams(seed)[0])
    f = cfg['farm']
    size = np.array([f['width_m'], f['length_m']] if f['orientation'] == 'portrait' else [f['length_m'], f['width_m']])
    poses = np.array([panels[k] for k in sorted(panels)], dtype=float)  # x, y, z, yaw, tilt
    centers, sizes = poses[:, :3], np.tile([*size, f['thickness_m']], (len(poses), 1))
    lo, hi = _boxes(centers, sizes, Rotation.from_euler('ZX', poses[:, 3:5], degrees=True).as_matrix())
    return World(lo, hi, np.array([lo[:, 0].min() - 2.5, 0.5 * (lo[:, 1].min() + hi[:, 1].max())]))


def _pad_position(site, centers, width: float) -> np.ndarray:
    """West of the middle of the sector; on Europe's scan, the clearest drivable spot near there."""
    want = np.array([centers[:, 0].min() - 0.5 * width - 2.5, 0.5 * (centers[:, 1].min() + centers[:, 1].max())])
    if not hasattr(site, 'free'):
        return want
    from scipy import ndimage

    cell = 0.25  # maps.farm.OCC
    clear = ndimage.distance_transform_edt(site.free) * cell
    y, x = np.nonzero(site.free)
    xy = np.column_stack([x, y]) * cell + site.lo + 0.5 * cell
    score = np.minimum(clear[y, x], 1.5) - 0.1 * np.linalg.norm(xy - want, axis=1)
    return xy[int(np.argmax(score))]


def from_site(site) -> World:
    """The panels of an Isaac map: `site.catalogue` (sand, agri) or the converted Europe scan."""
    if hasattr(site, 'catalogue'):
        panels = [p for p in site.catalogue if p.get('kind') == 'panel']
        centers = np.array([p['center'] for p in panels], dtype=float)
        sizes = np.array([p['size'] for p in panels], dtype=float)
        rotations = Rotation.from_euler('ZX', [[p.get('yaw_deg', 0.0), p['tilt_deg']] for p in panels], degrees=True).as_matrix()
        corner = centers[:, :2].min(0)
    else:
        # maps/farm.py: one frame per module column, tables in the same order.
        frames = np.load(site.root / 'farm.npz')['frames']
        tables = [t for t in site.layout['tables'] for _ in range(t['cols'])]
        if len(frames) != len(tables):
            raise ValueError('farm.npz and farm.json disagree about the module columns')
        centers, sizes, rotations = [], [], []
        for f, t in zip(frames, tables):
            rot = Rotation.from_quat(f[3:7]).as_matrix()
            for j in range(t['rows']):
                centers.append(f[:3] + rot[:, 1] * (j + 0.5 - t['rows'] / 2) * f[8])
                sizes.append([f[7] - 0.02, f[8] - 0.02, 0.035])
                rotations.append(rot)
        centers, sizes, rotations = np.array(centers), np.array(sizes), np.array(rotations)
        corner = np.array([-12.0, -9.0])  # the corridors the rover also drives
    if len(centers) > 400:
        keep = ((centers[:, :2] >= corner) & (centers[:, :2] <= corner + SECTOR_M)).all(1)
        centers, sizes, rotations = centers[keep], sizes[keep], rotations[keep]
    if not len(centers):
        raise ValueError('the site has no panels')
    pad = _pad_position(site, centers, float(sizes[0][0]))
    ground_z = float(site.height(*pad))
    lo, hi = _boxes(centers - [0.0, 0.0, ground_z], sizes, rotations)
    return World(lo, hi, pad, ground=lambda x, y: float(site.height(x, y)) - ground_z, ground_z=ground_z)
