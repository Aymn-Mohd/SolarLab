from copy import deepcopy
import numpy as np
import pandas as pd
import pytest
from sim import DEFAULT, run, validate, streams, layout, metrics


@pytest.fixture
def c():
    cfg = deepcopy(DEFAULT)
    cfg["sim"]["days"] = 10
    cfg["weather"]["rain_days_per_year"] = 0
    return cfg


def test_config(c):
    c["farm"]["bad_key"] = 1
    with pytest.raises(ValueError):
        validate(c)


def test_layout(c):
    panels, d, m = layout(c, streams(100)[0])
    assert len(panels) == 72 and "r005_p011" in panels
    assert d == layout(c, streams(100)[0])[1] != layout(c, streams(101)[0])[1]
    assert m["route_m"] == pytest.approx(5 * (12 * 1.134 + 11 * 0.02 + 4) + 4 * 6)
    assert m["e_total_wh"] == pytest.approx(m["route_m"] / 0.4 * 85 / 3600)


def test_robot(c):
    c["rover"].update(width_m=5, battery_wh=1)
    m = run(c, 100)[0]["mission"]
    assert not m["fit"] and m["battery_frac_used"] > 1
    c["farm"]["row_pitch_m"] = 1
    with pytest.raises(ValueError):
        run(c, 100)


def test_streams(c):
    x, _ = run(c, 100)
    c["measurement"]["power_noise_rel"] = 0.1
    y, _ = run(c, 100)
    assert x["sr"] == y["sr"] and x["estimate"] != y["estimate"]
    assert not y["metrics"]["passed"]


def test_wash(c):
    c["soiling"].update(
        farm_dust_events=[dict(day=2, rows=[0, 1], add_loss=0.12)],
        manual_wash_dates=["2027-01-05"],
    )
    x, _ = run(c, 100)
    assert x["sr"][2][1] < 0.89 and x["sr"][2][0] == 1 and x["sr"][4][1] == 1


def test_parquet(c, tmp_path):
    x, _ = run(c, 100, tmp_path)
    h = pd.read_parquet(tmp_path / "hourly.parquet")
    d = pd.read_parquet(tmp_path / "daily.parquet")
    assert len(h) == 1440 and len(d) == 60
    assert np.allclose(h.p_dc_soiled_w, h.sr_true * h.p_dc_clean_w)
    assert sum(x["lost"]) == pytest.approx(
        (h.p_dc_clean_w - h.p_dc_soiled_w).sum() / 1000
    )


def test_zero(c):
    c["soiling"]["base_rate_per_day"] = 0
    c["measurement"]["power_noise_rel"] = 0
    x, _ = run(c, 100)
    assert x["metrics"]["mae"] == 0 and x["net"][-1] == 0
    assert not metrics([], 0)["passed"]


def test_single_row(c):
    c["farm"]["rows"] = 1
    x, _ = run(c, 100)
    assert x["mission"]["route_m"] == 0 and x["metrics"]["samples"] == 0


def test_policy(c):
    c["soiling"]["base_rate_per_day"] = 0.02
    x, _ = run(c, 100)
    assert (
        x["gross"] > 0
        and x["cost"] > 0
        and x["net"][-1] == pytest.approx(x["gross"] - x["cost"])
    )
    assert max(map(len, x["actions"])) <= 2 and not x["actions"][-1]
