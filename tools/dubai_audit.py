"""Compare generated readings to the shipped, immutable Dubai release."""
from datetime import datetime
from zoneinfo import ZoneInfo
import csv
import json
import math
from pathlib import Path
import shutil

if __package__:
    from .dubai_scene import ROOT, TRACKS
else:
    from dubai_scene import ROOT, TRACKS

out = Path('releases/dubai')
old = Path('releases/full/replay.html').read_text()
old_tracks = json.loads(old.split('const data=')[1].split(',ev=')[0])
new = json.loads((out/'readings.json').read_text())
html = (out/'SolarLab.html').read_text()
new_tracks = json.loads(html.split('const data=')[1].split(',ev=')[0])
date = datetime.now(ZoneInfo('Asia/Dubai')).date()
lines = [f'# Dubai viewer decisions · {date} Asia/Dubai','',
'This log compares the shipped releases/full/replay.html with releases/dubai/SolarLab.html. The root SolarLab.html bundled with the project is a different simulator. It is preserved. No changes to sim.py, seed 100 energy records, observations or evaluation splits.',
'',
'## Same-day reference and loss',
'',
'The released file already uses date-specific references. Recalculate each with pvlib PVWatts DC from the row’s same-day noon POA and cell temperature and require agreement within 1e-9 W. Original lost is modelled soiling loss, retained as model_lost. For the requested measured gap, lost now equals max(0, AC(clean) − AC(meter)) × 1 h / 1000. The same 6840 W PVWatts inverter and nominal 0.96 efficiency apply. A meter gap can be nonzero at full SR. No change to true energy or policy outcomes.',
'',
'Retain est_raw from the original eligible measurements, report signed raw error and cap only the display at 100%. March now names the common wash. Rows 1–5 are the inspection targets, row 0 is excluded from these sums. Values below show before → after wherever changed. The CSV retains full precision.','']
records = []
clipped = 0
for before,after in zip(old_tracks,new_tracks,strict=True):
    assert len(before['frames'])==len(after['frames'])==58
    for bf,af in zip(before['frames'],after['frames'],strict=True):
        assert all(bf[k]==af[k] for k in ['i','row','x','y','t','wh','battery'])
        if af['row']:
            assert af['est']==min(af['est_raw'],1.) and af['error']==af['est_raw']-af['sr']
    lines.extend(['### '+after['title'],'',
        '|Row|SR %|Raw % = old display|New %|Error pp|Meter W|Clean W old → new|AC kWh old → new|',
        '|---:|---:|---:|---:|---:|---:|---:|---:|'])
    total0 = total1 = 0.
    for r in after['rows'][1:]:
        oldrow = next(f for f in before['frames'] if f['row']==r['row'])
        for k,field in [('est','est_raw'),('w','w'),('sr','sr'),('lost','model_lost'),('clean','clean')]:
            assert math.isclose(oldrow[k],r[field],abs_tol=1e-9,rel_tol=0)
        assert r['lost']>0 or r['w']>=r['clean']
        clipped += int(r['est_raw']>1)
        total0 += oldrow['lost']
        total1 += r['lost']
        lines.append(f"|{r['row']}|{100*r['sr']:.2f}|{100*r['est_raw']:.2f}|{100*r['est']:.2f}|{100*r['error']:+.2f}|{r['w']:.2f}|{oldrow['clean']:.2f} → {r['clean']:.2f}|{oldrow['lost']:.5f} → {r['lost']:.5f}|")
        record = {'old_title':before['title'],'new_title':after['title'],'row':r['row']}
        for k in ['sr','est','w','clean','lost']:
            record['before_'+k]=oldrow[k]
            record['after_'+k]=r[k]
        record.update(est_raw=r['est_raw'],error=r['error'],model_lost=r['model_lost'])
        records.append(record)
    lines.extend(['',f'Sum {total0:.6f} → {total1:.6f} kWh AC.',''])
assert clipped==4
with (out/'before-after.csv').open('w') as f:
    writer=csv.DictWriter(f,fieldnames=records[0])
    writer.writeheader()
    writer.writerows(records)
