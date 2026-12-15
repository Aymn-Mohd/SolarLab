"""Range-dependent LiDAR dust attenuation (dropout + backscatter) model for SolarLab v0.9 (Section 5.3).

Model:
  beta_l = k_l * max(0.0, aod - 0.05)
  p_drop(r) = 1 - exp(-beta_l * r)
  Backscatter false returns are generated at a rate proportional to beta_l (per surviving or incident ray),
  placed uniformly in range [0.5, r_hit] along the original ray direction.

Default k_l = 0.042 (ASSUMED: matched to the camera Beer-Lambert extinction coefficient in maps/live_slam.py;
for coarse mineral desert dust with particle radii >> wavelength, near-IR 865 nm extinction closely tracks
visible 550 nm extinction, Angstrom exponent ~ 0).
"""
from __future__ import annotations

from typing import Tuple

import numpy as np

DEFAULT_K_L: float = 0.042
DEFAULT_K_L_STATUS: str = "ASSUMED"
DEFAULT_BACKSCATTER_RATE: float = 0.50  # false return probability per unit beta_l (at beta_l=0.04 -> ~2% rays)
MIN_BACKSCATTER_RANGE_M: float = 0.50


def extinction_coeff(aod: float, k_l: float = DEFAULT_K_L) -> float:
    """Compute LiDAR dust extinction coefficient beta_l (1/m) for a given AOD."""
    if not np.isfinite(aod) or aod < 0.0:
        raise ValueError(f"Invalid AOD: {aod}")
    if not np.isfinite(k_l) or k_l < 0.0:
        raise ValueError(f"Invalid k_l: {k_l}")
    return float(k_l * max(0.0, float(aod) - 0.05))


def dropout_probability(ranges_m: np.ndarray, aod: float, k_l: float = DEFAULT_K_L) -> np.ndarray:
    """Compute range-dependent dropout probability p_drop(r) = 1 - exp(-beta_l * r)."""
    r = np.asarray(ranges_m, dtype=np.float64)
    beta_l = extinction_coeff(aod, k_l=k_l)
    if beta_l <= 0.0:
        return np.zeros_like(r, dtype=np.float64)
    return 1.0 - np.exp(-beta_l * np.maximum(0.0, r))


def apply_lidar_dust(
    xyz: np.ndarray,
    aod: float,
    rng: np.random.Generator,
    k_l: float = DEFAULT_K_L,
    backscatter_rate: float = DEFAULT_BACKSCATTER_RATE,
    min_range_m: float = MIN_BACKSCATTER_RANGE_M,
) -> Tuple[np.ndarray, dict[str, float]]:
    """Apply range-dependent dropout and backscatter returns to an (N, 3) LiDAR scan.

    At AOD <= 0.05 (beta_l == 0), returns an exact copy of xyz with zero dropout and zero backscatter.
    Returns (perturbed_xyz, stats_dict).
    """
    pts = np.asarray(xyz, dtype=np.float64)
    if pts.ndim != 2 or pts.shape[1] != 3:
        raise ValueError(f"Expected (N, 3) point cloud, got {pts.shape}")
    n_in = len(pts)
    beta_l = extinction_coeff(aod, k_l=k_l)
    if n_in == 0 or beta_l <= 0.0:
        return pts.copy(), {
            "n_in": float(n_in),
            "n_kept": float(n_in),
            "n_dropped": 0.0,
            "n_backscatter": 0.0,
            "dropout_frac": 0.0,
            "beta_l": float(beta_l),
        }

    ranges = np.linalg.norm(pts, axis=1)
    p_drop = dropout_probability(ranges, aod=aod, k_l=k_l)
    u_drop = rng.random(n_in)
    keep_mask = u_drop >= p_drop

    # Backscatter false returns along ray directions, rate proportional to beta_l, uniform in [0.5, r_hit]
    p_false = float(np.clip(backscatter_rate * beta_l, 0.0, 0.5))
    eligible = ranges > (min_range_m + 1e-3)
    false_mask = eligible & (rng.random(n_in) < p_false)
    n_false = int(false_mask.sum())

    kept_pts = pts[keep_mask]
    if n_false > 0:
        r_hit = ranges[false_mask]
        dirs = pts[false_mask] / np.maximum(r_hit[:, None], 1e-9)
        r_false = rng.uniform(min_range_m, r_hit)
        false_pts = dirs * r_false[:, None]
        out_pts = np.vstack([kept_pts, false_pts])
    else:
        out_pts = kept_pts

    stats = {
        "n_in": float(n_in),
        "n_kept": float(len(kept_pts)),
        "n_dropped": float(n_in - len(kept_pts)),
        "n_backscatter": float(n_false),
        "dropout_frac": float((n_in - len(kept_pts)) / max(1, n_in)),
        "beta_l": float(beta_l),
    }
    return out_pts, stats


def apply_lidar_dust_structured(
    scan: np.ndarray,
    aod: float,
    rng: np.random.Generator,
    k_l: float = DEFAULT_K_L,
    backscatter_rate: float = DEFAULT_BACKSCATTER_RATE,
    min_range_m: float = MIN_BACKSCATTER_RANGE_M,
) -> Tuple[np.ndarray, dict[str, float]]:
    """Apply range-dependent dropout and backscatter to a Velodyne-structured point array (VELO_DTYPE).

    Preserves ring, time, and intensity fields cleanly for FAST-LIO2 ingestion.
    """
    n_in = len(scan)
    beta_l = extinction_coeff(aod, k_l=k_l)
    if n_in == 0 or beta_l <= 0.0:
        return scan.copy(), {
            "n_in": float(n_in),
            "n_kept": float(n_in),
            "n_dropped": 0.0,
            "n_backscatter": 0.0,
            "dropout_frac": 0.0,
            "beta_l": float(beta_l),
        }

    xyz = np.column_stack([scan["x"], scan["y"], scan["z"]]).astype(np.float64)
    ranges = np.linalg.norm(xyz, axis=1)
    p_drop = dropout_probability(ranges, aod=aod, k_l=k_l)
    keep_mask = rng.random(n_in) >= p_drop
    kept = scan[keep_mask]

    p_false = float(np.clip(backscatter_rate * beta_l, 0.0, 0.5))
    eligible = ranges > (min_range_m + 1e-3)
    false_mask = eligible & (rng.random(n_in) < p_false)
    n_false = int(false_mask.sum())

    if n_false > 0:
        false_rec = scan[false_mask].copy()
        r_hit = ranges[false_mask]
        dirs = xyz[false_mask] / np.maximum(r_hit[:, None], 1e-9)
        r_false = rng.uniform(min_range_m, r_hit)
        false_xyz = (dirs * r_false[:, None]).astype(np.float32)
        false_rec["x"] = false_xyz[:, 0]
        false_rec["y"] = false_xyz[:, 1]
        false_rec["z"] = false_xyz[:, 2]
        false_rec["intensity"] = np.float32(0.15)
        out_scan = np.concatenate([kept, false_rec])
    else:
        out_scan = kept

    stats = {
        "n_in": float(n_in),
        "n_kept": float(len(kept)),
        "n_dropped": float(n_in - len(kept)),
        "n_backscatter": float(n_false),
        "dropout_frac": float((n_in - len(kept)) / max(1, n_in)),
        "beta_l": float(beta_l),
    }
    return out_scan, stats
