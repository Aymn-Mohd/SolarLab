from solar.core import *
R=Path('runs/v3');D=Path('data/v3');home=D/'SolarLab-0.3'
full='--full' in sys.argv
load=lambda f:json.loads((R/f).read_text())
power=load('heldout.json');fuse=load('fusion_eval.json');gates=load('gates.json')
a=pd.read_csv(home/'sequences.csv')
policy=pd.read_csv(R/'policy_means.csv')
comparisons=pd.read_csv(R/'paired.csv')
extra=pd.read_parquet(D/'sensitivity.parquet')
measurements=list(Path('runs/v1').glob('extra-*.csv'))
readings=[pd.read_csv(p,header=None) for p in measurements if p.stat().st_size]
summary=dict(timestamp=pd.Timestamp.now(tz='Asia/Dubai').isoformat(),sequences=len(a),frames=int(a.frames.sum()),crops=int(a.crops.sum()),excluded=int(a.excluded.sum()),gpu_extra_peak_mib=int(max(x[1].max() for x in readings)),extra_samples=sum(len(x) for x in readings),engineering=sum(v['category']=='engineering' for v in gates.values()),research_failures=[k for k,v in gates.items() if v['status']=='FAIL' and v['category']=='research'])
write(R/'summary.json',summary)
lines=['# SolarLab 0.3 | Synthetic experiment report','',summary['timestamp'],'','The original benchmark is preserved. All intervention costs, dust and weather are simulated. The engineering gates and research targets are reported separately. This is a pre-hardware result.','','## Electrical estimates','','Each cell has 6,000 non-reference row-days from 10 unseen CPU seeds. Width is the full symmetric 95% interval. Rates and biases use only past and current readings.','', 'Case | Model | MAE pp | RMSE pp | Bias pp | Width pp | Coverage','---|---|---:|---:|---:|---:|---:']
for key,data in power.items():
    for model,m in data['total'].items():
        lines.append(f"{key} | {model} | {m['mae']:.3f} | {m['rmse']:.3f} | {m['bias']:.3f} | {m['width_pp']:.3f} | {m['coverage']:.2%}")
lines+=['','The earlier +2% gain probe produced 0.66% GRU coverage. Here reference normalization removes common drift but cannot separate a persistent row scale error from deposition. Meter gain and drift again invalidate intervals. Missing readings also push GRU coverage below 90%. Measure baseline mismatch before transferring bands.','','## Image fusion','','The following noon-only fit uses two training layouts, one calibration layout and two validation layouts. 09:00 and 15:00 use the calibration layout at withheld hours.','', 'Condition | Estimate | Row-hours | MAE pp | Coverage','---|---|---:|---:|---:']
for key,data in fuse.items():
    for model,m in data.items():lines.append(f"{key} | {model} | {m['n']} | {m['mae']:.3f} | {m['coverage']:.2%}")
lines+=['','Under the initial noon model, lighting changes induced correlated errors. The fusion band is too narrow. The original decreasing-brightness hypothesis also failed. Light dust brightens dark glass. The prior five-level contrast and coverage tests passed. No recalibration based on held-out performance.']
if full:
    lines+=['','### Secondary multi-hour fit','','The predeclared follow-up trained over all eight dates and three hours with hour-specific calibration. Same layouts as before. This is descriptive.','', 'Group | Model | n | MAE pp | Coverage','---|---|---:|---:|---:']
    for v in pd.read_csv(R/'grid.csv').itertuples():
        coverage=f'{v.coverage:.2%}' if pd.notna(v.coverage) else 'n/a'
        lines.append(f'{v.group} | {v.model} | {v.n} | {v.mae:.3f} | {coverage}')
lines+=['','## Policy comparison','','Mean incremental meter-adjusted kWh over 120 days, 50 paired seeds per cell. Smaller differences are not automatically meaningful.','', 'Policy | 40 rows | 100 rows | Constrained 40 | Constrained 100','---|---:|---:|---:|---:']
for name in sorted(policy.policy.unique()):
    x=policy[(policy.variant=='default')&(policy.policy==name)].sort_values('rows')
    y=extra[extra.policy==name].groupby('rows').net_kwh.mean()
    lines.append(name+' | '+' | '.join(f'{z:.2f}' for z in [*x.net_kwh,*y]))
lines+=['','Constrained columns are an exploratory 70 Wh follow-up. The original tight setting cannot accommodate 90 Wh charging in 1,800 seconds. Its zero-cleaning result remains in policy_means.csv.','', 'Policy minus threshold | Rows | Mean kWh | Adjusted 98.75% paired interval','---|---:|---:|---:']
for row in comparisons.query("variant=='default' and scale=='kWh' and a in ['planner','weekly','risk','gru']").itertuples():
    lines.append(f'{row.a} | {row.rows} | {row.mean:.2f} | [{row.lo9875:.2f}, {row.hi9875:.2f}]')
lines+=['','Patrol value includes travel, service, charging and displaced cleaning. Weekly patrols were inconclusive at 40 rows and costly at 100. This does not prove all inspection policies are harmful. No physical inspection accuracy was measured.','', 'Only the 7-day, four-row fixture was solved exactly. Every seed enumerated 4,096 schedules. For planner minus threshold the adjusted capture interval crosses the lower equivalence margin of −0.005, hence an inconclusive equivalence test. A seven-day horizon gives the weekly arm no actionable patrol night. The 40/100-row fully clean relaxation is not an attainable optimum. There is no full-plant optimality claim.','','## Evidence','','3,006,720 original hourly row records and 125,280 daily records from 29 pilot layouts. The new 100 plant shards add 20,160,000 hourly threshold row records and 3,300 separate policy summaries including sensitivity and small fixtures.','',f"{len(a)} sequences, {a.frames.sum():,} frames, {a.crops.sum():,} usable crops, {a.excluded.sum():,} rejected visible instances. All joins and file integrity checks must pass before release.",'','Split | Layouts | Frames | Crops | Row-state-hours by policy','---|---:|---:|---:|---:']
for k,g in a.groupby('split'):lines.append(f"{k} | {g.seed.nunique()} | {g.frames.sum()} | {g.crops.sum()} | {g.row_days.sum()}")
lines+=['','Rows, repeated views and times share state. Read the dataset card for actual independence. The extra render runs sampled peak GPU usage of '+str(summary['gpu_extra_peak_mib'])+' MiB. Raw RTX images are not bit-exact across executions. The 20-frame repeated pilot had mean absolute pixel difference 1.38 and maximum 124.','',f"Engineering checks {summary['engineering']}. Research misses are retained in gates.json. See HARDWARE.md for the remaining physical measurements."]
(R/'report.md').write_text('\n'.join(lines)+'\n')
