import * as T from 'three'
import {OrbitControls} from 'three/addons/controls/OrbitControls.js'
import {paint} from '../v8/dust/material.mjs'
import {experiment} from './weather.mjs'
const $=id=>document.getElementById(id),{parks,textures,ref}=window.inputs
const labels={dubai:'Dubai · Fixed south',tracker:'Desert · Tracking',europe:'Grassland · 2P',agrisolar:'Agrisolar · Crops'}
const V=(...v)=>new T.Vector3(...v),rad=Math.PI/180
const renderer=new T.WebGLRenderer({antialias:true,preserveDrawingBuffer:true})
renderer.setPixelRatio(Math.min(1.5,devicePixelRatio));$('view').append(renderer.domElement)
const cam=new T.PerspectiveCamera(57,1,.025,280);cam.up.set(0,0,1)
const controls=new OrbitControls(cam,renderer.domElement);controls.maxDistance=95;controls.maxPolarAngle=1.56
new ResizeObserver(()=>{const w=$('view').clientWidth,h=$('view').clientHeight;renderer.setSize(w,h,false);cam.aspect=w/h;cam.updateProjectionMatrix()}).observe($('view'))
let dirty=[],lastTick=-1
let scene,site,layout,sim,robot,sun,points,modules,hour,route,mode='orbit',running=false,time=0,d=0,wh=0,energy=0,log=[],pulse=false,rate=0
const select=(id,values,names={})=>{let prior=$(id).value;$(id).replaceChildren(...values.map(v=>new Option(names[v]||v,v)));if(values.map(String).includes(prior))$(id).value=prior}
const unique=a=>Array.from(new Set(a))
const all=Object.values(parks)
select('park',unique(all.map(l=>l.preset)),labels)
function filter(){
 const options=all.filter(l=>l.preset===$('park').value)
 select('seed',unique(options.map(l=>l.seed)))
 select('stage',unique(options.filter(l=>l.seed==+$('seed').value).map(l=>l.stage)))
 $('stage').disabled=options[0].preset!=='agrisolar'
 load()
}
function mesh(g,color){return new T.Mesh(g,new T.MeshStandardMaterial({color}))}
function setup(){
 if(scene)scene.traverse(o=>{o.geometry?.dispose();for(const k of ['map','normalMap','roughnessMap'])o.material?.[k]?.dispose();o.material?.dispose()})
 scene=new T.Scene()
 const sky=layout.preset==='europe'?0xb2c4ca:0xa6d5ed
 scene.background=new T.Color(sky);scene.fog=new T.FogExp2(sky,.009)
 const hemi=new T.HemisphereLight(0xeaf7ff,0xb59c7b,1.8);hemi.position.set(0,0,1);scene.add(hemi)
 sun=new T.DirectionalLight(0xfff2db,2);scene.add(sun)
 const tex=textures[layout.preset+'-'+layout.seed],b=tex.bounds
 const floor=new T.PlaneGeometry(b[2]-b[0],b[3]-b[1],128,128)
 const pos=floor.attributes.position
 for(let j=0;j<129;j++)for(let i=0;i<129;i++)pos.setZ(j*129+i,tex.z[(128-j)*129+i])
 floor.computeVertexNormals()
 const mat=new T.MeshStandardMaterial({roughness:1})
 for(const [k,v] of Object.entries({map:'color',normalMap:'normal',roughnessMap:'rough'})){
  mat[k]=new T.TextureLoader().load(tex[v]);if(k==='map')mat[k].colorSpace=T.SRGBColorSpace
 }
 const ground=new T.Mesh(floor,mat);ground.position.set((b[2]+b[0])/2,(b[3]+b[1])/2,0);scene.add(ground)
 const parts=[],leaves=[],panels=[]
 const obj=new T.Object3D()
 function add(pool,c,size,color,yaw=0,tilt=0){
  obj.position.fromArray(c);obj.scale.fromArray(size);obj.rotation.set(tilt*rad,0,yaw*rad,'ZYX');obj.updateMatrix()
  pool.push([obj.matrix.clone(),new T.Color(color)])
 }
 for(const p of site.catalogue){
  const [x,y,z]=p.center,[w,h,t]=p.size
  if(['road','lane'].includes(p.kind))continue
  if(p.kind==='crop'){
   const wheat=(p.crop||p.species)==='wheat',gold=layout.stage==='harvested'||wheat&&layout.stage==='mature'
   for(let j=0;j<6;j++)add(leaves,[x+.21*w*Math.cos(j*2.4),y+.21*h*Math.sin(j*2.4),z],[w*.46,h*.42,t],gold?0xcda949:(p.crop||p.species)==='vine'?0x38612e:0x73a342,j*137,wheat?3:19)
   continue
  }
  if(p.kind==='panel'){
   add(panels,p.center,p.size,0xffffff,p.yaw_deg,p.tilt_deg)
   for(const f of p.supports||[])add(parts,[...f.xy,f.ground_z+f.length/2],[.075,.075,f.length],0xbfc1bd)
  }else if(p.kind==='fence'){
   for(let i=0;i<4;i++)add(parts,[x,y,z+t*(i/3-.5)],[w,h,.038],0x989c9b,p.yaw_deg)
   add(parts,[x,y,z],[.06,.06,t],0xa6a6a2)
  }else add(parts,p.center,p.size,({gate:0x28685a,irrigation:0x202f33,landmark:0xe98526})[p.kind]||0xc5c8bc,p.yaw_deg,p.tilt_deg)
 }
 function group(pool,geom,material=new T.MeshStandardMaterial()){
  const m=new T.InstancedMesh(geom,material,pool.length)
  pool.forEach(([a,c],i)=>{m.setMatrixAt(i,a);m.setColorAt(i,c)})
  scene.add(m);return m
 }
 group(parts,new T.BoxGeometry());group(leaves,new T.SphereGeometry(.5,7,5))
 dirty=[];lastTick=-1
 for(const i of sim.site.injection){
  const canvas=document.createElement('canvas')
  canvas.width=128;canvas.height=256
  const map=new T.CanvasTexture(canvas);map.colorSpace=T.SRGBColorSpace
  const coating=new T.Mesh(new T.PlaneGeometry(),new T.MeshStandardMaterial({map,roughness:.48}))
  coating.applyMatrix4(panels[i][0]);coating.translateZ(sim.panels[i].t/2+.0005)
  scene.add(coating);dirty.push({i,canvas,map})
 }
 const grid=document.createElement('canvas');grid.width=256;grid.height=512
 const g=grid.getContext('2d');g.fillStyle='white';g.fillRect(0,0,256,512);g.fillStyle='#678599'
 for(let j=0;j<12;j++){g.fillRect(0,j*512/12,256,2);g.fillRect(j*256/6,0,2,512)}
 modules=group(panels,new T.BoxGeometry(),new T.MeshStandardMaterial({map:new T.CanvasTexture(grid),roughness:.34}))
 robot=new T.Group();scene.add(robot)
 const body=mesh(new T.BoxGeometry(.7,.45,.2),0xe68419);body.position.z=.25;robot.add(body)
 for(const x of [-.22,.22])for(const y of [-.26,.26]){
  const w=mesh(new T.CylinderGeometry(.13,.13,.08,20),0x242527);w.position.set(x,y,.13);robot.add(w)
 }
 const geom=new T.BufferGeometry();geom.setAttribute('position',new T.BufferAttribute(new Float32Array(4096*3),3))
 points=new T.Points(geom,new T.PointsMaterial({color:0xe4c698,size:.018}));points.frustumCulled=false;scene.add(points)
 route=layout.poses.map(a=>new T.Matrix4().set(...a.flat()))
}
function load(){
 layout=parks[$('park').value+'-'+$('seed').value+'-'+$('stage').value]
 hour=layout.power?.find?.(r=>r.hour===+$('hour').value)
 const catalogue=layout.catalogue.map(p=>{let a=hour?.panel_poses?.[p.id];return a?{...p,center:a.slice(0,3),yaw_deg:a[3],tilt_deg:a[4]}:p})
 site={...layout,catalogue}
 const h=+$('hour').value
 const solar=layout.sky[h]
 sim=experiment(site,{...ref,reference_am:solar.am,sun:solar},{cloud:+$('cloud').value/100,aod:+$('aod').value,wind:+$('wind').value})

 time=d=wh=energy=0;running=pulse=false;log=[];setup();view('orbit');weather();sample()
 $('run').textContent='Drive'
 $('spec').textContent=sim.panels.length+' modules · '+layout.terrain+' · '+layout.length.toFixed(1)+' m lane'
}
function view(name){
 mode=name;controls.enabled=mode==='orbit'||mode==='closeup'
 for(const id of ['orbit','chase','nav','closeup'])$(id).classList.toggle('active',id===name)
 if(mode==='orbit'){
  const [x,y,X,Y]=layout.bounds;controls.target.set((X+x)/2,(Y+y)/2,1)
  cam.position.copy(controls.target).add(V(.52,-.93,.8).multiplyScalar(Math.max(X-x,Y-y)))
 }else if(mode==='closeup'){
  const p=sim.panels[sim.site.injection[1]??sim.site.injection[0]]
  controls.target.set(p.x,p.y,p.z);cam.position.copy(controls.target).add(V(...p.n).multiplyScalar(3)).add(V(.4,-1,1))
 }
 if(controls.enabled)controls.update()
}
function weather(){
 const cloud=+$('cloud').value/100,aod=+$('aod').value,wind=+$('wind').value
 sim.update({cloud,aod,wind})
 for(const [k,u] of Object.entries({hour:':00',wind:' m/s',cloud:'%',aod:'',speed:' m/s'}))$(k+'V').value=$(k).value+u
 scene.fog.density=.009+aod*.056
}
function sample(){
 const r=sim.read(),h=hour||{}
 const beam=r.direct/Math.max(ref.sun.dni,.001)
 const dc=r.watts
 rate=r.ac
 const sr=sim.site.injection.map(i=>r.panels[sim.panels[i].id].tr).reduce((a,b)=>a+b,0)/sim.site.injection.length
 for(const [id,v] of Object.entries({dc:(dc/1000).toFixed(2)+' kW',energy:energy.toFixed(2)+' Wh',mass:(1000*r.retained).toFixed(2)+' g',sr:(sr*100).toFixed(2)+'%',mission:wh.toFixed(3)+' Wh'}))$(id).textContent=v
 const sun=sim.site.sun;sunlight(sun,beam)
 sim.panels.forEach((p,i)=>modules.setColorAt(i,new T.Color(.018,.052,.103).lerp(new T.Color(.73,.52,.3),1-r.panels[p.id].tr)))
 if(lastTick<0||sim.state.tick-lastTick>=6||sim.state.tick===lastTick||!pulse){
  for(const {i,canvas,map} of dirty){
   const p=sim.panels[i],bin=sim.state.bins[p.id]
   if(lastTick>=0&&map.userData.mass===r.panels[p.id].kg)continue
   const bytes=paint(sim.transmission(p),i,128,256)
   canvas.getContext('2d').putImageData(new ImageData(new Uint8ClampedArray(bytes.buffer),128,256),0,0)
   map.userData.mass=r.panels[p.id].kg;map.needsUpdate=true
  }
  lastTick=sim.state.tick
 }
 if(modules.instanceColor)modules.instanceColor.needsUpdate=true
 const a=points.geometry.attributes.position
 sim.state.air.forEach((b,i)=>a.setXYZ(i,b.x,b.y,b.z));a.needsUpdate=true;points.geometry.setDrawRange(0,sim.state.air.length)
 const light=Object.values(h.crop_light||{}).map(x=>x.fraction)
 $('note').textContent='Mean SR for '+sim.site.injection.length+' exposed modules. '+d.toFixed(1)+' m travelled. '+(light.length?'Clear-sky crop light '+(Math.min(...light)*100).toFixed(0)+'–'+(Math.max(...light)*100).toFixed(0)+'% of open field.':'')+' Live 570 W/module proxy · '+(rate/1000).toFixed(2)+' kW AC · separate 550 W shade study '+((h.ac_w??0)/1000).toFixed(2)+' kW AC.'
 log.push({row_w:Object.fromEntries(Object.entries(r.rows).map(([k,v])=>[k,v.dc])),panel_w:Object.fromEntries(Object.entries(r.panels).map(([k,v])=>[k,v.dc])),seed:layout.seed,park:layout.preset,hour:+$('hour').value,elapsed_s:time,distance_m:d,wh,ac_wh:energy,ac_w:rate,dc_w:dc,transmission:sr,retained_kg:r.retained,cloud:sim.c.cloud,aod:sim.c.aod,wind:sim.c.wind})
}
function sunlight(s,b){
 sun.position.set(s.east,s.north,s.up);sun.intensity=2.2*b
 const light=Math.max(0,Math.min(1,s.up*3))
 scene.children[0].intensity=.05+1.75*light
 scene.background.set(layout.preset==='europe'?0xb2c4ca:0xa6d5ed).multiplyScalar(.02+light*(1-.35*sim.c.cloud))
 scene.fog.color.copy(scene.background)
}
for(const k of ['park','seed','stage'])$(k).onchange=filter
for(const k of ['cloud','aod','wind','speed'])$(k).oninput=()=>{weather();sample()}
for(const k of ['orbit','chase','nav','closeup'])$(k).onclick=()=>view(k)
$('hour').oninput=load;$('reset').onclick=load
$('pulse').onclick=()=>{if(sim.state.issued>=sim.c.count){if(sim.state.air.length)return;sim.state.issued=0}pulse=true;view('closeup')}
$('wash').onclick=()=>{sim.wash();lastTick=-1;sample()}
$('run').onclick=()=>{if(d>=layout.length)d=0;running=!running;$('run').textContent=running?'Pause':'Drive';if(running)view('chase')}
$('export').onclick=()=>{const el=document.createElement('a');el.download=layout.preset+'-observations.json';el.href=URL.createObjectURL(new Blob([JSON.stringify({profile:'0.8.8-dev',layout:layout.hash,log,events:sim.state.events})],{type:'application/json'}));el.click();setTimeout(()=>URL.revokeObjectURL(el.href),2000)}
let last=performance.now(),acc=0
function frame(now){
 acc+=Math.min(.15,(now-last)/1000);last=now
 while(acc>=1/30){
  acc-=1/30
  if(running||pulse){
   const previous=rate
   if(pulse){sim.step();pulse=sim.state.issued<sim.c.count||sim.state.air.length>0}
   if(running){const dt=Math.min(1/30,(layout.length-d)/+$('speed').value);d+=dt*+$('speed').value;wh+=85*dt/3600;if(d>=layout.length-1e-8){running=false;$('run').textContent='Drive'}}
   time+=1/30;sample();energy+=(previous+rate)/216000;log.at(-1).ac_wh=energy
  }
 }
 const i=Math.min(99,Math.floor(d/layout.length*100)),f=d/layout.length*100-i
 route[i].decompose(robot.position,robot.quaternion,robot.scale);robot.position.lerp(V().setFromMatrixPosition(route[i+1]),f)
 if(!controls.enabled){
  const point=q=>q.applyQuaternion(robot.quaternion).add(robot.position)
  cam.position.copy(point(mode==='nav'?V(0,0,.6):V(-2.4,-1.1,1.25)))
  cam.lookAt(point(mode==='nav'?V(4,0,.56):V(.4,0,.22)))
 }else controls.update()
 renderer.render(scene,cam);requestAnimationFrame(frame)
}
filter();requestAnimationFrame(frame)
