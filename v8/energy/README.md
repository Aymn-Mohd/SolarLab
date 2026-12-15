# v8/energy — v0.8.4 site weather replay, string mismatch and shade-vs-dust study (optional, CPU)

Status: private v0.8-dev extension. Optional and opt-in. It does not replace the Studio fast reference
(`solar/core.py`, `studio/`), `v8/pv.py`, or any v0.7/v0.8 benchmark input, and it does not modify them. CPU only,
single thread, dev seeds 100–109 only (seeds outside that range raise). It never touches seeds 0–4, never writes a
MAIN preregistration, and never uploads anything.

Owned paths: `v8/energy/` (code, tests), `data/v8energy/` (cache, offline CSVs, results, provenance),
`runs/v3/v84-*` (launcher logs).

## Install and run (ZBOX checkout root)

The project CPU venv already has everything this package needs: Python 3.12, pvlib 0.16.1, numpy 2.3.5,
pandas 2.2.3, scipy, h5py (for pvlib Linke turbidity), requests and pytest. Nothing new is installed.

```bash
cd /home/aymnmohd/Desktop/SolarLab-72h/SolarLab
export PYTHONPATH=$PWD OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
# tests: self-contained, no network, ~6 s
nice -n 19 .cpu/bin/python -m pytest v8/energy/tests -q -p no:cacheprovider
# weather: rebuild offline CSVs from the hash-checked cache (drop --offline to download missing files)
nice -n 19 .cpu/bin/python -m v8.energy fetch --years 2022 2023 --offline
nice -n 19 .cpu/bin/python -m v8.energy qa data/v8energy/weather/dubai_sarah3_2023.csv
# paired one-string study (day 0 + 7-day wash replay, ~7 s)
nice -n 19 .cpu/bin/python -m v8.energy paired data/v8energy/weather/dubai_sarah3_2023.csv --seed 100 \
    --out data/v8energy/results/paired-2023-seed100.json [--topology half144] [--mppt local] [--day 2023-03-18]
# annual Kimber replay with monthly reconciled waterfall (~2 min per year)
nice -n 19 .cpu/bin/python -m v8.energy annual data/v8energy/weather/dubai_sarah3_2023.csv --seed 100 \
    --out data/v8energy/results/annual-2023-seed100.json [--wash-every-days 14] [--start 2023-06-01 --end 2023-06-30]
# everything (tests, offline fetch, QA, paired, annual, provenance) as one long job:
bash v3/launch v84-energy bash v8/energy/run_v84.sh all     # log: runs/v3/v84-energy.log, exit: .exit
python -m v8.energy.provenance                               # rewrite data/v8energy/PROVENANCE.json
```

`run_v84.sh` checks `runs/usage-hold/PAUSED` before every step and stops (exit 3) if it exists.
Paired and annual runs fill PVGIS `daytime_missing` rows by default. Pass `--no-fill` to keep the raw zeros.

## Python interface

```python
from v8.energy import (load_weather, fill_gaps, run_paired, run_annual, export_json, Plant, Inverter,
                       cec_module, StringModel, mpp, dust_map, assert_no_second_cloud, subhourly)

df, meta = load_weather('data/v8energy/weather/dubai_sarah3_2023.csv')  # offline; checks CSV sha256 + schema
df, filled = fill_gaps(df, meta)                     # optional, labelled 'filled_synthetic'
res = run_paired(df, meta, seed=100)                 # dict, JSON-serialisable (schema solarlab.v8energy/1)
export_json(res, 'out.json')                         # strict JSON (NaN -> null), returns (path, sha256)
yr = run_annual(df, meta, seed=100, wash_every_days=14)

plant = Plant(cec_module(topology='half144'), modules_per_string=12, clean_strings=2,
              inverter=Inverter(mppt_mode='local'))  # or Inverter(model='pvwatts', pdc0=10000, eta=0.96)
row = plant.evaluate(hour, beam_transmission_maps, dust_transmission_maps)   # hourly ledger (W)
sm = StringModel(cec_module(), 12); c = sm.string(irradiance_maps, tc=45.0); mpp(sm.I, c.v)
```

