# v0.8.7 Phase A — energy and farm (exact-output optimisations)

ZBOX `aymnmohd-zbox`, start HEAD `409699d`. CPU only, `nice -n 19`, single-thread BLAS. Dev seeds 100–109 only.
Each item was committed on its own (`git commit --only`) after its checks passed. Items that failed are reverted
and were never committed. Reference: `SolarLab-v0.8.5-optimisation-review.md` (cited lines rechecked against `409699d`).

## How each item was checked

- **Farm** (`bash v87/energyfarm/verify.sh <tag> farm base-farm2`):
  - `farm_dump.py` builds 20 farms: flat, rolling and site configs; rolling 12×40 for seeds 100–109; 100×12 flat and rolling; twin terrain with jitter; full features with fence, scatter and `on_reject=record`; two road-overlap record configs; site with seed 106.
  - For each farm it records the digest, the manifest hash, the rejection list in order, corridors, route, index, tile-drive results and the SHA-256 of the full residency log.
  - It also saves 19 noise, lattice and terrain arrays.
  - `farm_cmp.py` requires exact JSON equality and `np.array_equal` on every array.
  - Also run: `pytest v8/farm/tests` and the `farm_time.py` timings (best of 5).
- **Energy** (`bash v87/energyfarm/verify.sh <tag> energy base-energy2`):
  - Five matched full runs: annual 2023 seed 100 (all five cases); paired 2023 seed 100 full72, half144 and local MPPT; annual March 2023 half144.
  - `energy_cmp.py` requires every value to be exactly equal, ignoring only `created_utc`, `code`, `runtime_s` and `command`. So "identical" means 0 numeric differences, which is 0.000000 Wh.
  - Also run: `pytest v8/energy/tests`.
  - Two baselines (`base-energy`, `base-energy2`) were compared with each other first: they are identical, so the runs are deterministic.
- Jobs run as concurrent single-thread processes. Times are each job's own `runtime_s` (energy) or best-of-5 (farm), measured on ZBOX. Other projects' tmux jobs were sometimes running, so differences of about ±0.15 s are noise.
- Outputs and logs: `data/v87/energyfarm/<tag>/`. No directory was reused.

## Farm

Times are best of 5. "rolling" is `Farm()` for rolling 100×12 with markers, combiners and inverters. "full" adds roads, fence and scatter.

| # | Item | Commit | Before | After | Status |
|---|---|---|---|---|---|
| F1 | `np.errstate` entered once per `value_noise` (not per `_mix`/`lattice` call) | `b998bee` | rolling 0.960 s, full 0.964 s, site 0.256 s | 0.715 / 0.880 / 0.232 s | identical, pytest 22 passed |
| F2 | Batched panel terrain heights (one `height_array` per block) | `febe1a8` | 0.715 / 0.880 / 0.232 s | 0.210 / 0.388 / 0.081 s | identical, 22 passed |
| F3 | Road overlap check via the spatial grid (catalogue order kept) | `a479e6b` | full 0.388 s | full 0.273 s (rolling 0.181 s) | identical, including the order of road rejections; 22 passed |
| F4 | `Farm.digest` cached (keyed on catalogue identity and length) | `5912d73` | 10 repeat reads 72 ms | ~0 ms | identical, 22 passed |
| F5 | `TileCache.log` bounded (deque, default 10 000; `None` = unbounded) + `totals` | `7a0b027` | unbounded list | bounded; `cli.generate` keeps the full `residency.jsonl` | identical; `log_check.py`: totals = full-log aggregates, bounded log = tail; 22 passed |
| — | Verification harness | `7d86cb8` | | | |

Final farm (`final-farm` at `424827c`): identical. rolling 0.960 → 0.185 s (5.2×), full 0.964 → 0.272 s (3.5×), site 0.256 → 0.070 s (3.7×).

## Energy

Times are `runtime_s` in seconds. Columns: annual = 2023 seed 100, five cases; paired = full72; h144 = paired half144; local = paired local MPPT; Mar h144 = annual March half144.

