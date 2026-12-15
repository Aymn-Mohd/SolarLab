"""Ray/OBB slab interval in local coordinates, with caller-specific parallel tolerance."""
import numpy as np

def obb_interval(center_minus_origin, direction, half_extent, epsilon=1e-10):
    v = np.where(np.abs(direction) < epsilon, epsilon, direction)
    lo = (center_minus_origin - half_extent) / v
    hi = (center_minus_origin + half_extent) / v
    return np.minimum(lo, hi).max(axis=-1), np.maximum(lo, hi).min(axis=-1)
