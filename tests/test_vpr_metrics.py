"""Unit tests for VPR empirical chance WRR and 10 m trajectory segment cluster bootstrap (Section 8)."""
from __future__ import annotations

import numpy as np

from maps.paper_eval_vpr import assign_trajectory_segments, cluster_bootstrap_wrr_diff, empirical_chance_wrr


def test_empirical_chance_uniform_4_corridors() -> None:
    cids = np.array([-1, -1, 0, 0, 1, 1, 2, 2, 3, 3], dtype=np.int32)
    ch = empirical_chance_wrr(cids)
    assert abs(ch - 75.0) < 1e-6, f"Expected 75.0%, got {ch}"


def test_empirical_chance_unequal_corridors_europe() -> None:
    # Europe: 1 short gate lane (69 frames) + 3 long corridors (1082, 1093, 1092) -> ~68.0% < 75.0%
    cids = np.concatenate([
        np.full(500, -1, dtype=np.int32),
        np.full(69, 0, dtype=np.int32),
        np.full(1082, 1, dtype=np.int32),
        np.full(1093, 2, dtype=np.int32),
        np.full(1092, 3, dtype=np.int32),
    ])
    ch = empirical_chance_wrr(cids)
    p = np.array([69, 1082, 1093, 1092], dtype=float)
    p /= p.sum()
    expected = 100.0 * (1.0 - np.sum(p ** 2))
    assert abs(ch - expected) < 1e-6
    assert 67.5 < ch < 68.5


def test_segment_bootstrap_excludes_zero_on_clear_difference() -> None:
    # 10 segments of 10 m each; method A has 10% WRR, method B has 60% WRR
    s = np.linspace(0.0, 99.5, 200)
    seg_ids = assign_trajectory_segments(s, seg_len_m=10.0)
    assert len(np.unique(seg_ids)) == 10
    q_corr = np.zeros(200, dtype=np.int32)
    pred_a = np.zeros(200, dtype=np.int32)
    pred_a[::10] = 1  # 10% wrong
    pred_b = np.zeros(200, dtype=np.int32)
    pred_b[np.arange(200) % 5 < 3] = 1  # 60% wrong
    res = cluster_bootstrap_wrr_diff(q_corr, pred_a, pred_b, seg_ids)
    assert abs(res["diff_pp"] - (-50.0)) < 1e-6
    assert res["excludes_zero"] is True
    assert res["ci_hi"] < 0.0


if __name__ == "__main__":
    test_empirical_chance_uniform_4_corridors()
    test_empirical_chance_unequal_corridors_europe()
    test_segment_bootstrap_excludes_zero_on_clear_difference()
    print("ALL_VPR_METRIC_TESTS_PASS")
