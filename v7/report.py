"""Run after results.py --final and verify.py --final."""
from results import *
import subprocess,re
assert len(base)==480 and len(spec)==48 and len(list((d/'integrity').glob('*.json')))==48
def f(x):
 if x is None:return '—'
 if isinstance(x,float):return f'{x:.4f}'
 return str(x)
def table(title,rows):
 return '\n'.join(['|'+title+'|','|'+'---|'*(1+title.count('|'))]+['|'+'|'.join(map(f,r))+'|' for r in rows])
s=sum(r['passed'] for r in base)
full=sum(r['full'] for r in base)
report=f"""# SolarLab 0.7-dev · private local pilot

Synthetic data only. Two E1 layouts, seeds 100 and 101. No sealed data, field validation or MAIN run. Open SolarLab-Results.html offline. Reproduction and manual resume are in v07.md. Measurement sources are in evidence.tar.gz.

## E1a · ORB-SLAM3

The 40-frame v0.6 trial started 25 seconds into the route and spaced observations 1.25 s apart. All 480 missed 90%. See decisions.md for pre-change keypoint counts, exposure and headland failures. The new 20 Hz route starts at (1,3), traverses five corridors and both headlands, and ends at (15.828,27). Each of 48 Isaac RTX sequences has 5,506 frames. The 264,288 poses include repeated conditions. Five fresh processes per mode and sequence are technical replicates. The profiles remain separate. Rate, starting location and illumination changed together.

{table('Profile|Mode|v0.6 tracked %|Dense tracked %|≥90% /120|Full|Partial|Aborted|No fit',[[r['profile'],r['mode'],100*r['sparse'],100*r['dense'],r['pass90'],r['full'],r['partial'],r['aborted'],r['no_fit']] for r in summary])}

{s}/480 ({100*s/480:.2f}%) completed with ≥90% tracking. {full} also fit a single map without resets. {sum(r['rc']==124 for r in base)} timeouts at 1,800 s. Upstream process errors remain failures. The denominator always includes all requested poses. Multiple maps can yield high coverage and unusable global coordinates.

{table('Profile|Mode|Scope|ATE m|Along m|Across m|RPE m/m|Relative ATE',[[r['profile'],r['mode'],scope,*[r[scope+'_'+k] for k in ('ate_m','along_m','across_m','rpe_per_m','relative_ate')]] for r in summary for scope in ('full','partial')])}

Partial fits pool the available poses and can cross map resets. They cannot measure full-route accuracy. TUM association within 20 ms, Umeyama Sim(3) for monocular and SE(3) for RGB-D, along X and across Y. Translation RPE uses contiguous one-metre pairs in the optical frame. Relative ATE requires both full and a nonzero matched case-00 reference. See orb_trials.csv and e1a.csv. The v6 pin and vocabulary hashes are in upstream.lock and weights.sha256. Camera.fps changed from 1 to 20. Base features 1000 and FAST 20/7. The following separate seed-100 reference diagnostics use 1600 and 12/5, never condition-specific tuning.

{table('Profile|Mode|Tracked %|Exit|Maps',[[r['profile'],r['mode'],100*r['tracked'],r['rc'],r['maps_created']] for r in runs if r['setting']!='base'])}

## Reflection and exposure

Reference SR 1 at 55° off. SR sweep 1, .95, .90, .80, .65. The earlier label relied on nominal azimuth. Here a fixed azimuth per elevation and layout targets a feasible glass ray. The off control adds 90°. At each pose we test all visible front-lit glass pixels against the reflection of the sun about each panel normal. The minimum separation must be ≤2°. No unverified pose counts as aligned. Columns below pool both layouts and profiles, 22,024 poses per row, excluding the four dust variants. Median is over poses with lit glass.

"""
a=[]
for el in (15,35,55,75):
 for off in (False,True):
  group=[r for r in spec if r['elevation']==el and r['sr']==1 and (r['aim']=='off')==off]
  assert len(group)==4
  vals=[]
  for r in group:
   with (d/'spec'/("%s-%d-%02d.csv"%(r['profile'],r['seed'],r['case']))).open() as x:
    vals.extend(float(y['min_deg']) for y in csv.DictReader(x) if y['min_deg'])
  a.append([el,group[0]['aim'],*(round(r['azimuth'],3) for r in group[:2]),min(vals,default=None),st.median(vals) if vals else None,*[sum(r[k] for r in group) for k in ('aligned','tested','glare')]])
