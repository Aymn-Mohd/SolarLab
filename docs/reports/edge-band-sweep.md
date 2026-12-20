# Edge-band dust profile sweep (simulated, uncalibrated)

Question: the bypass study reports that lower-edge dust at SR 0.90 gives **5.26–5.29×** the optical loss on
`full72` strings. How much of that number comes from the assumed dust profile?

Run: `python3 maps/paper_edge_sweep.py docs/paper/edge_sweep.json` (3 s on a laptop CPU). It uses the same
cell-resolved CEC + bypass-diode string model, clear-sky summer-solstice hours, 3 sites and 12-module strings as
`maps/paper_energy_electrical.py`. Multiplier = DC loss fraction / optical loss fraction at solar noon. The
whole-day multiplier is within 0.1 of the noon value in every case, so only noon is shown below.

The sweep (1,038 band configurations in total over both topologies and 3 sites, plus `fill_monotone` and uniform references; the case counts below are also over all 3 sites):
- band height: 1/12, 1/6, 1/4, 1/3, 1/2 or all of the module height
- gradient: row loss falls linearly from the edge to the band top; top/bottom ratio 1 (flat), 0.5 or 0
- monotone (heaviest at the edge) or inverted (heaviest at the band top)
- string-mean SR: 0.95, 0.90, 0.85, 0.80, 0.75
- dusty modules: 12, 6 or 3 of 12 (string-mean SR held fixed)

A profile that needs a cell transmission below 0.05 is skipped.

## Result 1: the multiplier is set by the darkest cell row, and the range is wide

All 12 modules dusty. Sand site, SR 0.90, monotone profile. A dash means the profile is infeasible.

| band height | full72 flat | full72 g=0.5 | full72 g=0 | half144 flat | half144 g=0.5 | half144 g=0 |
|---|---|---|---|---|---|---|
| 1/6 (2 rows) | 5.33 | 7.57 | – | 2.85 | 3.89 | – |
| 1/4 | 3.27 | 4.51 | 7.57 | 1.82 | 2.43 | 3.88 |
| 1/3 | 2.37 | 3.11 | 5.25 | 1.38 | 1.73 | 2.79 |
| 1/2 | 1.60 | 1.89 | 3.10 | 1.03 | 1.12 | 1.73 |
| whole module | 1.03 | 1.07 | 1.38 | 1.02 | 1.03 | 1.11 |

Over all heights, gradients, profiles, sites and SR levels:
- `full72` ranges **1.02–10.5×**. At SR 0.90 it is 1.02–7.6×; at SR 0.75 it is 1.02–2.9×.
- `half144` ranges **1.02–7.8×**. At SR 0.90 it is 1.02–3.9×; at SR 0.75 it is 1.02–1.5×.
- The highest values come from a single thick row at SR 0.95.
- Site changes the multiplier by less than 0.05.

The published 5.26–5.29× is one point inside this range. It is near a flat band about 2 cell rows high
(`fill_monotone` gives 5.33–5.36×). A thicker, more diffuse band gives 1.6–3×; a thinner, darker band gives 7–10×.
The value of 5.26× depends on the profile we chose. It is not a property of the module.

## Result 2: monotone vs inverted makes no difference

Inverted profiles give exactly the same multiplier as monotone ones in every case. Cells in a substring are in
series, so the current is set by the darkest row wherever it sits in the band. In `half144` the band never
crosses into the other parallel half, except for whole-module bands, and those also gave identical results. The
`fill_monotone` fix in the bypass study removes a step artefact in the soiling-vs-time curve. It does not change
the multiplier at a given profile.

## Result 3: where bypass diodes switch on

- **When every module carries the same band, no bypass diode switches on (0/36 in all 564 such cases).** Each row
  covers all three substrings of every module, so the string has no healthier substring to route current
  through. This explains the published 0/36.
- Diodes switch on only when the dust differs between modules:
  - `full72`, 6 of 12 modules dusty: on in 70 of 165 cases. Once the darkest row of a dusty module transmits
    ≤ 0.40, the MPPT bypasses those modules (18 diodes = 6 modules × 3).
  - `full72`, 3 of 12 modules dusty: on in 63 of 72 cases, including every case at SR ≤ 0.90. The threshold is a
    darkest row of ≤ 0.6–0.73.
  - `half144` needs heavier dust. With 6 of 12 dusty, diodes switch on only at SR ≤ 0.80 (10 of 165). With 3 of
    12 dusty, they switch on in 45 of 72 cases.
- Once diodes conduct, the loss stops growing: it is capped near the bypassed modules' share of string power.
  For example, `full72` with 3 or 6 dusty modules has a median of 5.17× with diodes on, against 2.6–3.3× with
  diodes off at a smaller per-module loss.

## Caveats

- Clear sky only, one summer day and one 12-module string. Every dusty module has the same band. Cells within a
  row have the same transmission.
- No real soiling-profile measurements constrain height or gradient, so the realistic part of the range is
  unknown. This is the main reason the 5.26× figure should be reported as a range.
- Nothing here was tuned. The study uses no sealed seeds and no random draws.
