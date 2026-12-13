from tools.power import *
from PIL import Image,ImageDraw
import base64,io
base=D/'100/dry'
h=pd.read_parquet(base/'hourly.parquet')
d=pd.read_parquet(base/'daily.parquet')
def record(policy,day,row):
    key=(h.time.dt.dayofyear==day+1)&(h.time.dt.hour==12)&(h.row==row)&(h.policy==policy)
    return h[key].iloc[0]
def photo(folder,i):
    buf=io.BytesIO();Image.open(folder/f'{i:04}.png').save(buf,'JPEG',quality=90)
    return 'data:image/jpeg;base64,'+base64.b64encode(buf.getvalue()).decode()
def comparison():
    sheet=Image.new('RGB',(3*480,402),'#101d2c')
    draw=ImageDraw.Draw(sheet)
    for j,(folder,title) in enumerate([('sweep0','Clean control'),('none-45-12','Dust event'),('none-60-12','Common wash')]):
        path=base/folder
        state=json.loads((path/'snapshot.json').read_text())['states'][1]
        sheet.paste(Image.open(path/'0008.png').resize((480,360)),(j*480,0))
        draw.text((j*480+12,370),f"{title}   |   SR {state['sr_true']:.2%}   |   {state['p_dc_soiled_w']:.0f} W DC",fill='white',font_size=16)
    sheet.save(R/'comparison.png')
comparison()
tracks=[]
for policy,day in [('none',45),('night',45),('night',46),('none',60)]:
    folder=base/f'{policy}-{day}-12'
    labels=[json.loads(l) for l in (folder/'labels.jsonl').read_text().splitlines()]
    seq=[]
    for l in labels[::4]:
        i=l['frame'];row=l['corridor']+1
        info=dict(src=photo(folder,i),i=i,x=l['x'],y=l['y'],t=l['seconds'],wh=l['wh'],battery=l['remaining'],row=row)
        if row:
            hr=record(policy,day,row)
            ratio=h[(h.time.dt.normalize()==hr.time.normalize())&(h.time<=hr.time)&(h.row==row)&(h.policy==policy)&h.eligible]
            info.update(sr=hr.sr_true,est=(ratio.p_meas_w/ratio.p_pred_w).mean(),w=hr.p_meas_w,clean=hr.p_dc_clean_w,lost=hr.lost_kwh)
        seq.append(info)
    tracks.append(dict(title=f"{policy} · {labels[0]['time'][:10]} noon",frames=seq))
fig=base/'none-45-12'
mission=json.loads((base/'mission.json').read_text())
ev=[]
for row in [1,4]:
    n=record('night',46,row);b=record('none',46,row);p=record('night',45,row)
    ev.append(dict(row=row,before_sr=p.sr_true,after_sr=n.sr_true,night_measured_w=n.p_meas_w,none_measured_w=b.p_meas_w,charge_kwh=50/900,ac_gain_kwh=float(d[(d.day.dt.dayofyear==47)&(d.row==row)&(d.policy=='night')].gross_kwh.iloc[0])))
save(R/'overnight.json',ev)
html="""<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>SolarLab | Dubai</title>
<style>body{margin:auto;max-width:1080px;padding:4vw;background:#0b1822;color:#edf6f8;font:16px system-ui}h1{letter-spacing:-1px}small,p{color:#afc6ce}main{display:grid;grid-template-columns:2fr 1fr;gap:20px}img{width:100%;border-radius:8px}aside{background:#122937;padding:18px;border-radius:8px}b{color:#76e1ba}button,select{font:inherit;padding:9px;background:#c9eadf;border:0;border-radius:5px}input{width:100%;accent-color:#76e1ba}svg{width:100%;height:140px}article{line-height:1.8} @media(max-width:720px){main{display:block}}</style>
<small>SOLARLAB &nbsp; / &nbsp; DUBAI &nbsp; / &nbsp; DEV 100</small><h1>Rover inspection</h1>
<p>Isaac RTX · kinematic replay · fixed local noon · every fourth frame · synthetic dust</p>
<select id=pick></select> <button id=play>Play</button><p id=clock></p>
<main><div><img id=cam><input type=range id=seek min=0 value=0></div><aside><svg viewBox="-4 -2 22 34"><polyline id=route fill=none stroke="#7394a3" stroke-width=".3"/><circle id=dot r=".85" fill="#76e1ba"/></svg><article id=stats></article></aside></main>
<p>SR estimate uses eligible measured ratios through noon. Lost energy is AC over the selected hour. Mission consumption is battery-side.</p>
<h2>After the 15 February night action</h2><p id=night></p><p>Next-day differences versus no cleaning include earlier actions. Both policies have the same inspection cost. The simulated cleaner charges separately.</p>
<h2>Same camera pose</h2><img id=compare><p>Clean and dusty controls share noon lighting. The wash is on 2 March under that day’s sun.</p>
<script>const data=TRACKS,ev=EVENTS;route.setAttribute('points',ROUTE.map(([x,y])=>[x,30-y]).join(' '));pick.innerHTML=data.map(t=>'<option>'+t.title+'</option>').join('');
function update(){let fs=data[pick.selectedIndex].frames;seek.max=fs.length-1;let f=fs[+seek.value];cam.src=f.src;dot.setAttribute('cx',f.x);dot.setAttribute('cy',30-f.y);clock.textContent='Frame '+f.i+'  ·  '+f.t.toFixed(1)+' s  ·  '+f.wh.toFixed(3)+' Wh used  ·  '+f.battery.toFixed(2)+' Wh remaining';stats.innerHTML=f.row?'<b>Row '+f.row+'</b><br>True SR '+(100*f.sr).toFixed(2)+'%<br>Estimated SR '+(100*f.est).toFixed(2)+'%<br>Measured '+f.w.toFixed(0)+' W DC<br>Clean '+f.clean.toFixed(0)+' W DC<br>Lost '+f.lost.toFixed(3)+' kWh':'Headland · no target row'}
pick.onchange=()=>{seek.value=0;update()};seek.oninput=update;let timer;play.onclick=()=>{if(timer){clearInterval(timer);timer=null;play.textContent='Play'}else{timer=setInterval(()=>{seek.value=(+seek.value+1)%(+seek.max+1);update()},180);play.textContent='Pause'}};night.innerHTML=ev.map(e=>'Row '+e.row+' · '+e.none_measured_w.toFixed(0)+' W without cleaning vs '+e.night_measured_w.toFixed(0)+' W with cleaning at noon · '+(1000*e.charge_kwh).toFixed(1)+' Wh at the meter').join('<br>');compare.src='CMP';update()</script>"""
(R/'replay.html').write_text(html.replace('TRACKS',json.dumps(tracks,allow_nan=False)).replace('EVENTS',json.dumps(ev)).replace('ROUTE',json.dumps(mission['route'])).replace('CMP','data:image/png;base64,'+base64.b64encode((R/'comparison.png').read_bytes()).decode()))
