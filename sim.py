"""CPU experiment engine. Rows, panels and dust event days are zero based."""

import json, hashlib, argparse, math
from pathlib import Path
import numpy as np
import pandas as pd
import pvlib as pv
import yaml

ROOT = Path(__file__).parent
DEFAULT = yaml.safe_load((ROOT / "configs/farm.yaml").read_text())


def validate(c: dict) -> None:
    def check(d, template):
        if set(d) != set(template):
            raise ValueError(
                "Unexpected or missing keys " + str(set(d) ^ set(template))
            )
        for k, v in template.items():
            if isinstance(v, dict):
                check(d[k], v)
            elif isinstance(v, (int, float)):
                if type(d[k]) not in (int, float) or not math.isfinite(d[k]):
                    raise ValueError(k)
                if (
                    k != "gamma_pdc"
                    and k not in ("lat", "lon", "air_c", "altitude_m")
                    and d[k] < 0
                ):
                    raise ValueError(k)

    check(c, DEFAULT)
    f, r, s, p = c["farm"], c["rover"], c["soiling"], c["policy"]
    for n in [
        f["rows"],
        f["panels_per_row"],
        c["sim"]["days"],
        p["rows_per_night"],
        s["grace_period_days"],
    ]:
        if type(n) != int or n < 1:
            raise ValueError("Counts must be positive integers")
    if (
        c["sim"]["days"] < 2
        or f["rows"] * c["sim"]["days"] > 150000
        or f["rows"] * f["panels_per_row"] > 250000
    ):
        raise ValueError("Pilot memory limit or fewer than two days")
    if (
        min(
            *[d[k] for d in (r, f) for k in ("width_m", "length_m")],
            r["battery_wh"],
            r["frame_spacing_m"],
            r["speed_mps"],
            c["pv"]["pdc0_w_per_module"],
            f["thickness_m"],
        )
        <= 0
    ):
        raise ValueError("Positive dimensions, capacity, rating and speed required")
    if not (
        0 < p["charge_efficiency"] <= 1
        and 0 <= s["initial_soiling"] <= s["max_soiling"] <= 1
        and p["threshold"] <= 1
        and 0 < c["pv"]["eta_inv_nom"] <= 1
    ):
        raise ValueError("Invalid fraction")
    if (
        f["orientation"] not in ("portrait", "landscape")
        or f["tilt_deg"] > 90
        or f["azimuth_deg"] != 180
    ):
        raise ValueError("MVP requires south facing rows and tilt 0–90")
    for e in s["farm_dust_events"]:
        if (
            set(e) != {"day", "rows", "add_loss"}
            or not 0 <= e["day"] < c["sim"]["days"]
            or not 0 <= e["add_loss"] <= 1
            or not set(e["rows"]) <= set(range(f["rows"]))
        ):
            raise ValueError("Invalid dust event")


def streams(seed: int) -> list:
    return [
        np.random.Generator(np.random.PCG64(x))
        for x in np.random.SeedSequence(seed).spawn(6)
    ]


def layout(c: dict, rng) -> tuple:
    f, r = c["farm"], c["rover"]
    n, m, p = f["rows"], f["panels_per_row"], f["row_pitch_m"]
    a, b = f["length_m"], f["width_m"]
    if f["orientation"] == "landscape":
        a, b = b, a
    L = m * b + (m - 1) * f["panel_gap_m"]
    j = f["jitter"]
    gap = (
        p
        - a * math.cos(math.radians(max(0, f["tilt_deg"] - j["tilt_deg"])))
        - 2 * j["position_m"]
        - b * math.sin(math.radians(j["yaw_deg"]))
        - f["thickness_m"]
    )
    if n > 1 and gap <= 0:
        raise ValueError("Rows overlap. Increase pitch.")
    panels = {}
    for i in range(n):
        for k in range(m):
            x, y, yaw, t = rng.uniform(-1, 1, 4) * [
                j["position_m"],
                j["position_m"],
                j["yaw_deg"],
                j["tilt_deg"],
            ]
            t += f["tilt_deg"]
            panels[f"r{i:03}_p{k:03}"] = [
                round(float(v), 6)
                for v in (
                    x + b / 2 + k * (b + f["panel_gap_m"]),
                    y + i * p,
                    f["table_low_edge_m"] + a * math.sin(math.radians(t)) / 2,
                    yaw,
                    t,
                )
            ]
    digest = hashlib.sha256(json.dumps(panels, sort_keys=True).encode()).hexdigest()
    route = []
    for i in range(n - 1):
        ends = [-2, L + 2][:: 1 if i % 2 == 0 else -1]
        route.extend([[x, (i + 0.5) * p] for x in ends])
    dist = sum(math.dist(x, y) for x, y in zip(route, route[1:]))
    sec = dist / r["speed_mps"]
    drive = r["P_drive_w"] * sec / 3600
    payload = (r["P_idle_w"] + r["P_payload_w"]) * sec / 3600
    mission = dict(
        route_m=dist,
        time_s=sec,
        e_drive_wh=drive,
        e_payload_wh=payload,
        e_total_wh=drive + payload,
        battery_frac_used=(drive + payload) / r["battery_wh"],
        gap_m=gap,
        span_m=L,
        route=route,
        fit=n > 1 and gap >= r["width_m"] and r["length_m"] <= 4,
    )
    return panels, digest, mission


