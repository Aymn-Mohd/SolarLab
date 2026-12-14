# v8/farm: seeded farm generator and tile cache (SolarLab v0.8-dev §2)

This is CPU-only Python (numpy). It has no Isaac, GPU or ROS dependency and does not change v7 or any shared interface.
Owner: Opus 5.5. This directory and `data/v8/farm/` are the file boundary.

```python
from v8.farm import Farm, TileCache
farm = Farm(dict(seed=100, rows=5, columns=12, pitch=6.0, terrain='flat'))   # or terrain='rolling'
farm.height(x, y)        # float, collision height (m)
farm.normal(x, y)        # (nx, ny, nz) unit normal
farm.catalogue           # JSON-ready list of dicts
cache = TileCache(farm, tile_m=8., radius_m=10.)
new = cache.update(x, y, vx, vy)   # catalogue dicts loaded by THIS call
cache.resident           # set of (ix, iy) tile keys
cache.objects            # {id: dict} every resident object
```

## Frames and conventions

- ENU metres: X east, Y north, Z up. Angles are in degrees. Flat ground is z = 0.
- Panel `size = [width, length, thickness]` in local axes. `tilt_deg` rotates about local +X, so the +Y edge rises and the face points −Y (south). Then `yaw_deg` rotates about world +Z. This is the same as `RotateXYZ(tilt, 0, yaw)` in v6/render.py.
- Default panel centre: `x = (j+.5)*1.154 - .01`, `y = i*pitch`, `z = ground(low edge) + 0.6 + 2.278*sin(25°)/2`. On flat ground this is 1.081362 m. It equals `data/v8/reference/layout.json` to 1e-6 (tested). Jitter is off by default.
- Catalogue entry, every kind: `id, kind, center[x,y,z], size[sx,sy,sz], yaw_deg, tilt_deg`. Panels also carry `row, column, block, row_id, string, supports[2], min_clearance_m`. Other objects (anything that is not a panel) are ground-anchored boxes: the bottom sits on the terrain at the object's centre.
- IDs: one block gives `r000_p000`. Several blocks give `b00_r000_p000`. Other IDs: `lm_r000` (row-end landmark), `cb_r000` (combiner), `inv_b00`, `rd_000`, `fn_0000`, `veg_<cx>_<cy>_<k>`, `rk_...`. Corridors are `c000` and live in `farm.corridors`, not the catalogue.

## Terrain (`terrain=` and `terrain_params=`)

| mode | height |
|---|---|
| `flat` | exactly 0. This is the original mode, preserved. |
| `twin` | the `twin/terrain.py` formula (`grade, cross, rollHeight, rough, rut, terrainSeed`). Parity is tested to 1e-12. |
| `rolling` | the twin controls (default 0) + broad rises (`broad_m`=0.45, `broad_wavelength_m`=48, `broad_octaves`=2) + ridges (`ridge_m`=0.08, `ridge_wavelength_m`=9) |

- Height is a pure function of world (x, y): C2 value noise from hashed lattice points keyed by `terrainSeed` (default: site seed). Because of this, adjacent tiles share identical boundary samples (`Terrain.grid` snaps to world multiples of the step).
- Normals are central differences of the same height.
- `farm.texture(x,y)` is visual-only microtexture (`microtexture_m`). It is never added to the collision height.
- Limits match the Studio slider ranges. Values outside them raise `ValueError`.
- Known limit: `rut` follows world Y bands of `pitch`, as it does in the twin. It does not follow rotated blocks.

## Layout config (all optional; defaults in `layout.DEFAULTS`)

- Module and table: `width 1.134, length 2.278, thickness .03, tilt_deg 25, gap .02, low_edge .6`.
- Block shape: `rows, columns, pitch, origin, yaw_deg, column_gap_every, column_gap_m, string_size, headland_m`.
- `blocks=[{...}, ...]` gives several segmented blocks. Each block can override the block keys. Block yaw is limited to ±20°. Panels stay rigid; curves are applied to roads (`road.curve_m`) and through block yaw/offset. Panels are never bent.
- `jitter=dict(position_m, yaw_deg, tilt_deg)`: per-panel jitter drawn from `stream(seed,'jitter',panel_id)`. Limits are 0.05 m, 2°, 2°.
- `features`: `markers, combiners, inverters, roads, fence` (bool), `vegetation_per_100m2, rocks_per_100m2`. All are off by default, so the default catalogue contains only the 60 panels.
- `rover`: `width_m .55, length_m .70, margin_m .2, turn_width_m 1.5, max_slope_deg 12`.
- `limits`: clearance, support lengths, pitch range, jitter limits.
- `on_reject='raise'` (default) raises `FarmError`. Any other value records the problem in `farm.rejected` and continues.