Maps are arrays `(modules, rows, cols)` per string: full72 `12×6` cells, half144 `24×6` half-cells. Row 0 is the
top (high) edge and the last row is the lower edge. Columns `2k, 2k+1` form bypass substring `k`. Panel boxes and
casters use the `v8/farm/layout.py` convention (ENU metres, `size=[w, L, th]`, tilt about local +X then yaw about +Z),
so `study.beam_blocked(points, farm.catalogue_boxes, sun)` accepts farm catalogue entries directly.

## Result JSON (for the viewer)

`kind='paired_day'` (`results/paired-*.json`):
- `reference`: day 0, reference hour (peak POA), sun position, synthetic cloud window, blinded shadow transmission.
- `cases.<name>`: `kind` (control/cloud/shade/dust), `dust_transmission_area_mean`,
  `effective_transmission_ref_hour`, `electrical_ratio_day0` and `_ref_hour` (vs clean control),
  `bypass_hours_day0`, `shade_hours_day0`, `wash_recovery_kwh_horizon`, `waterfall_day0_wh` (stage → Wh),
  `ref_hour` (operating V/I, active bypass `[module, substring]`, per-module W `module_w`, `alt_order`),
  `low_sun_hour`, `hourly` arrays (`utc`, `dc_w`, `ac_w`, `v_op`, `bypass_substrings`, `shaded_cells`, `clipped`),
  `maps_ref_hour.beam_transmission` / `dust_transmission` (overlays, same maps that produced the watts),
  `moving_rover.transient_worst_minute`.
- `policies[]`: per case × mode (power/image/fusion): estimate, truth ratio (scoring only), clean, unnecessary,
  missed, inspection Wh, travel s, charge Wh, recovered and net kWh, row-SR error (pp).