def metrics(err, band) -> dict:
    e = np.asarray(err) * 100
    if not e.size:
        return dict(
            samples=0, mae=None, bias=None, rmse=None, coverage=None, passed=False
        )
    return dict(
        samples=e.size,
        mae=float(abs(e).mean()),
        bias=float(e.mean()),
        rmse=float(np.mean(e**2) ** 0.5),
        coverage=float((abs(e) <= band * 100).mean()),
        passed=bool(abs(e).mean() <= 2 and (abs(e) <= band * 100).mean() >= 0.90),
    )


def dc(g, t, sr, w, gamma):
    return pv.pvsystem.pvwatts_dc(g * sr, t, w, gamma)


def run(c: dict, seed: int, out=None, band=0.01) -> tuple:
    validate(c)
    geo, soil, rain, meter, _, _ = streams(seed)
    panels, digest, mission = layout(c, geo)
    f, s, v, w, site, policy = [
        c[k] for k in ("farm", "soiling", "pv", "weather", "site", "policy")
    ]
    n, m, d = f["rows"], f["panels_per_row"], c["sim"]["days"]
    times = pd.date_range(c["sim"]["start"], periods=d * 24, freq="h", tz=site["tz"])
    days = times[::24]
    loc = pv.location.Location(site["lat"], site["lon"], site["tz"], site["altitude_m"])
    pos = loc.get_solarposition(times)
    sky = loc.get_clearsky(times, model="ineichen", solar_position=pos)
    g = pv.irradiance.get_total_irradiance(
        f["tilt_deg"], 180, pos.apparent_zenith, pos.azimuth, sky.dni, sky.ghi, sky.dhi
    ).poa_global.to_numpy()
    t = pv.temperature.sapm_cell(
        g,
        w["air_c"],
        w["wind_mps"],
        **pv.temperature.TEMPERATURE_MODEL_PARAMETERS["sapm"]["open_rack_glass_glass"],
    )
    rainmm = pd.Series(
        (rain.random(d) < w["rain_days_per_year"] / 365) * rain.uniform(8, 20, d),
        index=days,
    )
    reset = (rainmm > s["cleaning_threshold_mm"]).to_numpy() | days.isin(
        pd.DatetimeIndex(s["manual_wash_dates"], tz=site["tz"])
    )
    rates = s["base_rate_per_day"] * np.exp(s["rate_log_sigma"] * soil.normal(size=n))
    loss = np.zeros((d, n))
    for i, rate in enumerate(rates):
        loss[:, i] = pv.soiling.kimber(
            rainmm,
            s["cleaning_threshold_mm"],
            rate,
            s["grace_period_days"],
            float("inf"),
            s["manual_wash_dates"] or None,
            s["initial_soiling"],
        )
    for e in s["farm_dust_events"]:
        k = e["day"]
        stop = next((j for j in range(k, d) if reset[j]), d)
        loss[k:stop, e["rows"]] += e["add_loss"]
    loss[:, 0] = 0
    sr = 1 - np.minimum(loss, s["max_soiling"])
    truth = np.repeat(sr, 24, axis=0)
    rating = m * v["pdc0_w_per_module"]
    clean = dc(g, t, 1, rating, v["gamma_pdc"])
    dirty = dc(g[:, None], t[:, None], truth, rating, v["gamma_pdc"])
    ac = lambda a: pv.inverter.pvwatts(a, rating, v["eta_inv_nom"])
    measured = dirty * (
        1 + c["measurement"]["power_noise_rel"] * meter.normal(size=dirty.shape)
    )
    valid = (g >= 600) & (measured[:, 0] > 0)
    ratios = measured[valid] / measured[valid, :1]
    est = (
        pd.DataFrame(ratios, index=times[valid].normalize())
        .groupby(level=0)
        .mean()
        .reindex(days)
        .to_numpy()
    )
    errors = (est - sr)[:, 1:]
    errors = errors[np.isfinite(errors)]
    daily = lambda x: x.reshape(d, 24, -1).sum(axis=1) / 1000
    ce, de = daily(clean), daily(dirty)
    # End-of-day decisions affect tomorrow only. Track removed loss until natural reset.
    offset = np.zeros(n)
    net = []
    actions = []
    gross = []
    costs = []
    for k in range(d):
        if reset[k]:
            offset[:] = 0
        state = 1 - np.clip(loss[k] - offset, 0, s["max_soiling"])
        h = slice(k * 24, k * 24 + 24)
        gain = float((ac(clean[h, None] * state) - ac(dirty[h])).sum() / 1000)
        score = 1 - np.divide(
            est[k] * state, sr[k], out=np.full(n, np.nan), where=sr[k] > 0
        )
        choices = np.flatnonzero(score >= policy["threshold"])
        choices = choices[choices != 0]
        ids = (
            choices[np.argsort(-score[choices])[: policy["rows_per_night"]]]
            if k < d - 1
            else np.array([], int)
        )
        offset[ids] = loss[k, ids]
        cost = (
            len(ids)
            * policy["cleaning_wh_per_row"]
            / 1000
            / policy["charge_efficiency"]
        )
        net.append(gain - cost)
        costs.append(cost)
        gross.append(gain)
        actions.append(ids.tolist())
    result = dict(
        config=c,
        seed=seed,
        layout_hash=digest,
        mission=mission,
        metrics=metrics(errors, band),
        band_pp=100 * band,
        dates=days.strftime("%d %b %Y").tolist(),
        sr=sr.tolist(),
        estimate=pd.DataFrame(est)
        .astype(object)
        .where(np.isfinite(est), None)
        .values.tolist(),
        lost=(ce - de).sum(1).tolist(),
        rain=rainmm.tolist(),
        net=np.cumsum(net).tolist(),
        actions=actions,
        gross=sum(gross),
        cost=sum(costs),
        eligible_hours=int(valid.sum()),
    )
    if out:
        path = Path(out)
        path.mkdir(parents=True, exist_ok=True)
        for name, obj in [
            (
                "run_card",
                dict(
                    result,
                    weather="Ineichen + seeded rain, constant air and wind",
                    pvlib=pv.__version__,
                    numpy=np.__version__,
                    pandas=pd.__version__,
                ),
            ),
            ("layout", panels),
            ("mission", mission),
        ]:
            (path / (name + ".json")).write_text(
                json.dumps(obj, allow_nan=False, default=str)
            )
        flat = lambda x: np.broadcast_to(x, dirty.shape).ravel()
        pd.DataFrame(
            dict(
                time=times.repeat(n),
                row=np.tile(np.arange(n), len(times)),
                poa_wm2=flat(g[:, None]),
                t_cell_c=flat(t[:, None]),
                sr_true=flat(truth),
                p_dc_clean_w=flat(clean[:, None]),
                p_dc_soiled_w=flat(dirty),
                p_ac_soiled_w=flat(ac(dirty)),
                p_meas_w=flat(measured),
            )
        ).to_parquet(path / "hourly.parquet", index=False)
        pd.DataFrame(
            dict(
                day=days.repeat(n),
                row=np.tile(np.arange(n), d),
                sr_true=sr.ravel(),
                sr_hat=est.ravel(),
                e_clean_kwh=ce.repeat(n),
                e_soiled_kwh=de.ravel(),
                e_lost_kwh=(ce - de).ravel(),
                rain_mm=rainmm.repeat(n),
                washed=(reset[:, None] | (np.arange(n) == 0)).ravel(),
            )
        ).to_parquet(path / "daily.parquet", index=False)
    return result, errors


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--config", default="configs/farm.yaml")
    a.add_argument("--seed", type=int, default=100)
    a.add_argument("--out", default="data/energy")
    args = a.parse_args()
    res, _ = run(
        yaml.safe_load(Path(args.config).read_text()),
        args.seed,
        Path(args.out) / str(args.seed),
    )
    print(res["metrics"])
