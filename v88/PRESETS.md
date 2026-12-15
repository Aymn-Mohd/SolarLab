# SolarLab v0.8.8 park presets

These are four deterministic park layouts with hourly physics-based PV for the renderer. They run on CPU only and need no network. The code lives in `v88/layout.py` (geometry, fixtures, rules, CLI) and `v88/power.py` (sun, shading, strings, inverter, crop light). Parameters are in `v88/configs/{dubai,tracker,europe,agrisolar}.json`, and the tests are in `v88/test_layout.py`.

## Interface

```
.cpu/bin/python -m v88.layout --preset dubai|tracker|europe|agrisolar --seed 100 \
    [--stage seedling|mid|mature|harvested] --out OUTDIR          # -> OUTDIR/layout.json (default stage mature)
.cpu/bin/python -m pytest -q v88/test_layout.py                  # 20 tests, ~40 s
```

Only development seeds 100–109 are accepted. Seeds 0–4 are rejected. The output is canonical JSON: keys are sorted and separators are compact. Identical arguments give byte-identical files, which was checked in a separate process.

Top-level keys:

| key | content |
|---|---|
| `preset`, `seed`, `stage` | CLI arguments (stage changes crops only; non-agrisolar presets record it) |
| `terrain` | `flat` or `rolling`, identical to `Farm(farm_config).terrain.mode` |
| `farm_config` | a valid `v8.farm.Farm(config)`. Its terrain `height/normal/texture` are exactly the ones used for every z here. For `dubai`, `Farm(farm_config).panels()` equals the catalogue panels. For the other presets, use Farm only for the terrain; the catalogue is authoritative for objects. |
| `catalogue` | v8.farm list of dicts `id kind center size tilt_deg yaw_deg`; panels add `row column row_id string block supports` (v8 support dicts `edge xy ground_z top_z length` + `section_m`); europe/agrisolar panels add `tier`, tracker panels `tracking: true` |
| `route` | `[x, y, z]` ground points (≤1 m spacing, z = terrain). The first leg is a straight, unobstructed drive of ≥10 m (10.5–11.2 m) on the access road from just inside the gate; the route then serpentines through the row corridors or lanes |
| `power` | 24 records, hours 0–23 local standard time at HH:00: `hour time dc_w ac_w crop_light panel_poses` plus `row_dc_w poa_mean_w_m2 shaded_cell_fraction clipped ghi/dni/dhi temp_air sun_elevation/azimuth` |
| `bounds` | `[xmin, ymin, xmax, ymax]` over every footprint (fence included) |
| `meta` | site, date, counts, kWp, GCR, corridors, beds, daily energy, crop-light daily totals, annual sanity, checks, limitations |

`panel_poses` maps each panel id to `[x, y, z, yaw_deg, tilt_deg]` for every hour on the tracker. It is `{}` for the fixed presets. The catalogue holds the noon (hour 12) pose. `crop_light` maps each crop row id to `ground_w_m2 open_w_m2 fraction beam_unshaded` on agrisolar. It is `{}` elsewhere and at night.

Conventions are the same as `v8/farm/layout.py`: ENU metres (X east, Y north, Z up). Box size is `[width, length, thickness]`, rotated by tilt about local +X and then by yaw about +Z, so yaw 0 faces south. Tracker yaw is +90 (facing east) or −90 (facing west), with tilt = |rotation|. The `road` kind (dirt track, `collision: surface`) is intended for the ground mesh mask. `lane` (agrisolar machinery lanes) is also a surface.

## Presets (seed 100, mature)

| preset | site, date | geometry | modules / DC / AC | GCR | extent m | clear-sky day DC / AC kWh |
|---|---|---|---|---|---|---|
| dubai | Dubai 25.2 N, 55.3 E, 2027-03-20 | unmodified v8 baseline: 5 rows × 12 portrait, 2.278 × 1.134 m, tilt 25° S, low edge 0.60 m, pitch 6 m, flat | 60 / 33.0 kWp / 27.5 kW | 0.38 | 32.8 × 38.1 | 201.4 / 193.2 |
| tracker | Dubai, 2027-03-20 | horizontal N-S single-axis, 1P portrait, 5 rows × 16 modules (+0.5 m drive gap), pitch 6.5 m, hub 1.5 m, ±60°, backtracking, flat | 80 / 44.0 / 36.7 | 0.35 | 39.8 × 37.5 | 319.2 / 306.5 |
| europe | Freiburg 47.99 N, 7.85 E, 2027-03-20 | fixed 2P (two portrait modules up-slope), 3 tables × 12 columns, tilt 20° S, low edge 0.8 m, pitch 9.5 m, rolling ground (v8 `rolling`, grade 1, cross 0.5) | 72 / 39.6 / 34.4 | 0.48 | 32.8 × 32.5 | 231.0 / 221.6 |
| agrisolar | Lake Constance 47.85 N, 9.18 E, 2027-06-21 | elevated 2P, 3 tables × 15 columns, 4.5 m clear height, tilt 20° S, pitch 13 m, posts every 4 columns, flat | 90 / 49.5 / 43.0 | 0.35 | 38.2 × 38.4 | 371.6 / 356.2 |