lines.extend(['## Clamp log','', 'All negative meter gaps occur on the reference row. There are no clamps in the five inspected rows.',''])
for c in new['clamps']:
    assert c['row']==0 and c['measured']>=c['clean']
    lines.append(f"- {c['time']} {c['policy']} row 0, meter {c['measured']:.6f} W above clean {c['clean']:.6f} W, {c['unclamped_kwh']:.9f} → 0 kWh.")
lines.extend(['','## Next-day policy comparison','','Reintegrate all 24 paired hours on 16 February using unnoised model DC through the original inverter. Meter noise does not enter the policy benefit. Costs stay at 50 Wh / 0.90 = 55.556 Wh per row.',''])
for e,prev in zip(new['events'],json.loads(Path('runs/v1/overnight.json').read_text()),strict=True):
    g = e['ac_gain_kwh']
    rounded = round(prev['ac_gain_kwh'],2)
    assert abs(g-prev['ac_gain_kwh'])<1e-10
    lines.append(f"- Row {e['row']}, SR {e['before_sr']:.6f} → {e['after_sr']:.6f}, AC {prev['ac_gain_kwh']:.9f} → {g:.9f} kWh. Difference from rounded {rounded:.2f} is {g-rounded:+.9f} kWh.")
lines.extend(['','## Visual changes','',
'Original row-shared opaque dust over 2.5 × loss area overstated dust. For each stable panel ID and fixed texture seed 399780844 use coverage 1.6 × (1 − SR) and opacity 0.345 + 0.5 × (1 − SR) on the covered area. The synthetic mask combines 45% grain, 32% coarse noise and 23% finer variation with a −0.28 × normalized height⁷ bias toward the bottom of the texture. These are display parameters only. SR follows the original Kimber-based accumulation and IEC 61724-1 soiling convention. At row 1 on 15 Feb the mask covers 25.497% at 42.468% opacity. No inversion from texture to SR.',
'',
'Ground changes from a plain cube to sand with diffuse RGB (0.46, 0.32, 0.18), roughness 0.94 and specular RGB 0.006. A Poly Haven CC0 clear-sky dome replaces grey ambient illumination. An initial 90° X rotation misplaced the sky. The final 180° Z orientation places the suppressed solar hotspot away from the north-facing camera. See assets/README.md. Noon sun at 25.2 N, 55.3 E follows the existing per-date pvlib ephemeris. Same camera and frame 8 in all controls.',''])
for t in new['tracks']:
    poa,el,az=t['hours'][12]
    lines.append(f"- {t['title']}, POA {poa:.4f} W/m², elevation {el:.5f}°, azimuth {az:.5f}°.")
lines.extend(['','## Lab only','',
'Illustrative sensitivity controls leave recorded values unchanged. Hour 0–23 selects the date’s stored clear-sky POA. Sun multiplier 0–1.2 and cloud fraction 0–1 reduce light by 70–90% at full cover from west to east. Temperature 5–55 °C and wind 0–16 m/s feed SAPM open-rack glass/glass (a −3.47, b −0.0594, ΔT 3 °C) and PVWatts DC (570 W per panel, −0.0029/°C). Additive 12-module power assumes no electrical mismatch. No panel meters are simulated.',
'',
'The lab adds 0–25 pp of dust and 0–60 dry days at the seeded row rate × soil availability (sand 1, silt 1.6, gravel 0.35) × (0.5 + wind/4) × (1 − moisture fraction). A final 0–30 mm rain input above 6 mm resets SR with the baseline 14-day grace rule described for subsequent days. The single snapshot does not advance through future grace days. Maximum loss 30%. These parameters vary one factor for learning, not field calibration. Presets use 7 dry days with silt, 7 m/s wind and a 4 pp pulse, 10 mm wash, or 70% cloud.','',
'## Delivery','',
f"Optimized JPEG quality 90 and new renders change embedded HTML from {len(old.encode())} to {len(html.encode())} bytes. External HTML is {(out/'external/SolarLab.html').stat().st_size} bytes with {sum(p.stat().st_size for p in (out/'external/frames').iterdir())} bytes of images. Both use the same 232 JPEGs and comparison PNG."])
Path('notes/decisions.md').write_text('\n'.join(lines)+'\n')
shutil.copyfile('notes/decisions.md',out/'decisions.md')
for name,src in [('clean','sweep0'),('dusty',TRACKS[0])]:
    shutil.copyfile(ROOT/src/'0008.png',out/(name+'.png'))