report+=table('Sun °|Aim|Az100 °|Az101 °|Min °|Median °|≤2°|Contrast tested|Highlights',a)
report+=f"""

The brightest paired example by contrast, native 100 frame 2272, appears in highlight.png (off left, 35° candidate right). The 2° core and 4–8° ring each need 16 pixels. Core-minus-ring contrast must rise ≥10 gray levels versus the matched off pixels. This is an exploratory proxy. A closest miss stays a miss. Exposure histogram off, tone map 6, ISO 100, shutter setting 50, f/5, whitepoint (1,1,1). See specular.csv and per-pose spec/*.csv. Subframe reacquisition is logged. Compact requested output is 320×240, with Kit internal DLSS resolution warnings. Native is 640×480.

## E1b · shared timed observations

v0.6 compared Classic and analytic inputs. This pilot records one analytic spinning lidar MCAP per condition, 300 sweeps at 10 Hz and 6001 IMU samples at 200 Hz with per-return timing. KISS-ICP uses the same cloud payload and ignores IMU and timing. FAST-LIO2 consumes timed scans and IMU. The SHA-256 join was checked for all 122 recordings. The flat grid crosses 5, 6, 7, 8 and 10 m pitch, landscape, portrait and double tables, and noise 0, .01, .02 and .05 m. Reference is included in flat. Two rolling controls share the reference parameters. Classic remains available for legacy captures without firing times.

{table('Method|Group|Valid/n|GT m|Path m|ATE m|Along m|Across m|RPE m/m|Relative',[[r['method'],r['group'],str(r['valid'])+'/'+str(r['n']),*[r[k] for k in ('gt','path','ate_m','along_m','across_m','rpe_per_m','relative_ate')]] for r in lidar])}

Raw and posts are KISS-ICP. Posts band, level-site assumption, uses −0.55 < z < −0.14 m. Fast is FAST-LIO2. Absolute means include failures. Relative means require ≥90% tracking and 0.5–1.5 path ratio in both arms. The height filter fails one rolling case. Rolling RPE uses planar yaw, so pitch motion is only partially evaluated. See lidar_trials.csv. No dynamic wheel-contact validation.

## Soiling

New Studio and twin runs use Kimber. Legacy is named for reproduction. The reference is pvlib 0.16.1 with a rolling 24 h sum >6 mm, 14 d grace and 30% maximum loss. IEC 61724-1 SR. Reference parity and separate synthetic multipliers are described in decisions.md. All four 600 s comparisons give zero SR differences. At 48 h the 8 mm light event across midnight triggers only the rolling rule. Light-day delivers the same rainfall within a calendar day.

{table('Seed|Scenario|Legacy mean SR|Kimber mean SR|Max abs ΔSR|ΔAC kWh',[[r['seed'],r['name'],r['mean_sr_legacy'],r['mean_sr_kimber'],r['max_abs_dsr'],r['d_ac_kwh']] for r in weather])}

## Twin and local resources

The earlier 5 s preset remains. Native reference replays are in data/v7/route on ZBOX. RTX supplies RGB, axial depth and glass masks. Thermal, lidar and electricity use analytic nominal geometry. Poses are prescribed. See data_schema.md. Both audits passed 132,440 messages per route. The 200-frame sample is separately auditable.

{table('Seed|Frames|Wall s|Sim/wall|Bytes|Peak KiB',[[s,*[load(d/f'route/{s}/complete.json')[k] for k in ('frames','wall_s','effective_speed','bytes','peak_kib')]] for s in (100,101)])}

"""
logs='\n'.join(p.read_text(errors='replace') for p in Path('runs/v3').glob('v7-grid*.log'))
gpu=max(int(r[1]) for r in csv.reader(open('runs/v7/gpu.csv')) if len(r)==3 and r[1].strip().isdigit())
ram=max(map(int,re.findall(r'Maximum resident set size .*?:\s*(\d+)',logs)))
disk=subprocess.check_output(['du','-sh','data/v7'],text=True).split()[0]
report+=f"""Local RTX 4070 Laptop. Device-wide sampled peak {gpu} MiB, grid process peak RSS {ram} KiB, v7 working data {disk}. No 3050 measurement. Queue throughput varies with concurrent CPU scoring. A completed sequence is reused across ten trials.

## Thermal controls and release gates

RViz uses 10–74 °C fixed scaling, leaving raw centikelvin unchanged. Independent five-module mosaics replace the paired self-negative for this test. Across dev 100–109, leave-one-out neighbor medians, ≥3 connected pixels over +1 K, eligible POA ≥600 W/m². Hits count the correct module, including any broad false response there. Synthetic mosaics are correlated within scene.

{table('Temperature spread K|False alarms / healthy modules|Hits at 2,5,10,20,40 K|Per level',[[r['sigma'],str(r['false_alarms'])+'/'+str(r['negatives']),r['hits'],r['positive_per_delta']] for r in ir if r['height']==None])}

The threshold awaits Kripa review against IEC TS 62446-3. See licences.md for rights, external dependencies and unresolved decisions for Dr. Afsari. No project licence selected. Before MAIN resolve tracking failures, physically unavailable reflections, sensor alignment and thermal validity, then obtain protocol approval. No MAIN preregistration here. Regression and clean-install logs are included. The native URDF window test recorded 360 frames on the desktop. No unattended visible launch.
"""
(out/'REPORT.md').write_text(report)