The module is a generic 550 W class, 2.278 × 1.134 × 0.030 m, about 21 % efficient, γ = −0.35 %/K. The DC/AC ratio is 1.2 in Dubai and 1.15 in Europe. Each park has one central PVWatts inverter.

### Fixtures and rules (every park)

- **Fixtures in every park:**
  - Perimeter fence: 1.8 m segments of 3 m or less.
  - Open `gate` on the south (local) edge.
  - Dirt access `road` (3.5 m) along the west (local) edge.
  - One `combiner` per row at the row end.
  - `cable_tray` run along the far headland to the `inverter` cabinet (2.0 × 1.2 × 2.2 m).
  - The tracker also has a `tracker_drive` per row.
- **Agrisolar only:**
  - Machinery `lane`s (3.5 m) between tables, plus a 3 m east headland lane.
  - Seeded crop beds under and between the tables, kept 0.75 m clear of the posts.
  - `irrigation`: one drip line per crop row, a header pipe per bed, and a `valve_box` per table.
  - VSP `trellis` posts in the vine rows.
- **Checks** (`validate()`, run inside `build()`; any violation raises `LayoutError`):
  - Oriented-box (SAT) footprint tests check for overlapping panels.
  - Solid fixtures must keep at least 0.2 m between each other. Abutting fence, gate and tray sections are exempt.
  - Panels must not overlap solids unless there is 0.3 m vertical clearance.
  - Roads and lanes must be free of solids, supports and panels lower than 2.5 m.
  - Crops must not sit on solids, roads, lanes or supports, or under panels lower than 2.5 m.
  - The swept rover corridor along the route (0.55 m + 2 × 0.2 m) must be free of solids, supports, crops and panels lower than 1.2 m. Tracker panels are tested at stow, which is their largest footprint.
  - The first straight leg must be at least 10 m.
  - Support lengths must be within limits.
  - The panel underside must clear the terrain by at least 0.3 m on a 3 × 3 grid.
  - All 14 generated layouts have 0 violations, and the agrisolar layouts dropped 0 crops.

### Agrisolar crops and stages

- **Crops and spacing:** lettuce (*Lactuca sativa*, rows 0.45 m apart, plants every 0.30 m, 4 % seeded gaps), wheat (*Triticum aestivum*, drills 0.20 m apart, 1.9 m strip segments) and vine (*Vitis vinifera*, one row per bed, plants every 1.2 m, trellis post every 5 plants).
- **Beds:** each bed gets one species from a seeded permutation, so all three species are always present.
- **Seeded variation:** plant positions, jitter, size and gaps are seeded per (seed, bed, row). They do not depend on the stage, so the crop ids are identical across the four stages.
- **Stage sizes (height, m):**

  | crop | seedling | mid | mature | harvested |
  |---|---|---|---|---|
  | lettuce | 0.05 | 0.12 | 0.20 | 0.03 (residue, `residue: true`) |
  | wheat | 0.10 | 0.45 | 0.85 | 0.15 (stubble, `residue: true`) |
  | vine | 0.9 | 1.6 | 2.0 (`fruit: true`) | 2.0 (post-harvest canopy) |

- **Caveat:** these are typical agronomic magnitudes, not site-calibrated values.
- **Seed 100 vs 101:** the two seeds happen to produce the same bed species order, and differ in plant positions, sizes and gaps (873 vs 877 plants).

## Physics

