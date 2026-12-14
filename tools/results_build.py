from pathlib import Path
import json
root=Path(__file__).resolve().parents[1]
d=root/'releases/results-05'
src=(root/'runs/v5/results/view.json').read_text()
html=Path(__file__).with_name('results_view.html').read_text()
assert html.count('__RESULTS__')==1
(d/'SolarLab-Results.html').write_text(html.replace('__RESULTS__',src))
import base64,cv2,numpy as np
x=json.loads(src)
def thumb(url):
    frame=cv2.imdecode(np.frombuffer(base64.b64decode(url.split(',')[1]),np.uint8),1)
    return 'data:image/jpeg;base64,'+base64.b64encode(cv2.imencode('.jpg',cv2.resize(frame,(288,216),interpolation=cv2.INTER_AREA))[1]).decode()
small=dict(gt=x['vision']['gt'],est=x['vision']['est'],rgb=[thumb(x['vision']['rgb'][i]) for i in [1,7,13,20,30,39]],ir=[])
for i in [2,14]:
    small['ir'].append([{k:p[k] for k in ['contrast','hit','img']} for p in x['ir']['views'][i]['items']])
preview="""<!doctype html><meta charset="utf-8">
<style>
*{box-sizing:border-box}body{margin:0;font:14px/1.45 var(--font-sans,system-ui);color:var(--foreground);--a:#109d86;--b:#dd8036}h3{font-size:16px;margin:0 0 5px}p{margin:4px 0 10px}small{font-size:12px;color:var(--muted-foreground)}.two{display:grid;grid-template-columns:1fr 1fr;gap:12px;align-items:center}img,svg{display:block;width:100%;border-radius:9px}svg{background:#10222d}section{margin:0 0 16px;border-bottom:1px solid var(--border);padding-bottom:12px}input{accent-color:var(--a);width:100%;margin:5px 0}button{padding:5px 10px;cursor:pointer;color:inherit;font:inherit;border-radius:8px;border:1px solid var(--border);background:transparent}button.on{background:#147966;color:white}b{font-weight:600}.ir{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}.ir img{width:100%;max-width:155px}.sample{display:flex;align-items:center;gap:10px}.choices{display:flex;gap:5px;flex-wrap:wrap;margin:8px 0 12px}.fig{display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-top:5px}.mini{height:11px;border-radius:4px;background:var(--secondary);margin-top:6px}.mini div{height:100%;border-radius:4px;background:var(--b)}.pass{color:var(--a)}.fail{color:var(--b)}@media(max-width:590px){.sample{display:block}.ir img{max-width:100%}.two{gap:6px}body{font-size:13px}button{padding:4px 7px}}
</style>
<section><h3>Rover camera and estimated route</h3><small>Seed 100 · Isaac RTX · RGB-D optical flow · 1.284 m trajectory error</small>
<div class="two" style="margin-top:9px"><img id="rgb" alt="Recording from the rover"><svg id="path" viewBox="0 0 288 216" aria-label="Estimated and true path"></svg></div>
<div class="fig"><small id="label"></small><b><span class="pass">━ Ground truth</span>　<span class="fail">┅ Estimate</span></b></div>
<input type="range" min="0" max="5" value="1" aria-label="Select recorded pose" id="pos">
<div class="fig"><b>Lidar SLAM · KISS-ICP</b><span>2.884 m trajectory error</span></div>
<svg viewBox="0 0 600 55" style="margin-top:6px"><path d="M20 17H580" stroke="#61e0bd" stroke-width="5"/><circle cx="580" cy="17" r="5" fill="#61e0bd"/><path d="M20 38h.59" stroke="#ffb764" stroke-width="6" stroke-linecap="round"/><text x="32" y="43" fill="#ffb764" font-family="system-ui" font-size="15">Estimated 0.010 m</text><text x="480" y="43" fill="#61e0bd" font-family="system-ui" font-size="15">True 9.75 m</text></svg>
<small>Net movement from the same starting point. The lidar tracker lost nearly all motion.</small></section>
<section><h3>IR hotspot detection</h3><small>Change the injected temperature rise · 800 W/m² · Same reference scale</small>
<div id="choices" class="choices"></div><div class="ir" id="ir"></div>
<p id="note"></p><small>Recorded thermal crops · Alarm above 1 K measured contrast · 184/200 detections and 0/40 false alarms across two synthetic layouts.</small></section>
<h3>Wrong-row matches</h3>
<div class="two"><div>Pure rows · <b>77.9%</b><div class="mini"><div style="width:77.86%"></div></div></div><div>With landmarks · <b>4.5%</b><div class="mini"><div style="width:4.5%;background:var(--a)"></div></div></div></div>
<small>1,400 queries per scene type · Thumbnail matching with simplified landmarks</small>
<script>
const d=__SMALL__,el=k=>document.getElementById(k);
function move(){
 let index=Number(el('pos').value),i=[1,7,13,20,30,39][index];
 el('rgb').src=d.rgb[index];el('label').textContent='Pose '+(i+1)+' of 40';
 let s='',map=([x,y])=>[144+(x-11.914)*26,108-(y-6)*26];
 for(let x=14;x<288;x+=26)s+='<path stroke="#233e48" d="M'+x+' 0v216"/>';
 for(let y=4;y<216;y+=26)s+='<path stroke="#233e48" d="M0 '+y+'h288"/>';
 for(let [z,c,h] of [[d.gt,'#61e0bd',''],[d.est,'#ffb764','6 4']]){
 let [x,y]=map(z[i]);s+='<polyline stroke-width="3" fill="none" stroke="'+c+'" stroke-dasharray="'+h+'" points="'+z.map(v=>map(v).join(',')).join(' ')+'"/><circle cx="'+x+'" cy="'+y+'" r="5" stroke="#10222d" stroke-width="2" fill="'+c+'"/>'
 }
 el('path').innerHTML=s
}
el('pos').oninput=move;move();
function thermal(i){
 el('choices').innerHTML=[0,2,5,10,20,40].map((v,j)=>'<button class="'+(i===j?'on':'')+'" data-index="'+j+'">'+(v?'+'+v+' K':'Control')+'</button>').join('');
 document.querySelectorAll('button').forEach(b=>b.onclick=()=>thermal(+b.dataset.index));
 el('ir').innerHTML=d.ir.map((v,j)=>{let k=v[i];return '<div class="sample"><img src="'+k.img+'" alt="Thermal crop"><div><b>'+(j?40:10)+' m</b><br><b class="'+(k.hit||!i?'pass':'fail')+'">'+(k.hit?'Detected':i?'Missed':'No alarm')+'</b><br>'+k.contrast.toFixed(2)+' K</div></div>'}).join('');
 el('note').textContent=['Neither clean control triggered an alarm.','The same 2 K hotspot falls below the alarm threshold at 40 m.','Both views trigger an alarm. The 40 m signal is just above threshold.','Both views trigger an alarm.','Both views trigger an alarm.','Both views trigger an alarm.'][i]
}
thermal(1)
</script>"""
(d/'preview.html').write_text(preview.replace('__SMALL__',json.dumps(small,separators=(',',':'))))
