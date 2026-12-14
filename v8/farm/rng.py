"""Deterministic random streams and world-coordinate lattice noise.

Every random draw is keyed by (site seed, layer name, spatial or object key), so
changing one layer (for example weather or jitter) never shifts another layer's
values, and a value depends only on its world key, never on tile or load order.
"""
import hashlib
import numpy as np

_M1 = np.uint64(0xBF58476D1CE4E5B9)
_M2 = np.uint64(0x94D049BB133111EB)
_GOLD = np.uint64(0x9E3779B97F4A7C15)


def key64(*parts):
    """Stable 64-bit integer from any printable key parts."""
    text = '/'.join(str(p) for p in parts).encode()
    return int.from_bytes(hashlib.sha256(text).digest()[:8], 'little')


def stream(seed, layer, *key):
    """Independent numpy Generator for (seed, layer, key...)."""
    return np.random.Generator(np.random.PCG64(key64('solarlab-v8', seed, layer, *key)))


def _mix(z):
    # Wrapping uint64 arithmetic; callers hold np.errstate(over='ignore') (entering it per call dominated
    # scalar terrain queries).
    z = (z ^ (z >> np.uint64(30))) * _M1
    z = (z ^ (z >> np.uint64(27))) * _M2
    return z ^ (z >> np.uint64(31))


def _lattice(salt, ix, iy):
    ix = np.asarray(ix, np.int64).astype(np.uint64)
    iy = np.asarray(iy, np.int64).astype(np.uint64)
    z = _mix(np.uint64(salt) ^ (ix * _GOLD)) ^ (iy * _M2)
    z = _mix(z + _GOLD)
    return (z >> np.uint64(11)).astype(np.float64) * (1.0 / 9007199254740992.0)


def lattice(salt, ix, iy):
    """Uniform [0,1) value for each integer lattice point; pure function of (salt, ix, iy)."""
    with np.errstate(over='ignore'):
        return _lattice(salt, ix, iy)


def value_noise(salt, x, y):
    """C2-smooth value noise in [-1, 1] with unit lattice spacing (quintic fade)."""
    x = np.asarray(x, float)
    y = np.asarray(y, float)
    fx, fy = np.floor(x), np.floor(y)
    tx, ty = x - fx, y - fy
    ix, iy = fx.astype(np.int64), fy.astype(np.int64)
    u = tx * tx * tx * (tx * (tx * 6 - 15) + 10)
    v = ty * ty * ty * (ty * (ty * 6 - 15) + 10)
    with np.errstate(over='ignore'):
        a = _lattice(salt, ix, iy)
        b = _lattice(salt, ix + 1, iy)
        c = _lattice(salt, ix, iy + 1)
        d = _lattice(salt, ix + 1, iy + 1)
    return 2 * (a + (b - a) * u + (c - a) * v + (a - b - c + d) * u * v) - 1