- **Sun and sky:** pvlib solar position. Ineichen–Perez clear sky with Linke turbidity climatology, then Perez transposition for each panel orientation. Physical IAM on the beam. Ambient temperature is a daily cosine (configured mean and amplitude). Cell temperature uses SAPM open-rack.
- **Beam shading:** for each 12 × 6 cell grid, a ray–oriented-box slab test runs against every other panel (at its hourly pose) and every solid fixture. This is the `v8/pv.py shade` test, vectorised. The test `test_vectorised_shade_matches_v8` checks that it gives the same result. When the sun is behind the module plane, the panel counts as fully beam-blocked, as in v8.
- **Strings:** one string per row (fixed and tracker) or per tier (2P). The `v8/pv.py string` piecewise I-V with three bypass substrings and series modules gives the MPP. It is scaled by 550 W × G_max/1000 × (1 + γ(Tc − 25)) and fed the per-cell irradiance relative to G_max.
- **Inverter:** `pvlib.inverter.pvwatts` with η_nom 0.96. AC is clipped at the AC rating.
- **Tracker:** `pvlib.tracking.singleaxis` with axis azimuth 180°, max 60°, backtracking at GCR = 2.278/6.5, and stow flat at night. `test_tracker_follows_sun_and_backtracks` confirms there is zero panel-on-panel beam shading in every daylight hour. The westmost row still gets fence shade near sunset, and the model keeps that.
- **Crop light:** horizontal irradiance at canopy-top height, sampled every 1 m along each crop row: DNI·sin(elev)·(unshaded) + DHI·SVF. Both factors come from the same ray test against panels and posts. SVF is cosine-weighted over a 192-direction hemisphere. On seed 100 mature, the daily fraction of open-field light ranges from 0.29 (lettuce row under the high edge) to 0.96 (between-table rows). No yield model is applied or claimed.
- **Dubai annual sanity:** stored in `meta.annual_sanity` of the dubai and tracker layouts. It uses the cached PVGIS 5.3 TMY 2005–2023 offline and unshaded POA, which is consistent with backtracking. Fixed 25° S gives 1999 kWh/kWp AC; the tracker gives 2314 kWh/kWp AC. Tracker/fixed = **1.158**, inside the accepted 1.10–1.40 band.

## Outputs (generated on the ZBOX, `data/` is git-ignored)

`data/v88/layout/{preset}-{seed}-{stage}/layout.json` holds 14 layouts:
- dubai, tracker and europe at the `mature` stage for seeds 100 and 101;
- agrisolar at `seedling`, `mid`, `mature` and `harvested` for seeds 100 and 101.

Checksums are in `data/v88/layout/SHA256SUMS`. The durable run was `bash v3/launch v88-layout-gen-4fc7c2a …`, with its log in `runs/v3/v88-layout-gen-4fc7c2a.log` and exit code 0.

## Limitations

- **Weather:** one clear-sky day per preset; no clouds, soiling, availability or DC wiring loss.
- **Shading:** diffuse irradiance is not masked by neighbouring rows for the modules. Torque tubes and module frames are not modelled as occluders. Crops do not shade each other.
- **Generic parameters:** the module, string I-V and inverter are generic, not datasheet-fitted. There is a single central inverter.
- **Tracker poses:** the slope-aware backtracking correction is not applied (the tracker park is flat).
- **Compactness:** the tracker park sits close to the 40 m limit (39.8 m), because the fence margin is 1.8 m.
- **Crops:** sizes and spacings are indicative only. Crop light is a light metric, not a yield or growth claim.

## Citations

- Marion, B. & Dobos, A. (2013) *Rotation Angle for the Optimum Tracking of One-Axis Trackers*, NREL/TP-6A20-58891.
- Lorenzo, E., Narvarte, L. & Muñoz, J. (2011) Tracking and back-tracking, *Prog. Photovolt.* 19:747–753.
- Anderson, K. & Mikofski, M. (2020) *Slope-Aware Backtracking for Single-Axis Trackers*, NREL/TP-5K00-76626.
- Ineichen, P. & Perez, R. (2002) A new airmass independent formulation for the Linke turbidity coefficient, *Solar Energy* 73(3):151–157.
- Perez, R. et al. (1990) Modeling daylight availability and irradiance components from direct and global irradiance, *Solar Energy* 44(5):271–289.
- King, D., Boyson, W. & Kratochvil, J. (2004) *Photovoltaic Array Performance Model*, SAND2004-3535 (SAPM temperature).
- Dobos, A. (2014) *PVWatts Version 5 Manual*, NREL/TP-6A20-62641 (inverter model).
- Holmgren, W., Hansen, C. & Mikofski, M. (2018) pvlib python, *JOSS* 3(29):884.
- DIN SPEC 91434:2021 *Agri-photovoltaic systems – Requirements for primary agricultural use* (category I: overhead systems with clear height above 2.1 m).
- Trommsdorff, M. et al. (2021) Combining food and energy production: design of an agrivoltaic system applied in arable and vegetable farming in Germany, *Renew. Sustain. Energy Rev.* 140:110694 (elevated about 5 m clear-height reference).
- Weselek, A. et al. (2019) Agrophotovoltaic systems: applications, challenges, and opportunities. A review, *Agron. Sustain. Dev.* 39:35.
- PVGIS 5.3 (European Commission JRC), TMY 2005–2023 for Dubai, cached by `v8/energy/weather.py`.
