from pathlib import Path
import os,cv2,json,numpy as np,base64
D=Path('data/v85');R=Path(os.environ.get('SOLAR_REPORT_DIR','releases/v0.8.7-review'));R.mkdir(exist_ok=False,parents=True)
def read(p):return json.loads(p.read_text())
def photo(p):
 img=cv2.imread(str(p))
 return 'data:image/jpeg;base64,'+base64.b64encode(cv2.imencode('.jpg',img)[1]).decode()
sections={};pics={}
def table(title,header,rows,caption):
 sections[title]=dict(header=header.split('|'),rows=rows,caption=caption)
turns=read(D/'turns.json')
table('Visual SLAM','Seed|Scene|View|Mode|Tracked %|Longest|Maps|Resets|Lost on turn|Path ratio|ATE m|RPE / m',[[x['seed'],x['case'],x['view'],x['mode'],100*x['tracked'],x['longest'],x['maps'],x['resets'],x['headland_untracked'],x['path_ratio'],x['ate'],x['rpe']] for x in turns],'Plain forward mono tracked 0% on seed 100 and 39.6% on seed 101. Only the 35° v0.7 condition had verified glare alignment. 15 of 32 short ORB-SLAM3 trials passed. Dashes suppress errors for failed tracks. Each turn spans 641 timestamps at 20 Hz. Select the seed and condition to inspect actual images.')
for seed in [100,101]:
 for case in ['plain','service','abrupt','dim']:
  d=D/f'turn-{seed}-{case}';rows=read(d/'frames.json')
  pics[str(seed)+' / '+case]=[[photo(d/k/'rgb'/(r['tag']+'.png')) for k in ['nav','inspection']] for r in rows[::20]]
lidar=sum([read(p) for p in sorted(D.glob('lidar/*/result.json'))],[])
table('Lidar','Seed|Ground|Method|Tracked %|Path m|Truth m|Valid|ATE m|Along m|Across m',[[x['seed'],x['terrain'],x['method'],100*x['tracked'],x['path'],x['gt'],x['valid'],x['ate_m'],x['along_m'],x['across_m']] for x in lidar],'Landmarks, combiners and inverters are present. The motion profile includes pitch and omits roll. Raw and height-filtered (posts) KISS-ICP and FAST-LIO2 (fast). Synthetic spinning lidar at 10 Hz and IMU at 200 Hz. A reported pose does not guarantee accurate travel.')
vpr=[]
for d in sorted(D.glob('vpr/*')):
 for f in sorted(d.glob('*-*.json')):
  x=read(f);vpr.append([d.name,x['model'],x['n'],x['correct'],x['right_row_wrong_position'],x['wrong_row'],100*x['wrr'],100*x['recall_at_1'],75,x['seconds']])
table('Place recognition','Run|Model|Queries|Correct|Right row, far|Wrong row|WRR %|Recall@1 %|Random WRR %|Seconds',vpr,'Random row selection gives 75% wrong-row rate (0.75). Plain and service scenes are separate. Four forward corridors, 0.25 m query offset, 2 m retrieval tolerance. RTX RGB only. Service equipment changes appearance. Near-identical rows remain difficult.')
split=[]
for m in sorted(set(x[1] for x in vpr)):
 for case in ('plain','service'):
  rows=[x for x in vpr if x[1]==m and x[0].endswith('-'+case)]
  assert len(rows)==2
  n=sum(r[2] for r in rows)
  split.append([case,m,n,100*sum(r[3] for r in rows)/n,100*sum(r[5] for r in rows)/n,75])
table('E2 by scene','Scene|Model|Queries|Recall@1 %|WRR %|Random WRR %',split,'Each condition combines two dev seeds. WRR counts queries matched to the wrong corridor. Random selection among four rows gives 0.75 WRR. A correct row alone does not meet the 2 m place criterion.')
ir=read(D/'ir/summary.json')
table('Infrared','Noise K|Height m|False / negatives|Hits at 2, 5, 10, 20, 40 K|Positives each|Local false|Local hits',[[x['sigma'],x['height'] or 'All',str(x['false_alarms'])+' / '+str(x['negatives']),str(x['hits']),x['positive_per_delta'],x['local_false'],str(x['local_hits'])] for x in ir],'Synthetic thermal controls. Left is a negative and right a 10 K hotspot. The local contrast check trades fewer false alarms for missed detections. Thresholds are provisional.')
t=[]
for d in sorted((D/'tiles').iterdir()):
 c=read(d/'comparison.json')['stream']
 for k in ['full','stream']:
  a=read(d/k/'summary.json');g=Path('runs/v85')/(d.name+'-'+k+'.csv')
  peak=max(int(s.split(',')[1]) for s in g.read_text().splitlines())
  t.append([d.name,k,len(a['frames']),max(x['tiles'] for x in a['frames']),*a['p50_p95_ms'],peak,a['rss_kib']/1024,c['mean'] if k=='stream' else None,c['pixel_changes'],c['depth_m']])
table('RTX tiles','Site|Run|Views|Peak tiles|Median ms|P95 ms|GPU MiB|RSS MiB|RGB MAE|Mask Δ px|Depth Δ m',t,'100 rows sampled 2,062 MiB full and 2,066 MiB streamed. Six matched comparisons with 4 m axial clipping and continuous ground. GPU is device-wide sampled usage. Frame timing excludes file compression. Dynamic views replay recorded PhysX poses.')
print(t[:2])
table('Rover','Surface|Distance m|Battery Wh|Wh/m|Meter Wh incl wash|Encoder drift m|Slip p95 m/s|Zero forces|Lift|Penetration|Stalls',[[x[k] for k in ['terrain','meters','wh','wh_per_m','meter_wh','drift_m','slip_p95','zero_force','lift','penetrations','stalls']] for x in read(D/'contact.json')],'v0.8.5 measured 0.01964 Wh/m flat and 0.01952 rolling. Earlier v0.8 lanes measured 0.0262 flat, 0.0323 uphill and 0.0235 downhill. 32 seconds at 120 Hz, logging at 10 Hz. Zero-force counts are wheel samples out of 1,280. Lift and penetration use 10 mm clearance limits. Motor power is estimated.')
pv=[]
for seed in [100,101]:
 p=read(D/f'review-{seed}.json')
 for k,x in p['cases'].items():
  pv.append([seed,k,x['dust_transmission_area_mean'],x['electrical_ratio_ref_hour'],x['dc_wh_day0']/1000,x['wash_recovery_kwh_horizon'],*[next(r['net_kwh'] for r in p['policies'] if r['case']==k and r['mode']==m) for m in ('power','image','fusion')]])
table('PV and cleaning','Seed|Condition|Dust transmission|Reference-hour DC ratio|Day DC kWh|Wash gain kWh|Power net|Image net|Fusion net',pv,'The reference-hour ratio divides instantaneous DC by the same-hour clean DC. Day DC integrates the entire day. Dubai 2023 PVGIS-SARAH3, separate NASA POWER rainfall. Modelled seven-day decisions in kWh. Synthetic image cues and stand-in geometry. The separate particle-to-string check uses the actual farm catalogue.')
(R/'tables.json').write_text(json.dumps(sections,indent=1))
imgs=[photo(D/'ir'/f'view-{x}.png') for x in [0,10]]
html=Path('v85/results.html').read_text().replace('/*DATA*/',json.dumps([sections,pics,imgs]))
(R/'SolarLab-Results.html').write_text(html)
