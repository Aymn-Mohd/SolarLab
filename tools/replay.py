"""Build an offline Dubai viewer from paired dev-100 RTX and PV records."""
import argparse
import base64
import io
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pvlib as pv
import yaml
from PIL import Image, ImageDraw, ImageFont

if __package__:
    from .dubai_scene import ROOT, SOURCE, TRACKS
else:
    from dubai_scene import ROOT, SOURCE, TRACKS

CFG = yaml.safe_load(Path('runs/v1/config.yaml').read_text())
PV = CFG['pv']
N = CFG['farm']['panels_per_row']
RATING = N * PV['pdc0_w_per_module']
SAPM = pv.temperature.TEMPERATURE_MODEL_PARAMETERS['sapm']['open_rack_glass_glass']


def ac(dc):
    return pv.inverter.pvwatts(dc, RATING, PV['eta_inv_nom'])


def row_record(day, row, clamps):
    values = day[day.row == row]
    noon, = values[values.time.dt.hour == 12].itertuples()
    eligible = values[values.eligible & (values.time <= noon.time)]
    raw = float((eligible.p_meas_w / eligible.p_pred_w).mean())
    clean = float(pv.pvsystem.pvwatts_dc(noon.poa_wm2, noon.t_cell_c, RATING, PV['gamma_pdc']))
    np.testing.assert_allclose(clean, noon.p_dc_clean_w, rtol=0, atol=1e-9)
    delta = float((ac(clean) - ac(noon.p_meas_w)) / 1000)
    if delta < 0:
        assert noon.p_meas_w >= clean
        clamps.append(dict(time=noon.time.isoformat(), policy=noon.policy, row=row,
                           unclamped_kwh=delta, measured=noon.p_meas_w, clean=clean))
    return dict(row=row, sr=noon.sr_true, est_raw=raw, est=min(1., raw),
                error=raw-noon.sr_true, w=noon.p_meas_w, clean=clean,
                lost=max(0.,delta), model_lost=noon.lost_kwh, dc=noon.p_dc_soiled_w)


def overnight(h):
    events = []
    for row in [1,4]:
        day = h[(h.time.dt.dayofyear==47) & (h.row==row)]
        paired = day.pivot(index='time', columns='policy', values='p_dc_soiled_w')
        assert len(paired)==24 and not paired.isna().any().any()
        gain = float((ac(paired.night)-ac(paired['none'])).sum()/1000)
        noon = day[day.time.dt.hour==12].set_index('policy')
        prev, = h[(h.row==row)&(h.time.dt.dayofyear==46)&(h.time.dt.hour==12)&(h.policy=='night')].itertuples()
        assert noon.loc['night','applied']
        events.append(dict(row=row,before_sr=prev.sr_true,after_sr=noon.loc['night','sr_true'],
            night_measured_w=noon.loc['night','p_meas_w'],none_measured_w=noon.loc['none','p_meas_w'],
            charge_kwh=CFG['policy']['cleaning_wh_per_row']/1000/CFG['policy']['charge_efficiency'],
            ac_gain_kwh=gain))
    return events


def comparison():
    sheet = Image.new('RGB',(1920,574),'#0e2530')
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.truetype('DejaVuSans.ttf',20)
    bold = ImageFont.truetype('DejaVuSans-Bold.ttf',23)
    controls = [('sweep0','Clean control'),(TRACKS[0],'Dust event'),(TRACKS[-1],'Common wash')]
    poses, lights = [], []
    for j,(name,title) in enumerate(controls):
        path = ROOT/name
        a = json.loads((path/'snapshot.json').read_text())
        state = a['states'][1]
        poses.append((a['camera'],json.loads((path/'0008.json').read_text())['pose']))
        lights.append([state[k] for k in ('dni','dhi','elevation','azimuth')])
        sheet.paste(Image.open(path/'0008.png'),(j*640,0))
        draw.text((j*640+20,493),title,fill='#84e4ca',font=bold)
        draw.text((j*640+20,531),f"{a['time'][:10]}   /   SR {state['sr_true']:.2%}   /   {state['p_dc_soiled_w']:.0f} W DC",fill='white',font=font)
    assert poses[0]==poses[1]==poses[2] and lights[0]==lights[1]
    out = io.BytesIO()
    sheet.save(out,'PNG')
    return out.getvalue()


