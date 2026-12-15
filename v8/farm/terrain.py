"""Metre-based ENU collision terrain (X east, Y north, Z up).

Modes
  flat     z = 0 everywhere (original SolarLab flat ground, preserved exactly).
  twin     the existing twin/terrain.py height formula (grade, cross, rollHeight,
           rough, rut, terrainSeed, pitch), reproduced for parity.
  rolling  the twin controls plus two noise scales: broad rises and smaller ridges.

height() is the single collision surface shared by layout anchoring, supports, rover
routes and tile boundaries. It is a pure function of world (x, y), so neighbouring
tiles sample identical boundary heights. texture() is visual microtexture only and
is never added to height().
"""
import math
import numpy as np
from .rng import key64, value_noise

TWIN_KEYS = ('grade', 'cross', 'rollHeight', 'rough', 'rut')
DEFAULTS = {
    'flat': dict(),
    'twin': dict(grade=0., cross=0., rollHeight=0., rough=0., rut=0.),
    'rolling': dict(grade=0., cross=0., rollHeight=0., rough=0., rut=0.,
                    broad_m=0.45, broad_wavelength_m=48., broad_octaves=2,
                    ridge_m=0.08, ridge_wavelength_m=9., microtexture_m=0.004),
}
LIMITS = dict(grade=(-8, 8), cross=(-8, 8), rollHeight=(0, .25), rough=(0, .025), rut=(0, .05),
              broad_m=(0, 1.5), broad_wavelength_m=(10, 500), broad_octaves=(1, 4),
              ridge_m=(0, .3), ridge_wavelength_m=(2, 60), microtexture_m=(0, .02))


class Terrain:
    def __init__(self, mode='flat', seed=100, pitch=6.0, **params):
        if mode not in DEFAULTS:
            raise ValueError(f'terrain must be one of {sorted(DEFAULTS)}, got {mode!r}')
        self.mode = mode
        p = dict(DEFAULTS[mode])
        unknown = set(params) - set(p) - {'terrainSeed'}
        if unknown:
            raise ValueError(f'unknown terrain parameters for {mode}: {sorted(unknown)}')
        p.update(params)
        for k, v in p.items():
            if k in LIMITS and not LIMITS[k][0] <= v <= LIMITS[k][1]:
                raise ValueError(f'terrain {k}={v} outside {LIMITS[k]}')
        p['terrainSeed'] = int(params.get('terrainSeed', seed))
        p['pitch'] = float(pitch)
        self.params = p
        self._phase = p['terrainSeed'] * .731
        self._salt = [key64('terrain', p['terrainSeed'], layer) for layer in ('broad0', 'broad1', 'broad2', 'broad3', 'ridge', 'micro')]

    def describe(self):
        return dict(mode=self.mode, units='m', frame='ENU, Z up', **self.params)

    def _twin(self, x, y):
        c, p = self.params, self._phase
        return (.01 * (c['grade'] * x + c['cross'] * y)
                + c['rollHeight'] * np.sin(.63 * x + p) * np.cos(.47 * y - p)
                + c['rough'] * np.sin(3.1 * x + p) * np.cos(2.8 * y + p)
                - c['rut'] * np.exp(-((np.abs(y - c['pitch'] * (np.floor(y / c['pitch']) + .5)) - .245) / .12) ** 2))

    def height_array(self, x, y):
        x, y = np.broadcast_arrays(np.asarray(x, float), np.asarray(y, float))
        if self.mode == 'flat':
            return np.zeros(x.shape)
        z = self._twin(x, y)
        if self.mode == 'rolling':
            c = self.params
            amp, lam = c['broad_m'], c['broad_wavelength_m']
            norm = sum(.5 ** k for k in range(int(c['broad_octaves'])))
            for k in range(int(c['broad_octaves'])):
                s = 2 ** k
                z = z + amp * .5 ** k / norm * value_noise(self._salt[k], x * s / lam, y * s / lam)
            if c['ridge_m']:
                n = value_noise(self._salt[4], x / c['ridge_wavelength_m'], y / c['ridge_wavelength_m'])
                z = z + c['ridge_m'] * ((1 - np.abs(n)) ** 2 - .5)
        return z

    def height(self, x, y):
        z = self.height_array(x, y)
        return float(z) if z.ndim == 0 else z

    def gradient(self, x, y, h=.005):
        x = np.asarray(x, float)
        y = np.asarray(y, float)
        gx = (self.height_array(x + h, y) - self.height_array(x - h, y)) / (2 * h)
        gy = (self.height_array(x, y + h) - self.height_array(x, y - h)) / (2 * h)
        return gx, gy

    def normal_array(self, x, y):
        gx, gy = self.gradient(x, y)
        n = np.stack(np.broadcast_arrays(-gx, -gy, np.ones_like(gx)), axis=-1)
        return n / np.linalg.norm(n, axis=-1, keepdims=True)

    def normal(self, x, y):
        n = self.normal_array(x, y)
        return tuple(float(v) for v in n) if n.ndim == 1 else n

    def slope_deg(self, x, y):
        gx, gy = self.gradient(x, y)
        return np.degrees(np.arctan(np.hypot(gx, gy)))

    def texture(self, x, y):
        """Visual-only microtexture displacement in metres. Never used for collision."""
        a = self.params.get('microtexture_m', 0.)
        if not a:
            return np.zeros(np.broadcast(np.asarray(x), np.asarray(y)).shape)
        return a * value_noise(self._salt[5], np.asarray(x, float) / .35, np.asarray(y, float) / .35)

    def grid(self, x0, y0, x1, y1, step):
        """Shared world-aligned sample grid: samples sit on integer multiples of step."""
        xs = np.arange(math.floor(x0 / step), math.ceil(x1 / step) + 1) * step
        ys = np.arange(math.floor(y0 / step), math.ceil(y1 / step) + 1) * step
        return xs, ys, self.height_array(xs[None, :], ys[:, None])
