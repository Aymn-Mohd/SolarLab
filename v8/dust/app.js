import {fastView,combine} from '../../studio/instances.js'
import * as T from 'three'
import {OrbitControls} from 'three/examples/jsm/controls/OrbitControls.js'
import {Dust,defaults,diameter_m} from './engine.mjs'
import {paint} from './material.mjs'
const {site,rocks,photos}=window.inputs,$=k=>document.getElementById(k)
let sim=new Dust(site),play=false,photo=false,history=[],dirty=true,last=0,carry=0,previous=-1
const stage=$('stage'),scene=new T.Scene(),camera=new T.PerspectiveCamera(32,1,.04,140)
const renderer=new T.WebGLRenderer({antialias:true,preserveDrawingBuffer:true})
renderer.setPixelRatio(Math.min(devicePixelRatio,2));stage.prepend(renderer.domElement)
camera.up.set(0,0,1)
const controls=new OrbitControls(camera,renderer.domElement)
controls.minDistance=.5;controls.maxDistance=46;controls.maxPolarAngle=Math.PI*.5
controls.addEventListener('change',()=>dirty=true)
const view=(a,b)=>{camera.position.set(...a);controls.target.set(...b);controls.update();dirty=true}
$('focus').onclick=()=>view([1.72,2.96,1.28],[1.72,6,1])
$('ground').onclick=()=>view([1.9,1.4,1.65],[3.1,4.1,.3])
$('focus').click()
new ResizeObserver(()=>{renderer.setSize(stage.clientWidth,stage.clientHeight);camera.aspect=stage.clientWidth/stage.clientHeight;camera.updateProjectionMatrix();dirty=true}).observe(stage)
const sun=new T.DirectionalLight(0xfff5df),sky=new T.HemisphereLight(0xd9e7ff,0xdecfa9)
scene.add(sun,sky)
scene.background=new T.Color(0x94bfda)
const cube=new T.BoxGeometry(),steel=new T.MeshStandardMaterial({color:0x899298})
function box(group,xyz,size,mat=steel){const m=new T.Mesh(cube,mat);m.position.set(...xyz);m.scale.set(...size);group.add(m);return m}
box(scene,[5,13,-.06],[52,58,.1],new T.MeshStandardMaterial({color:0xc9ab77,roughness:1}))
const ground=new T.Group();scene.add(ground);ground.visible=false
const rockGeo=new T.DodecahedronGeometry(.5,0)
const rockMaterial=new T.MeshStandardMaterial({color:0x866c55,flatShading:true})
for(const r of rocks.rocks){
 const o=new T.Mesh(rockGeo,rockMaterial)
 o.scale.set(r.d,r.d,r.h*2);o.position.set(r.x,r.y,r.z);o.rotation.z=r.x*3;ground.add(o)
}
$('rock').onchange=()=>{ground.visible=$('rock').checked;dirty=true}
const pane=new T.PlaneGeometry(1,1),glass={},cache={}
function texture(a){const t=new T.DataTexture(a,256,512,T.RGBAFormat);t.colorSpace=T.SRGBColorSpace;t.flipY=true;t.generateMipmaps=true;t.minFilter=T.LinearMipmapLinearFilter;t.needsUpdate=true;return t}
const clean=texture(paint(null))
for(const p of site.panels){
 const g=new T.Group();scene.add(g);g.position.set(...p.center);g.rotation.order='ZYX';g.rotation.z=p.yaw_deg*Math.PI/180;g.rotation.x=p.tilt_deg*Math.PI/180
 box(g,[0,0,0],p.size)
 const m=new T.Mesh(pane,new T.MeshStandardMaterial({map:clean,roughness:.52}))
 m.scale.set(p.size[0],p.size[1],1);m.position.z=p.size[2]/2+.0005;g.add(m);glass[p.id]=m
 for(const s of p.supports)box(scene,[...s.xy,s.ground_z+s.length/2],[.07,.07,s.length])
 $('panel').add(new Option(p.id,p.id))
}
$('panel').value='r001_p001'
$('panel').onchange=()=>{history=[];dirty=true;const p=site.panels.find(x=>x.id===$('panel').value);view([p.center[0],p.center[1]-3,1.3],p.center)}
if(fastView)combine(T,scene,o=>o.material===steel)
if(fastView)combine(T,ground,o=>o.material===rockMaterial)
const dots=new T.InstancedMesh(new T.IcosahedronGeometry(diameter_m/2,0),new T.MeshStandardMaterial({color:0xe4ae65}),2048)
dots.frustumCulled=false;scene.add(dots)
const matrix=new T.Matrix4()
function draw(){
 const s=sim.state,r=sim.read(),el=sim.c.elev*Math.PI/180,az=site.sun.azimuth*Math.PI/180
 let n=0
 for(const b of s.air)if(b.id%4===0)dots.setMatrixAt(n++,matrix.makeTranslation(b.x,b.y,b.z))
 dots.count=n;if(n)dots.instanceMatrix.needsUpdate=true
 sun.position.set(Math.cos(el)*Math.sin(az),Math.cos(el)*Math.cos(az),Math.sin(el))
 sun.intensity=2.35*r.direct/site.sun.dni;sky.intensity=1.45*r.diffuse/site.sun.dhi
 const light=r.diffuse>0?.35+.65*r.direct/site.sun.dni:.025
 scene.background.set(0x94bfda).multiplyScalar(light)
 for(const [i,p] of sim.panels.entries()){
  const id=p.id,kg=r.panels[id].kg,m=glass[id].material
  if(!kg){m.map=clean;continue}
  let c=cache[id]
  if(!c||c.kg!==kg){
   const a=paint(sim.transmission(p),i)
   if(c){c.tex.image.data=a;c.kg=kg;c.tex.needsUpdate=true}
   else c=cache[id]={kg,tex:texture(a)}
  }
  m.map=c.tex
 }
 renderer.render(scene,camera)
 $('badge').textContent='Live · '+r.seconds.toFixed(2)+' s　/　'+r.alive.toLocaleString()+' airborne'
 stats(r,s.bins);previous=r.tick
}
function stats(r,bins){
 const id=$('panel').value,p=r.panels[id],row=+id.slice(1,4)
 const g=x=>(x*1000).toFixed(2)+' g'
 const dict={['DC · '+id]:p.dc.toFixed(1)+' W','Transmission':(100*p.tr).toFixed(2)+'%','Electrical SR':p.sr===null?'Dark':(100*p.sr).toFixed(2)+'%','On this panel':g(p.kg),['Row '+row+' DC']:(r.rows[row].dc/1000).toFixed(2)+' kW','Farm AC':(r.ac/1000).toFixed(2)+' kW','Direct normal':r.direct.toFixed(0)+' W/m²','AC energy':r.wh.toFixed(1)+' Wh'}
 $('stats').innerHTML=Object.entries(dict).map(([k,v])=>'<div><small>'+k+'</small><strong>'+v+'</strong></div>').join('')
 $('mass').innerHTML=Object.entries({Emitted:r.emitted,Airborne:r.air,Retained:r.retained,Ground:r.ground,Outflow:r.outflow,Washed:r.washed}).map(([k,v])=>'<div><small>'+k+'</small><b>'+g(v)+'</b></div>').join('')
 const m=$('map').getContext('2d');m.fillStyle='#254867';m.fillRect(0,0,16,32)
 bins[id]?.area.forEach((v,i)=>{m.fillStyle='rgba(247,190,104,'+Math.min(1,1-Math.exp(-v*512*4/2.583)) +')';m.fillRect(i%16,31-Math.floor(i/16),1,1)})
 if(!photo){
  if(history.at(-1)?.[0]!==r.tick)history.push([r.tick,p.dc,p.clean]);else history[history.length-1]=[r.tick,p.dc,p.clean]
  if(history.length>600)history.shift()
  const c=$('chart').getContext('2d');c.clearRect(0,0,850,100)
  const lo=Math.max(0,Math.min(...history.map(x=>x[1]))-12),hi=Math.max(...history.map(x=>x[2]))+12
  for(const j of [2,1]){
   c.strokeStyle=j===1?'#87e6cf':'#f7c56c';c.lineWidth=3;c.beginPath()
   for(const a of history)c.lineTo(845*(a[0]-history[0][0])/Math.max(180,r.tick-history[0][0]),97-94*(a[j]-lo)/(hi-lo))
   c.stroke()
  }
 }
}
function option(id,title,min,max,step,value,live=true){
 const label=document.createElement('label');label.className='option';label.innerHTML=title+'<output id="'+id+'Val"></output><input aria-label="'+title+'" type=range id="'+id+'" min="'+min+'" max="'+max+'" step="'+step+'" value="'+value+'">'
 $(live?'sliders':'source').append(label)
 const el=$(id);el.oninput=()=>{$(id+'Val').textContent=el.value;if(live){sim.update({[id]:+el.value});dirty=true}}
 $(id+'Val').textContent=el.value
}
option('wind','East wind · m/s',-2,2,.01,.18)
option('cross','North wind · m/s',-2,2,.01,0)
option('retention','Stick probability',0,1,.01,.88)
option('aod','Additional aerosol depth',0,1.5,.01,0)
option('cloud','Cloud beam loss',0,1,.01,0)
option('elev','Elevation · degrees',-10,90,.1,51.2)
option('count','Representatives',0,8192,256,4096,false)
option('weight','Grains per representative',10000,500000,10000,220000,false)
function sync(){
 for(const [key,value] of Object.entries(sim.c))if($(key)){$(key).value=value;$(key+'Val').textContent=(+value.toFixed(3)).toString()}
 dirty=true
}
function playing(v){play=v;$('play').textContent=play?'Pause':'Play'}
$('play').onclick=()=>playing(!play)
$('step').onclick=()=>{playing(false);sim.step();dirty=true}
function restart(c){sim=new Dust(site,c);history=[];carry=0;previous=-1;sync();playing(false);$('notice').textContent=''}
$('restart').onclick=()=>restart({...sim.c,count:+$('count').value,weight:+$('weight').value})
$('reset').onclick=()=>restart({})
$('wash').onclick=()=>{sim.wash();dirty=true}
$('night').onclick=()=>{sim.update({elev:-5});sync()}
$('noon').onclick=()=>{sim.update({elev:site.sun.elevation});sync()}
$('clear').onclick=()=>{sim.update({cloud:0,aod:0});sync()}
function download(name,txt){
 const link=document.createElement('a');link.href=URL.createObjectURL(new Blob([txt],{type:'application/json'}));link.download=name+'.json';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),2000)
}
$('save').onclick=()=>download('dust-checkpoint',sim.save())
$('file').onchange=async e=>{try{
 const file=e.target.files[0];if(file.size>16000000)throw Error('Oversized state')
 const next=Dust.restore(site,await file.text());next.read();sim=next;history=[];carry=0;sync();playing(false);$('notice').textContent='Checkpoint restored'
}catch(err){$('notice').textContent='Could not restore this state'}e.target.value=''}
$('export').onclick=()=>download('SolarLab-dust',JSON.stringify(photo?photos[$('shot').value].record:{profile:site.layout_sha256,config:sim.c,summary:sim.read(),bins:sim.state.bins,events:sim.state.events,air:sim.state.air,history,panel:$('panel').value}))
for(const [k,a] of Object.entries(photos))$('shot').add(new Option(a.title,k))
function show(){
 const a=photos[$('shot').value];$('photo').src=a.img;$('badge').textContent='Isaac RTX · '+a.title;stats(a.record.metrics,a.record.bins)
}
$('shot').onchange=show
for(const [key,inc] of [['next',1],['back',-1]])$(key).onclick=()=>{const sel=$('shot');sel.selectedIndex=(sel.selectedIndex+inc+sel.length)%sel.length;show()}
function mode(r){
 photo=r;playing(false);$('photo').hidden=$('film').hidden=!r;$('tools').hidden=$('orbit').hidden=$('below').hidden=r
 $('live').classList.toggle('active',!r);$('rtx').classList.toggle('active',r)
 document.querySelectorAll('aside input,aside button,aside select').forEach(el=>el.disabled=r)
 if(r){$('panel').value='r001_p001';show()}else{history=[];dirty=true}
}
$('live').onclick=()=>mode(false);$('rtx').onclick=()=>mode(true)
function loop(t){
 if(play){
  carry+=Math.min(100,t-last)*.03*+$('speed').value
  while(carry>=1){
   sim.step();carry--
   if(sim.state.tick>=180&&!sim.state.air.length){playing(false);carry=0;break}
  }
  dirty=true
 }
 if(!photo&&dirty){draw();dirty=false}
 last=t;requestAnimationFrame(loop)
}
sync();playing(true);requestAnimationFrame(loop)