def build(out, external):
    out.mkdir(parents=True, exist_ok=True)
    def asset(name, content, mime):
        if external:
            target = out/'frames'/name
            target.parent.mkdir(exist_ok=True)
            target.write_bytes(content)
            return 'frames/'+name
        return 'data:image/'+mime+';base64,'+base64.b64encode(content).decode()

    h = pd.read_parquet(SOURCE/'hourly.parquet')
    assert set(h.seed)=={100}
    mission = json.loads((SOURCE/'mission.json').read_text())
    events = overnight(h)
    tracks, clamps = [], []
    rates = h[(h.policy=='none')&(h.time.dt.dayofyear==2)&(h.time.dt.hour==12)].sort_values('row')
    model = dict(n=N, rating=PV['pdc0_w_per_module'], gamma=PV['gamma_pdc'], sapm=SAPM,
                 weather=CFG['weather'], soil=CFG['soiling'], rates=(1-rates.sr_true).tolist())
    for name in TRACKS:
        folder = ROOT/name
        snap = json.loads((folder/'snapshot.json').read_text())
        assert json.loads((folder/'render.json').read_text())['count']==58
        policy, k, _ = name.split('-')
        day = h[(h.time.dt.dayofyear==int(k)+1)&(h.policy==policy)]
        time = pd.Timestamp(snap['time'])
        assert time.hour==12 and (day.time==time).sum()==6
        rows = [row_record(day,i,clamps) for i in range(6)]
        for r,s in zip(rows,snap['states'],strict=True):
            np.testing.assert_allclose([r['sr'],r['w'],r['clean']],[s['sr_true'],s['p_meas_w'],s['p_dc_clean_w']],rtol=0,atol=1e-9)
        hours = day[day.row==0].sort_values('time')[['poa_wm2','elevation','azimuth']].values.tolist()
        assert len(hours)==24
        label = policy+(' (after common wash)' if day.wash.all() else '')
        seq = []
        labels = (SOURCE/name/'labels.jsonl').read_text().splitlines()
        assert len(labels)==229
        for i in range(0,229,4):
            l = json.loads(labels[i])
            pose = json.loads((folder/f'{i:04}.json').read_text())['pose']
            assert i==l['frame'] and pose==mission['poses'][i]
            np.testing.assert_allclose(pose,[l['x'],l['y'],l['heading'],l['corridor'],l['seconds']])
            buf = io.BytesIO()
            with Image.open(folder/f'{i:04}.png') as im:
                assert im.size==(640,480)
                im.save(buf,'JPEG',quality=90,optimize=True)
            row = l['corridor']+1
            info = dict(src=asset(f'{name}-{i:04}.jpg',buf.getvalue(),'jpeg'),i=i,x=l['x'],y=l['y'],
                        t=l['seconds'],wh=l['wh'],battery=l['remaining'],row=row)
            if row:
                info.update(rows[row])
            seq.append(info)
        tracks.append(dict(title=f'{label} · {time.date()} noon',frames=seq,rows=rows,hours=hours))
    cmp = comparison()
    (out/'comparison.png').write_bytes(cmp)
    html = Path(__file__).with_name('dubai.html').read_text()
    for token,value in [('TRACKS',tracks),('EVENTS',events),('ROUTE',mission['route']),
                        ('MODEL',model),('COMPARE',asset('comparison.png',cmp,'png'))]:
        html = html.replace('@@'+token+'@@',json.dumps(value,allow_nan=False,separators=(',',':'),ensure_ascii=False))
    audit = dict(tracks=[{k:v for k,v in t.items() if k!='frames'} for t in tracks],clamps=clamps,events=events)
    (out/'readings.json').write_text(json.dumps(audit,indent=2,ensure_ascii=False,allow_nan=False))
    tmp = out/'SolarLab.tmp'
    tmp.write_text(html)
    tmp.replace(out/'SolarLab.html')
    print(out,len(html.encode()),'bytes',len(clamps),'meter clamps')


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--external-frames',action='store_true')
    parser.add_argument('--output',type=Path)
    args = parser.parse_args()
    build(args.output or Path('releases/dubai'+('/external' if args.external_frames else '')),args.external_frames)