## Validation

The generator rejects:

- oriented-footprint overlap between any structured objects (SAT test, spatial hash)
- buried tables: underside clearance below 0.3 m on a 3×3 grid over each module
- support posts outside 0.3–3.0 m
- corridor clear width below rover width + 2×margin
- corridor slope above `max_slope_deg`
- a headland narrower than the turn width, after subtracting the combiner footprint

Scatter (vegetation and rocks) is sampled per 10 m world cell, keyed by seed, layer and cell. A candidate is dropped (and counted in `farm.stats`) if it overlaps a structure. Rocks are also dropped inside the rover operating area. Vegetation is `collision='none'`.

## Random streams and stability

`rng.stream(seed, layer, *key)` is a PCG64 generator seeded by `sha256('solarlab-v8/seed/layer/key')`. The layers used are terrain, jitter and the scatter layers. None of them read weather or cloud state. As a result:

- Changing cloud cover cannot move geometry, sensor-noise seeds or row IDs.
- Adding rows leaves every existing panel dict bit-identical (tested).
- Seeds 0–4 raise `ValueError`.

## TileCache

- **Ownership:** each object belongs to exactly one tile, the one holding its centre. A straddling object is therefore instantiated once.
- **Required tiles:** the tiles within `radius_m + pad` of the pose, where `pad` is the largest footprint half-diagonal. Also included are the contact patch (`contact_m`) and an optional shadow-caster sweep (`shadow_offset=(dx,dy)` in metres, pointing toward the sun).
- **Prefetch:** looks ahead along the velocity by `speed*prefetch_s + speed²/(2*brake_mps2)`.
- **Unload:** a tile is unloaded only when it is outside required ∪ prefetch and farther than `radius+pad+hysteresis_m` (default tile/2).
- **Load barrier:** `update()` is synchronous. When it returns, all required tiles are resident. There is no background thread and no clock.
- **Prefetch budget:** `max_prefetch_tiles` defers only prefetch, never required tiles. Deferrals are logged per step as `prefetch_deferred`.
- **Missed tiles:** a required tile that is missing is recorded in `cache.misses`. With `strict=True` it also raises.
- **Persistent objects:** `persistent_kinds=('landmark',...)` keeps distant landmarks resident from step 1. Report this as an explicit profile label when it is used.
- **Diagnostics:** `cache.log` holds per-step residency (JSON). `cache.check()` verifies the invariant. `visible()` vs `reference()` compares streamed and full-catalogue footprint queries.

## Site state

`SiteLedger(farm)` holds soiling, Wh, cleanings, faults and temperature per panel ID, independent of residency. Its soiling and Wh arithmetic is a test placeholder. The real energy and soiling models should write their state here, never into tile objects.

## CLI and outputs

```bash
python3 -m v8.farm.cli generate --config v8/farm/configs/site.json --out data/v8/farm/site-101
bash v3/launch v8-farm-bench-<tag> python3 -m v8.farm.cli bench --out data/v8/farm/bench-<tag>
python3 -m pytest -q -p no:cacheprovider v8/farm/tests
```

`generate` writes:

- `catalogue.json`
- `corridors.json`
- `route.json` (serpentine; same first corridor as the v8 reference route)
- `index.json` (rows, strings, landmarks, corridors)
- `heightfield_1m.npz`
- `residency.jsonl`
- `manifest.json` (config, seed, units, frame, terrain, counts, rejections, catalogue sha256, git revision, timings, maxrss)

## Not done here (integration owned by Astra)

- USD/Isaac instancing, Studio import, and colliders from `height()`
- physics contact
- rendering, sensor deadlines in simulated time
- frame-time and VRAM measurements

Residency timings here cover CPU bookkeeping only.

The v0.7-style jitter (0.01 m, 0.2°) together with the 0.02 m module gap can make neighbouring modules overlap. With these streams, seed 101 rejects `r003_p001`. `configs/site.json` therefore uses 0.004 m and 0.1°.
