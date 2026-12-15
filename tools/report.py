from tools.power import *
import datetime,subprocess
from zoneinfo import ZoneInfo
def load(name):return json.loads((R/name).read_text())
seq=pd.read_csv(R/'sequences.csv')
stats=seq.groupby('split')[['frames','crops','row_days','excluded','seconds']].sum()
checks={k:load(k+'-checks.json') for k in ['dev','validation']}
gpu={}
for p in R.glob('*.csv'):
    if p.stem in ['pilot','100-45','qa','dev-visual','train-visual','validation-visual']:
        t=pd.read_csv(p,header=None)
        gpu[p.stem]=dict(peak_mib=int(t[1].max()),sample_seconds=len(t))
now=datetime.datetime.now(ZoneInfo('Asia/Dubai'))
summary=dict(time=now.isoformat(),counts=load('counts.json'),images=stats.to_dict('index'),GPU=gpu,gru=load('validation.json'),gain=load('gain-stress.json'),cnn=load('cnn-validation.json'),overnight=load('overnight.json'),visual=load('visual.json'),duplicates=load('duplicates.json'),tests=(R/'tests.log').read_text(),gates={k:{s:sum(v['status']==s for v in vals.values()) for s in ['PASS','FAIL','BLOCKED','NOT RUN']} for k,vals in checks.items()})
save(R/'metrics.json',summary)
lines=['# SolarLab pilot','',f'Frozen MVP measured {now.isoformat()} on aymnmohd-zbox. All observations are synthetic.','', '## Daytime power','','Condition | Model | n | MAE pp | RMSE pp | Bias pp | 95% width pp | Coverage','---|---|---:|---:|---:|---:|---:|---:']
for cond,values in {**summary['gru'],'gain +2%':summary['gain']}.items():
    for model,v in values['total'].items():
        lines.append(f"{cond} | {model} | {v['n']} | {v['mae']:.3f} | {v['rmse']:.3f} | {v['bias']:.3f} | {v['width_pp']:.3f} | {v['coverage']:.2%}")
lines+=['','The dry event keeps the nominal power and measurement model. The separate gain shift breaks interval coverage. Frozen bands do not protect against systematic mismatch. No field accuracy or independence across row-days is claimed.','','## Images','','Split | Frames | Crops | Row-days by policy | Excluded instances','---|---:|---:|---:|---:']
for k,v in stats.iterrows():lines.append(f"{k} | {v.frames:.0f} | {v.crops:.0f} | {v.row_days:.0f} | {v.excluded:.0f}")
lines+=['','Two validation layouts share nominal dimensions with training. Image scores use independent geometry jitter and texture seeds.','','Aggregation | Model | n | MAE pp | Bias pp','---|---|---:|---:|---:']
for level,models in {'crop':summary['cnn']['total'],'row-day':summary['cnn']['row_day'],**summary['cnn']['layouts']}.items():
    for k,v in models.items():lines.append(f"{level} | {k} | {v['n']} | {v['mae']:.3f} | {v['bias']:.3f}")
lines+=['','The brightness hypothesis failed. Surface deposition brightened glass, while grid contrast decreased with rising coverage. RTX replay varies across runs. The 20-frame comparison had mean absolute difference 1.38 and maximum 124 on an 8-bit scale.','', '## Overnight intervention','','The observable rule washed rows 1 and 4 on 15 February at 50 Wh per row and 90% charger efficiency. Their next-day export difference includes carryover from prior actions.']
for v in summary['overnight']:lines.append(f"* Row {v['row']} at noon, {v['none_measured_w']:.0f} W without vs {v['night_measured_w']:.0f} W with night cleaning, {v['ac_gain_kwh']:.3f} kWh daily AC gain.")
lines+=['','The 120-day dry seed 100 recovered 786.294 kWh gross and 785.294 kWh net after 1 kWh charging. Identical inspection costs cancel. No optimality claim.','', '## Limitations','','Kinematic replay only. Fixed diffuse dome and ground, uncalibrated texture, clear-sky generation, no real shading or curtailment. Only a single GRU and one CNN. No proof of real-world performance. See the dataset card, per-seed JSON, lighting probe, checks, manifest and decisions for exclusions and assumptions.']
(R/'report.md').write_text('\n'.join(lines))
save(R/'progress.json',dict(stage='MVP evaluated',time=now.isoformat(),expansion='See expansion.json separately',deadline='2026-12-15T23:00:00+04:00'))
