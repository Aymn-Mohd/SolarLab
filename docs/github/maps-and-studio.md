# Maps, Studio and exports

> **Track A: RC3/RC4 baseline.** These guides describe the SolarLab RC3 layout (commit `f14b921`) plus the RC4 / Final Revision changes in this repository. Anything they name is tracked here, unless the text marks it as a private prerequisite. A clone does not include those prerequisites.

Three things use the same maps: the browser **Maps Studio** (offline HTML), the **Isaac Sim** stage (GPU), and the **day and snapshot exports** (CSV, from Node). The counts and IDs below are read from `configs/maps.yaml` and the RC3 `inputs.json` workstation build, not from older notes.

## Maps at a glance (RC3/RC4)

| Config key | Title | Preset in inputs | Modules | Physical rows | Notes |
| --- | --- | --- | ---: | ---: | --- |
| `sand` | Sand - Solar Farm | `dubai` (stage `mature`) | 576 | 12 (keys 0 to 11) | Modelled on the Al Maktoum Solar Park (DEWA v2 layout): 3×3 blocks, 316.8 kWp at 550 W per module, native PBR terrain |
| `europe` | Solar Farm in Europe | `europe` (stage `mature`) | 10,824 | 24 (keys 0 to 23) | Whole drone scan. The farm width is an assumed 210 m, because the scan has no scale |
| `agri` | Agriculture PhotoVoltaic | `agrisolar` (stage `mature`) | 200 | 5 (keys 0 to 4) | 110 kWp at 550 W per module. `inputs.json` also has `harvested`, `mid` and `seedling` stages |

RC4 adds the UGV Ratel X rover and optional real-time weather from Open-Meteo + CAMS (`--live-weather`, with `--live-hour 0..23` to preview a forecast hour) in the Isaac drive and SLAM scripts. Live weather needs internet and is CC-BY-4.0 data. All simulated data stay synthetic and are not calibrated against physical hardware.

Module counts and row counts are from `inputs.json` (`catalogue` entries of kind `panel`). Europe's layout hash, `546f808f…`, matches the historical RC1 Europe export, so the Europe row structure is unchanged.