- `geometry`, `plant`, `weather` (source, licence, hashes, filled rows), `code` (sha256 of v8/energy/*.py), `notes`.

`kind='annual'` (`results/annual-*.json`): per case (`legacy_sr`, `uniform`, `edge`, `shadow`, `shadow_uniform`)
`months.YYYY-MM` and `total` with `p0` and the stage losses (below), `ac`, `dc`, `poa_kwh_m2`, `clip_hours`,
`bypass_hours`, `shade_hours`, `robot_wh`, `net_wh`, `yield_kwh_kwp`, `pr`. `shadow_uniform.order_sensitivity_wh`
gives shade-first and soiling-first splits.

Loss waterfall, fixed order, string 0, W per hour summed to Wh. Each stage is the drop between successive cumulative
states, so the stages sum exactly to `p0 − ac` and no loss is counted twice:
`p0` (cells at 25 °C, no IAM, module-level MPP) → `iam` (beam, pvlib physical) → `temperature` (SAPM cell temp
from PVGIS T2m/WS10m) → `shade` (geometric beam blocking, module-level MPP) → `soiling` (cell transmission) →
`mismatch` (string global MPP vs sum of module MPPs) → `mppt` (window/local tracking) → `inverter` (Sandia CEC
efficiency, DC share) → `clipping` (Paco) → `ac`.

## Models and conventions

- **Weather:** PVGIS 5.3 `seriescalc` with PVGIS-SARAH3 radiation and ERA5 meteo, for Dubai 25.2 N 55.3 E (the
  `configs/farm.yaml` site). Tilt 25°, azimuth 180 (PVGIS aspect 0), DEM horizon on, POA components
  `Gb(i) Gd(i) Gr(i)`. Values are instantaneous at HH:08 UTC and are treated as hourly means (PVGIS user manual).
  QA confirms the stamp: PVGIS `H_sun` matches pvlib true elevation with a mean error of 0.27–0.36° at HH:08,
  against ~1.7° at HH:00. Historical files: `dubai_sarah3_2022.csv`, `dubai_sarah3_2023.csv`. Typical year:
  `dubai_tmy.csv`, PVGIS TMY 2005–2023 with horizontal components transposed by pvlib Perez. It is kept separate
  (`type: typical`).
- **Rainfall:** NASA POWER hourly `PRECTOTCORR` (MERRA-2, 0.5°×0.625°, UTC), fetched separately and used only for
  Kimber soiling (`pvlib.soiling.kimber`: 6 mm/day cleaning threshold, 0.0015/day, 14-day grace, 0.3 max). TMY rain
  is assembled month by month from the source years PVGIS selected.
- **No double cloud:** the weather is all-sky. `assert_no_second_cloud(meta, cloud_sigma)` raises if a Studio-style
  cloud multiplier is applied. `passing_cloud` is an explicit, labelled day-0 perturbation (beam × 0.25 for 2 h)
  used only against its matched clean control.
- **Sub-hourly:** `subhourly()` (hold/ramp) is labelled synthetic and asserts hourly-mean conservation. The rover
  is sampled every minute (geometry only, irradiance held for the hour).
- **Electrical:** CEC module LG400N2T-A5 (400 W, 72 full cells, 3 bypass diodes). `half144` is a derived half-cut
  layout with the same CEC parameters split into two parallel 72-half-cell paths; there is no datasheet for it.
  Cells use pvlib `calcparams_cec` + `bishop88` with reverse breakdown (factor 2e-3, exponent 3.28, −15 V; the
  PVMismatch −5.5 V value is available as `PVMISMATCH_BREAKDOWN`). Bypass diode: generic Shockley, Is 1e-5 A,
  n 1.2. The string has 12 modules (4.8 kWp). The plant puts the affected string on MPPT 1 and 2 clean reference
  strings on MPPT 2 (14.4 kWp DC). Inverter: CEC Fronius Primo 10.0-1 240 V (Paco 9995 W, MPPT 100–800 V),
  DC/AC 1.44, so clipping is real and reported.
- **Shade vs dust:** dust is optical transmission on all components. Geometric shade removes beam only. Matched dust
  cases share an area-mean transmission of exactly 0.90 (uniform; lower-edge 2–4 rows; one-substring patch). The
  blinded shadow is a beam-only soft shadow on the lower half, solved so its DC equals uniform dust at the reference
  hour. Washing replays only on deposited material. The tests assert zero recovery for shadows, cloud and clean
  panels.
- **Soiling enters once:** `mode='detailed'` (cell maps) or `mode='legacy_sr'` (clean cells × row SR). Passing
  both raises.
- **Policies** are synthetic observation models, not renders. Power-only uses the median measured/predicted DC over
  POA ≥ 400 h (meter 0.4 % noise, 0.3 % gain error). Image-only uses a visible-attenuation estimate at a seeded
  inspection hour (darkness counts shade too; colour cue only for dust). Fusion uses the power estimate gated by
  the dust colour cue. Clean if the estimate is below 0.95. Robot costs (85 W, 120 s inspection, 60 s travel, 50 Wh
  wash, 90 % charging) are copied from `v8/pv.py` and are uncalibrated.

## Data sources and licences (checked 2026-12-14)

| Source | Use | Terms |
|---|---|---|
| PVGIS 5.3 API, EC JRC (`re.jrc.ec.europa.eu/api/v5_3/`) | hourly POA, TMY | EC legal notice: EU-owned content CC BY 4.0 unless otherwise indicated (Decision 2011/833/EU). Credit "PVGIS © European Union". SARAH3 is derived from EUMETSAT CM SAF SARAH-3, so acknowledge CM SAF. API limit 30 calls/s; this package makes one call per file. |
| NASA POWER hourly API | rainfall | Free, no account. Cite POWER and the data reference (service, version, access date). POWER asks to be notified if the data is passed to other researchers. |
| CEC module/inverter tables (NREL SAM, bundled with pvlib 0.16.1) | module and inverter parameters | SAM library, BSD-3; 2019 snapshot. |
| pvlib-python 0.16.1 | solar position, transposition, single diode, Kimber, inverter | BSD-3 |

Raw downloads are kept byte-for-byte in `data/v8energy/cache/**` with `.provenance.json` (URL, HTTP status, bytes,
sha256, access time). `data/v8energy/PROVENANCE.json` hashes every file under `data/v8energy`. Downloaded data is not
for a public release until the redistribution notes above are handled.

## Limitations and unresolved gates

See `data/v8energy/RESULTS.md` for the measured outcomes and the gate list.