| # | Item | Commit | annual | paired | h144 | local | Mar h144 | Status |
|---|---|---|---|---|---|---|---|---|
| base | v0.8.5 code (`base-energy2`) | `409699d` | 56.78 | 5.24 | 8.08 | 5.58 | 8.85 | |
| E1 | Energy dedup: bytes-key `unique_rows` instead of `np.unique(axis=0)`, single-sort substring key, precomputed bypass clamp | `45e00c8` | 56.78 → 29.39 | 5.24 → 3.19 | 8.08 → 4.42 | 5.58 → 3.48 | 8.85 → 4.51 | identical (0.000000 Wh); `ur_test.py` 3000/3000 |
| E2 | Per-hour invariants shared across cases (`Plant._invariants`); caster beam once per hour (annual); row beam once per hour (paired) | `a56cba6` | 29.39 → 21.43 | 3.19 → 1.96 | 4.42 → 2.76 | 3.48 → 2.12 | 4.51 → 3.39 | identical |
| E3 | Reused string/module MPP: p4 and `module_w` from the `string()` module curves | `2b5977e` | 21.43 → 16.14 | 1.96 → 1.36 | 2.76 → 1.78 | 2.12 → 1.51 | 3.39 → 2.50 | identical |
| E4 | Removed duplicated `mpp` (`operating_point`; no windowed search in local mode) | `56e228f` | 16.14 → 16.04 | 1.36 → 1.34 | 1.78 → 1.78 | 1.51 → 1.48 | 2.50 → 2.46 | identical |
| E5 | Column-wise `hours_for`, IAM once per hour, vectorised `sapm_cell` (`Plant.prepare`) | `0a79790` | 16.04 → 13.83 | 1.34 → 1.21 | 1.78 → 1.63 | 1.48 → 1.33 | 2.46 → 2.24 | identical; see note 1 |
| E6 | Direct Sandia in `Inverter.ac` | `8e1c181` | 13.83 → 13.82 | 1.21 → 1.19 | 1.63 → 1.62 | 1.33 → 1.31 | 2.24 → 2.24 | identical; `sandia_test.py` 0/200 003 mismatches |
| E7 | Skip washed re-runs of non-dust paired cases | `a14f167` | 13.82 (n/a) | 1.19 → 0.93 | 1.62 → 1.27 | 1.31 → 1.02 | 2.24 → 2.19 | identical |
| E8 | Slim `blind_x`: `Plant.dc` (string + MPPT), 40 steps kept, so blind_x is bit-exact (0 ≤ 1e-6) | `f0e59ec` | within noise | 0.93 → 0.93 | 1.27 → 1.27 | 1.02 → 1.01 | — | identical; 40 steps 14.9 → 10.5 ms (`micro_blind.py`) |
| E9 | tc cache eviction keeping 25 °C entries | not committed | 13.94 → 19.25 | 0.93 → 1.16 | 1.27 → 1.58 | | | **FAILED, reverted**: annual 2023 had 94 differing values, max 0.013 Wh (`uniform/total/soiling`); paired identical. See note 2 |
| E10 | Precomputed/pruned shade boxes (cached read-only rotations, whole-box sphere/tube prune) | `06c8ed8` | 13.94 → 14.04 (noise) | 0.93 → 0.95 | 1.27 → 1.30 | 1.01 → 1.04 | 2.19 → 2.23 | identical; `shade_test.py` array_equal 19 082/19 082; 179-box farm casters 12.54 → 6.47 ms/call |
| E11 | `local_mpp` reversal (argsort fallback on ties; one-point-window error kept) | `424827c` | 14.04 → 13.99 | | | 1.04 → 1.00 | | identical; `local_test.py` 0/19 360 mismatches, 80.4 → 33.8 µs/call |
| E12 | Batched bishop88 per hour (prefetch of cache-missing cells only) | not committed | 13.99 → 16.24 (rerun 16.34) | 0.94 → 1.06 | 1.29 → 1.48 | 1.00 → 1.09 | 2.24 → 2.63 | **exact but slower, reverted**. See note 3 |

Final energy (`final-energy` at `424827c`), all identical to base:

- annual: 56.78 → 13.98 s (4.1×)
- paired full72: 5.24 → 0.94 s (5.6×)
- paired half144: 8.08 → 1.29 s (6.3×)
- paired local MPPT: 5.58 → 0.99 s (5.6×)
- annual March half144: 8.85 → 2.25 s (3.9×)
- pytest: 22 passed

## Notes

1. **IAM:** `pvlib.iam.physical` on the full 2023 AOI array differs from the scalar call in 2 of 8760 hours (`vec_test.py`). So the IAM stays a scalar call, made once per hour inside `hours_for`. Vectorised `sapm_cell` is bit-equal to the scalar call for all 8760 hours. It is still used only when the hour's cell-mean irradiance matches exactly; otherwise the scalar call runs.
2. **E9 failure:**
   - Cause: the order-dependent cache key. `cell_v` and `substring` key on `round(tc, 2)` but compute with the unrounded `tc`. Hours far apart that round to the same `tc` currently reuse each other's curves. Eviction makes them recompute, which changes results.
   - Exact eviction is only possible after the tc-rounding fix, which is excluded from Phase A.
   - Peak RAM is therefore unchanged from v0.8.5.
3. **E12 slowdown:** the extra pass needed to keep exactly the same cell-cache entries (row dedup plus substring keys) costs more than batching saves. After E1–E5, the remaining bishop88 calls are already few and small.
4. **Pre-existing bug, not fixed:**
   - `local_mpp` raises `ValueError` (max of an empty neighbour list) when the MPPT window keeps exactly one curve point.
   - Seen at base on `annual --topology half144 --mppt local` for March 2023.
   - Phase A keeps this behaviour unchanged.
5. **Annual baseline:** this ZBOX measured 56.8 s for annual 2023 seed 100, against 85.06 s in the review. The review's projected 12.1× was not reached: the measured gain is 4.1×. `v85/energy.py` (183-box farm) was not re-run, to avoid writing to its output paths. `shade_test.py` covers the equivalent `beam_blocked` geometry.
