"""Unit tests for maps/lidar_dust.py (Section 5.3 and Section 8)."""
from __future__ import annotations

import numpy as np

from maps.lidar_dust import apply_lidar_dust, apply_lidar_dust_structured, dropout_probability

VELO_DTYPE = np.dtype([
    ("x", "<f4"), ("y", "<f4"), ("z", "<f4"),
    ("intensity", "<f4"), ("time", "<f4"), ("ring", "<u2"), ("pad", "<u2"),
])


def test_aod_005_is_identity() -> None:
    rng = np.random.default_rng(0)
    pts = rng.uniform(1.0, 40.0, size=(5000, 3))
    out, stats = apply_lidar_dust(pts, aod=0.05, rng=np.random.default_rng(1))
    assert np.array_equal(out, pts), "AOD 0.05 must produce bit-identical output"
    assert stats["n_dropped"] == 0.0
    assert stats["n_backscatter"] == 0.0


def test_dropout_rises_with_range_and_aod() -> None:
    # Monotonic in range at fixed AOD
    p_near = dropout_probability(np.array([5.0]), aod=0.45)[0]
    p_mid = dropout_probability(np.array([20.0]), aod=0.45)[0]
    p_far = dropout_probability(np.array([50.0]), aod=0.45)[0]
    assert 0.0 < p_near < p_mid < p_far < 1.0

    # Monotonic in AOD at fixed range
    p_005 = dropout_probability(np.array([25.0]), aod=0.05)[0]
    p_045 = dropout_probability(np.array([25.0]), aod=0.45)[0]
    p_100 = dropout_probability(np.array([25.0]), aod=1.00)[0]
    assert p_005 == 0.0 < p_045 < p_100 < 1.0

    # Monte Carlo check on point clouds at AOD 0.05, 0.45, 1.00
    pts_near = np.column_stack([np.full(100000, 5.0), np.zeros(100000), np.zeros(100000)])
    pts_far = np.column_stack([np.full(100000, 35.0), np.zeros(100000), np.zeros(100000)])
    _, st_near_045 = apply_lidar_dust(pts_near, aod=0.45, rng=np.random.default_rng(10))
    _, st_far_045 = apply_lidar_dust(pts_far, aod=0.45, rng=np.random.default_rng(11))
    _, st_far_100 = apply_lidar_dust(pts_far, aod=1.00, rng=np.random.default_rng(12))
    assert st_near_045["dropout_frac"] < st_far_045["dropout_frac"] < st_far_100["dropout_frac"]
    assert st_far_100["n_backscatter"] > st_far_045["n_backscatter"] > 0


def test_backscatter_ranges_within_bounds() -> None:
    pts = np.column_stack([np.full(5000, 20.0), np.zeros(5000), np.zeros(5000)])
    out, stats = apply_lidar_dust(pts, aod=1.00, rng=np.random.default_rng(42))
    assert stats["n_backscatter"] > 0
    bs_pts = out[int(stats["n_kept"]):]
    bs_ranges = np.linalg.norm(bs_pts, axis=1)
    assert np.all((bs_ranges >= 0.5) & (bs_ranges <= 20.0 + 1e-6))


def test_structured_velodyne_array() -> None:
    scan = np.zeros(4000, dtype=VELO_DTYPE)
    scan["x"] = np.linspace(2.0, 40.0, 4000, dtype=np.float32)
    scan["ring"] = np.arange(4000, dtype=np.uint16) % 32
    out0, st0 = apply_lidar_dust_structured(scan, aod=0.05, rng=np.random.default_rng(0))
    assert np.array_equal(out0, scan) and st0["n_dropped"] == 0
    out1, st1 = apply_lidar_dust_structured(scan, aod=1.00, rng=np.random.default_rng(0))
    assert out1.dtype == VELO_DTYPE
    assert st1["n_dropped"] > 0 and st1["n_backscatter"] > 0


if __name__ == "__main__":
    test_aod_005_is_identity()
    test_dropout_rises_with_range_and_aod()
    test_backscatter_ranges_within_bounds()
    test_structured_velodyne_array()
    print("ALL_LIDAR_DUST_TESTS_PASS")