**Historical RC1 numbers (do not cite as RC3):** sand had 60 modules in 5 rows and agri had 90 modules in 3 rows. Old exports still use those counts, and `samples.mjs` only accepts them as a legacy fallback. See [Status and limits](status-and-limits.md#rc3-versus-historical).

## Two Studios, one file name

Two builds write a file called `SolarLab-Studio.html`. Check the page title before you cite a result.

- **Standalone Studio** (`studio/`). `studio/build.js` writes `studio/dist/SolarLab-Studio.html`. The engine exports `VERSION = '0.7-dev'` (`studio/engine.js`, line 4), and `studio/cli.js` compares ZIP versions with it. `studio/package.json` is `0.7.0-dev`, aligned on the same line. The engine string is unchanged because `studio/kimber.test.js` and saved files pin it.
- **Maps Studio** (`maps/web.mjs`). It writes `OUT/SolarLab-Studio.html` from the park inputs. Its page title is `SolarLab | Maps RC4` (`maps/studio.html`), its header and its observation export are labelled `Maps RC4` (`maps/studio.mjs`).

## Open the Maps Studio

Open `SolarLab-Studio.html` in a WebGL 2 browser (see [Setup](setup.md)). Pick a park in **01 SITE**, then a physical row and module in **02 PANEL METER**. Double-click visible glass to focus it. Drag to orbit, right-drag to pan, scroll to zoom.

Panels and controls seen in the RC3 template (`maps/studio.html`, labels verified):

- Panels: **01 SITE**, **02 PANEL METER**, **03 SURFACE & SKY**, **04 INSPECTION**.
- Sky and weather: **Local hour**, **Cloud attenuation**, **Additional aerosol depth**, **Wind along east axis**, **Rain**.
- Dust: **Dust selected**, **Deposit**, **Wash all**.
- Readings: **PV output**, **AC energy**, **Transmission**, **Glass**, **Speed**.
- Views and motion: **Overview**, **Drive**, **Follow**, **Rover**, **Reset**, **Mission**. After you click the view, W, A, S, D or the arrow keys steer the rover (`maps/studio.mjs` ignores keys while a select or input has focus).
- Exports: **Row panels CSV**, **Rows CSV**, **All panels CSV**, **24 h dataset · ZIP**, **Export observation log**.

Export behaviour (what a button does and when a reset happens) is described in `maps/README.md`. That page is now titled RC4, but some sections were written for RC1, so check its statements against the Studio you are using.

The Studio does not read exports back. To reproduce one, re-run the same inputs (see [Reload and reproduce](#dataset-generation-and-reload)).

## Isaac Sim runs (GUI and headless)

Run from the repository root. Each command needs the private stage and an Isaac Sim 5.1 GPU session.

```bash
bash studio/isaac-map.sh europe                       # window; needs DISPLAY
bash studio/isaac-map.sh sand
bash studio/isaac-map.sh agri
bash studio/isaac-map.sh --check                      # loads each map in turn and exits
bash studio/isaac-map.sh europe --out runs/maps/my-europe --weather dust --hour 12
```

With no map name, `isaac-map.sh` uses `map:` from `configs/maps.yaml` (`sand` in RC3). Inside Isaac you can change the `map` variant on `/World` in the Property panel.

Flags passed through to the driver (`v88/drive.py`):

| Flag | Default | Meaning |
| --- | --- | --- |
| `--out DIR` | none | Headless run. `DIR` must not exist yet. Renders stills and writes CSV |
| `--check` | off | Smoke test. Visits each map and exits |
| `--weather clean\|dust\|wash\|live` | `dust` with `--out`, `live` without | Frozen electrical state. `live` is refused with `--out` |
| `--hour 0..23` | 12 | Local solar hour |
| `--cloud`, `--wind`, `--aod`, `--rain` | 0, 0.18, 0, 0 | Cloud fraction, wind, aerosol depth, rain (mm/h) |
| `--pilot N` | 0 | RTX RGB-D pilot run, N frames at 20 Hz simulated time. Experimental |
| `--video` | off | Adds 160 motion stills in `motion/` |

Expected stdout from the driver, from the code paths (not captured in this pass):

- `STAGE_READY <preset>` once the stage has rendered for 30 updates. Presets are `dubai`, `europe` and `agrisolar`.
- `STILLS <preset>` after the stills are saved.
- `FRAME i` every 50 pilot frames, when `--pilot` is set.

Files in an `--out` folder: `ground.png`, `rover.png`, `overview.png`, `wide.png`, `whole.png` (Europe only), `rows.csv` and `panels.csv` (written by `maps/runtime.mjs`). With `--pilot`: `nav/rgb`, `nav/depth`, `nav/queries`, `nav/rgb.txt`, `nav/groundtruth.txt`, `frames.json` and `done.json`.

Exit codes: `2` means no display and no `--out` or `--check`. `75` means a hold marker or the GPU lock blocks the run. `1` is any other failure, with a traceback. Details are in [Setup](setup.md#guards-that-stop-runs).

## Frozen comparisons (clean versus dust)

Two headless runs with the same hour and inputs, one with `--weather clean` and one with `--weather dust`, give paired `rows.csv` and `panels.csv`. Clean is the reference, so SR should be 1.0 for every module with clean power. Compare the two with `cmp` or a join on `panel_id` and `hour`. The workstation's regression script (`maps/regress.sh`) checks outputs with the same byte comparison against a stored reference run.

## Build the Maps Studio HTML

These steps need private inputs. A clone can only do the Node part once the inputs exist.

1. **Stage (Isaac USD).** `python -m maps.build` writes `SolarLab-Maps.usda` and one `map.usdc` per park into the `out` folder of `configs/maps.yaml` (`data/maps/rc3`). It creates the folder fresh and refuses to reuse it. For Europe it reuses a verified `data/maps/rc2/europe` or `data/maps/rc1/europe` conversion when one exists. Otherwise it rebuilds from the scan.
2. **Inputs.** `bash maps/inputs.sh OUT` runs `v88.build` on the sand and agri site folders named in the script, then `maps.studio`. `OUT` must not exist. It writes `OUT/inputs.json`. The script does not name the Europe site folder, so check that your `inputs.json` contains the `europe-100-mature` park (the RC3 workstation file does) before you build the HTML.
3. **HTML.** `node maps/web.mjs OUT` bundles `maps/studio.mjs` with `studio/node_modules` and writes `OUT/SolarLab-Studio.html`. It refuses to overwrite.

The Studio HTML embeds three.js and fflate, and it carries their licence notices. SolarLab source is MIT (root `LICENSE`); the embedded libraries and any third-party assets keep their own terms.

## Dataset generation and reload

### Browser exports

Use the buttons in [Open the Maps Studio](#open-the-maps-studio). They write CSV or ZIP files from the current state. The ZIP from **24 h dataset** pauses airborne particles and rain for the calculation.

### Day export (scripted)

```bash
node maps/days.mjs data/maps/rc3/inputs.json runs/maps/my-days
```

`OUT` must not exist. For each mature park it writes `runs/maps/my-days/<park>/`:

| File | Contents |
| --- | --- |
| `panels-00.csv` to `panels-23.csv` | Every module, one file per local hour |
| `rows.csv` | One record per physical row per hour (24 × rows lines plus header) |
| `one-panel-per-row.csv` | The first module of each row, for each hour |
| `row-energy.csv` | Per row: sums of hourly DC, clean DC and AC, in kWh |
| `manifest.json` | Layout hash, seed, configuration, method text and key notes |

The code path is `day()` in `maps/model.mjs`. It produced the historical Europe export used below. This pass did not run it on RC3 inputs, because a full day export takes a long CPU run.

### Snapshot export (fixed for RC3/RC4)

```bash
node maps/samples.mjs data/maps/rc3/inputs.json runs/maps/my-samples
```

`maps/samples.mjs` asserts the unique panel IDs equal the panel count, then checks the RC3/RC4 counts (`sand` 576 modules and 12 rows, `agri` 200 and 5, `europe` 10,824 and 24). If a legacy RC1 `inputs.json` is passed (sand 60 and 5, agri 90 and 3), it falls back to those counts, and it prints the detected profile for each park (`detected profile RC3/RC4` or `legacy RC1`). Any other count still fails. The fix is syntax-checked (`node --check`) but this pass did not re-run the full snapshot export, which is a long CPU run.

**Day export (not run in this revision).** `maps/days.mjs` has no RC1 counts: it takes the mature park of each map, checks its own totals, and writes the files that `rows_example.py` reads. Run it where `data/` exists, then check each park:

```bash
node maps/days.mjs data/maps/rc3/inputs.json runs/maps/my-days
python3 docs/github/examples/rows_example.py runs/maps/my-days/europe --hour 12
python3 docs/github/examples/rows_example.py runs/maps/my-days/sand --hour 12
python3 docs/github/examples/rows_example.py runs/maps/my-days/agri --hour 12
```

Expect 24 rows and 10,824 modules for Europe, 12 rows and 576 modules for sand, and 5 rows and 200 modules for agri. A day export is a long CPU run, so it was not run here. The row checker was run on the historical RC1 exports and printed `PASS` for each. The day export does not write the snapshot case files (`dust-rows.csv` and `dust-panels.csv`), so it does not feed the recorded-bag route in [ROS 2, SLAM and sensors](ros2-slam-sensors.md).

### Reload and reproduce

The Studio cannot import exports. Reproduce a run by re-running the same script with the same `inputs.json`, and compare bytes:

- The layout hash in `manifest.json` (`layout`) and the `layout_sha256` column identify the layout. Europe's RC3 hash starts `546f808f`.
- Exports are deterministic for fixed inputs, which is why the regression script compares files byte for byte.
- A change to any input, including `configs/maps.yaml`, changes the manifest. Compare manifests first.

## IDs, units and schema

### Module IDs and rows

- **Module ID:** `r{row:03}_p{index}`. `row` is the zero-based row key and `index` counts the modules in that row.
- **The width comes from the builder, not from the park rule.** `maps/modules.py` writes `p{index:04}`, so Europe runs `r000_p0000` to `r023_p0483`. `maps/desert_v2.py` (sand) and `maps/agri_v2.py` (agri) write `p{index:03}`, so sand runs `r000_p000` to `r011_p047` and agri runs `r000_p000` to `r004_p039`. The standalone Studio engine (`studio/engine.js`) also writes three digits. Treat IDs as strings and join on the full ID.
- **Physical row:** `row_number` is 1-based. `row` is `row_number − 1`. Europe physical row 1 is key 0 and module `r000_p0000`. Physical row 24 is key 23.
- **Module counts per row differ** (Europe rows have 352, 440 or 484 modules in the historical export).

### Columns

Units: `dc_w`, `clean_dc_w`, `ac_w` in watts. `poa_w_m2` in W/m². `cell_c` in °C. `deposit_kg` in kg. `transmission` and `beam_shade` are fractions from 0 to 1. `sr` is the ratio of DC power to the same module or row with clean glass, under the same sun and temperature. It is blank when clean power is zero. Positions are east, north and up in metres. Hours are local solar hours (0 to 23).

`panels-HH.csv` and `one-panel-per-row.csv`:

```
hour,row_number,row,panel_id,dc_w,clean_dc_w,sr,deposit_kg,transmission,poa_w_m2,cell_c,beam_shade
```

`rows.csv`:

```
hour,row_number,row,modules,dc_w,clean_dc_w,sr,ac_w,deposit_kg
```

`row-energy.csv`:

```
row_number,row,dc_kwh,clean_dc_kwh,ac_kwh
```

Snapshot files from the browser and from `samples.mjs` have a longer header, with identity fields first:

```
park,layout_sha256,seed,stage,local_hour,elapsed_s,row,dc_w,clean_dc_w,sr,deposit_kg,
panel_id,usd_index,string,table,column,tier,x_m,y_m,z_m,transmission,poa_w_m2,cell_c,beam_shade
```

The `rows` variant adds `modules` and `ac_w` in place of the panel fields.

AC is a synthetic per-row inverter result. Each `row-energy.csv` value is the sum of hourly power times one hour. There are no meter readings, no sensor noise and no string mismatch in these files.

## Europe: all 24 physical rows

This script is in `examples/rows_example.py`. It uses only the Python standard library, reads one day export, and checks every row before it prints (24 hourly records per row, key equal to `row_number − 1`, and module counts equal to the file).

```bash
python3 docs/github/examples/rows_example.py runs/maps/my-days/europe --hour 12
```

Expected output, from the historical RC1 Europe export on the workstation (`runs/maps/rc/day1/europe`, the same layout hash as RC3). Your values come from your own inputs. The structure and checks do not change:

```
runs/maps/rc/day1/europe hour=12 physical_rows=24 modules=10824
row key modules  first_panel   row_dc_w      sr   row_ac_w    dc_kwh    ac_kwh
  1   0     440   r000_p0000    75669.1  0.9999    72793.0   543.466   521.365
  2   1     440   r001_p0000    75585.4  0.9999    72712.9   543.112   521.025
  3   2     440   r002_p0000    75582.0  0.9999    72709.6   543.125   521.038
  4   3     352   r003_p0000    60343.7  0.9999    58051.0   433.512   415.880
  5   4     352   r004_p0000    60293.9  0.9999    58003.3   433.314   415.689
  6   5     440   r005_p0000    75335.2  0.9999    72473.3   541.311   519.293
  7   6     440   r006_p0000    75186.5  0.9999    72331.0   539.873   517.908
  8   7     440   r007_p0000    75217.9  0.9999    72361.0   539.639   517.682
  9   8     440   r008_p0000    75179.7  0.9999    72324.5   538.939   517.008
 10   9     440   r009_p0000    75057.3  0.9999    72207.3   537.858   515.968
 11  10     440   r010_p0000    74941.6  0.9999    72096.4   536.846   514.994
 12  11     440   r011_p0000    74887.6  0.9999    72044.7   536.334   514.501
 13  12     484   r012_p0000    82247.1  0.9999    79125.4   588.688   564.718
 14  13     484   r013_p0000    82052.6  0.9999    78939.2   587.103   563.192
 15  14     484   r014_p0000    82031.7  0.9999    78919.1   586.995   563.088
 16  15     440   r015_p0000    74428.9  0.9999    71605.4   532.659   510.963
 17  16     440   r016_p0000    74255.8  0.9999    71439.6   531.430   509.779
 18  17     484   r017_p0000    81587.7  0.9999    78493.9   583.944   560.152
 19  18     484   r018_p0000    81407.5  0.9999    78321.2   582.719   558.972
 20  19     484   r019_p0000    81329.7  0.9999    78246.8   582.184   558.458
 21  20     484   r020_p0000    81169.4  0.9999    78093.2   581.028   557.345
 22  21     484   r021_p0000    81123.8  0.9999    78049.5   580.817   557.142
 23  22     484   r022_p0000    80943.8  0.9999    77877.0   579.500   555.874
 24  23     484   r023_p0000    80873.7  0.9999    77810.0   578.923   555.318
PASS: 24 hourly records per row, keys match row_number - 1, module counts match
```

Read the columns this way: `row_dc_w` and `row_ac_w` are the instantaneous power (W) of the row at the sampled hour. `dc_kwh` and `ac_kwh` sum all 24 hourly values for that row. A module ID such as `r012_p0000` is the first module of physical row 13, so use the full ID rather than the row number to join panel records.

### Sand and agri with the same script

The script reads any day export, so it works for every park. RC3 sand exports have 12 rows and 576 modules, and RC3 agri exports have 5 rows and 200 modules. The outputs below are historical RC1 exports from the workstation, so the row and module counts differ from RC3. The checks and columns are the same.

```bash
python3 docs/github/examples/rows_example.py runs/maps/my-days/sand --hour 12
python3 docs/github/examples/rows_example.py runs/maps/my-days/agri --hour 12
```

Historical sand, `runs/maps/rc/day1/sand`, hour 12 (RC1 layout: 5 rows of 12 modules, three-digit IDs):

```
runs/maps/rc/day1/sand hour=12 physical_rows=5 modules=60
row key modules  first_panel   row_dc_w      sr   row_ac_w    dc_kwh    ac_kwh
  1   0      12    r000_p000     5565.9  0.9959     5351.2    39.579    37.974
  2   1      12    r001_p000     5565.1  0.9958     5350.5    39.574    37.969
  3   2      12    r002_p000     5565.8  0.9959     5351.2    39.579    37.974
  4   3      12    r003_p000     5565.9  0.9959     5351.3    39.580    37.975
  5   4      12    r004_p000     5565.1  0.9958     5350.5    39.574    37.970
PASS: 24 hourly records per row, keys match row_number - 1, module counts match
```

Historical agri, `runs/maps/rc/day1/agri`, hour 12 (RC1 layout: 3 rows of 30 modules):

```
runs/maps/rc/day1/agri hour=12 physical_rows=3 modules=90
row key modules  first_panel   row_dc_w      sr   row_ac_w    dc_kwh    ac_kwh
  1   0      30    r000_p000    13560.6  0.9973    13039.9   122.248   117.211
  2   1      30    r001_p000    13560.1  0.9973    13039.5   122.244   117.207
  3   2      30    r002_p000    13558.9  0.9972    13038.3   122.233   117.196
PASS: 24 hourly records per row, keys match row_number - 1, module counts match
```

Run the same command with `--hour 0` for night. Power is zero, and `sr` is blank.

## Known limits of these exports

- Synthetic only. Module ratings, dust retention, thermal response and the Europe 210 m width are modelling assumptions. See [Status and limits](status-and-limits.md).
- The 24-hour sweep holds the deposits, wind and cloud constant over the day. The `manifest.json` `method` text says so.
- Exported manifests say `"profile": "Maps RC4"`, written by `maps/model.mjs`. Historical exports on the workstation still say `Maps RC1`.
- No row or panel is a surveyed or metered quantity. Do not use the values as site loading or as field measurements.
