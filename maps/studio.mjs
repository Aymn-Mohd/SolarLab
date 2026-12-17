import * as T from 'three'
import {OrbitControls} from 'three/addons/controls/OrbitControls.js'
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js'
import {zipSync,strToU8} from 'fflate'
import {experiment,csv,day} from './model.mjs'
import {fetchLiveWeather} from './live_weather.mjs'
const $=id=>document.getElementById(id),{parks,textures,ref,maps={}}=window.inputs
const labels={dubai:'Dubai · Fixed south',tracker:'Desert · Tracking',europe:'Grassland · 2P',agrisolar:'Agrisolar · Crops',...window.inputs.labels}
const V=(...v)=>new T.Vector3(...v),rad=Math.PI/180
const renderer=new T.WebGLRenderer({antialias:true,preserveDrawingBuffer:true})
renderer.setPixelRatio(Math.min(1.5,devicePixelRatio));$('view').append(renderer.domElement)
const cam=new T.PerspectiveCamera(57,1,.025,1500);cam.up.set(0,0,1)
const controls=new OrbitControls(cam,renderer.domElement);controls.maxDistance=Object.keys(maps).length?420:95;controls.maxPolarAngle=1.56
new ResizeObserver(()=>{const w=$('view').clientWidth,h=$('view').clientHeight;renderer.setSize(w,h,false);cam.aspect=w/h;cam.updateProjectionMatrix()}).observe($('view'))

let manual=null,scene,site,layout,sim,robot,sun,points,modules,hour,route,mode='orbit',running=false,time=0,d=0,wh=0,energy=0,log=[],pulse=false,rate=0
const live={enabled:false,mode:'now',data:null,entry:null,timer:null,error:null}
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
const haze=()=>layout.farm?.0009:maps[layout.preset]?.002:.009  // the maps have land to see beyond the fence
function image(src){const t=new T.TextureLoader().load(src);t.colorSpace=T.SRGBColorSpace;t.anisotropy=8;return t}
function surroundings(m){
 if(m.horizon||m.tile){
  const size=m.tile?.size||1800,g=new T.PlaneGeometry(size,size),mat=new T.MeshStandardMaterial({roughness:1})
  if(m.tile){mat.map=image(m.tile.color);mat.map.wrapS=mat.map.wrapT=T.RepeatWrapping;mat.map.repeat.setScalar(size/m.tile.tile)}
  else mat.color.setRGB(...m.horizon)
  const p=new T.Mesh(g,mat);p.position.z=m.tile?-.05:-9;scene.add(p)
 }
 if(!m.land)return
 const {n,z,bounds:[x,y,X,Y],color}=m.land,pos=[],uv=[],index=[]
 for(let j=0;j<n;j++)for(let i=0;i<n;i++){const u=i/(n-1),v=j/(n-1);pos.push(x+u*(X-x),y+v*(Y-y),z[j*n+i]??0);uv.push(u,v)}
 for(let j=0;j<n-1;j++)for(let i=0;i<n-1;i++){const a=j*n+i,q=[a,a+1,a+n+1,a+n];if(q.every(k=>z[k]!==null))index.push(q[0],q[1],q[2],q[0],q[2],q[3])}
 const g=new T.BufferGeometry();g.setAttribute('position',new T.Float32BufferAttribute(pos,3));g.setAttribute('uv',new T.Float32BufferAttribute(uv,2))
 g.setIndex(index);g.computeVertexNormals()
 scene.add(new T.Mesh(g,new T.MeshStandardMaterial({map:image(color),roughness:1})))
}
const unpack=(s,K)=>new K(Uint8Array.from(atob(s),c=>c.charCodeAt(0)).buffer)
const bit=(b,i)=>b[i>>3]>>(7-(i&7))&1
let land=null
function farmland(f){  // the converted scan: ground, kept scan objects, rebuilt modules and posts
 const z=unpack(f.z,Int16Array),valid=unpack(f.valid,Uint8Array),free=unpack(f.free,Uint8Array),{w,h,cell,lo}=f
 const height=(x,y)=>{
  const a=Math.max(0,Math.min(w-1.001,(x-lo[0])/cell)),b=Math.max(0,Math.min(h-1.001,(y-lo[1])/cell)),i=a|0,j=b|0,u=a-i,v=b-j,q=j*w+i
  return ((z[q]*(1-u)+z[q+1]*u)*(1-v)+(z[q+w]*(1-u)+z[q+w+1]*u)*v)/1000
 }
 const clear=(x,y)=>{const i=Math.floor((x-lo[0])/f.occ),j=Math.floor((y-lo[1])/f.occ);return i>=0&&j>=0&&i<f.ow&&j<f.oh&&bit(free,j*f.ow+i)===1}
 const pose=(x,y,a)=>{  // wheels on the ground, body along its slope
  const up=V(height(x-.3,y)-height(x+.3,y),height(x,y-.3)-height(x,y+.3),.6).normalize(),left=up.clone().cross(V(Math.cos(a),Math.sin(a),0)).normalize()
  return new T.Matrix4().makeBasis(left.clone().cross(up),left,up).setPosition(x,y,height(x,y))
 }
 const pos=new Float32Array(w*h*3),uv=new Float32Array(w*h*2),index=[]
 for(let j=0;j<h;j++)for(let i=0;i<w;i++){const k=j*w+i;pos.set([lo[0]+i*cell,lo[1]+j*cell,z[k]/1000],k*3);uv.set([i*cell/f.span[0],j*cell/f.span[1]],k*2)
  if(i<w-1&&j<h-1&&bit(valid,k)&&bit(valid,k+1)&&bit(valid,k+w)&&bit(valid,k+w+1))index.push(k,k+1,k+w+1,k,k+w+1,k+w)}
 const put=(p,t,map,idx,pbr)=>{const g=new T.BufferGeometry();g.setAttribute('position',new T.BufferAttribute(p,3));g.setAttribute('uv',new T.BufferAttribute(t,2));if(idx)g.setIndex(idx);g.computeVertexNormals()
  const mat=new T.MeshStandardMaterial({map:image(map),roughness:1,side:T.DoubleSide})
  if(pbr&&pbr.grass_tile){
   const repX=pbr.span[0]/(pbr.grass_tile_m||7.5),repY=pbr.span[1]/(pbr.grass_tile_m||7.5)
   const tileTex=(src,srgb)=>{const tx=new T.TextureLoader().load(src);tx.wrapS=tx.wrapT=T.RepeatWrapping;tx.repeat.set(repX,repY);tx.anisotropy=8;if(srgb)tx.colorSpace=T.SRGBColorSpace;return tx}
   mat.normalMap=tileTex(pbr.grass_nor,false);mat.normalScale=new T.Vector2(.85,.85)
   mat.roughnessMap=tileTex(pbr.grass_rough,false)
   const gDiff=tileTex(pbr.grass_tile,true)
   mat.onBeforeCompile=sh=>{
    sh.uniforms.uGrassDiff={value:gDiff};sh.uniforms.uGrassRep={value:new T.Vector2(repX,repY)}
    sh.fragmentShader=sh.fragmentShader.replace('#include <map_pars_fragment>','#include <map_pars_fragment>\nuniform sampler2D uGrassDiff;\nuniform vec2 uGrassRep;')
    sh.fragmentShader=sh.fragmentShader.replace('#include <map_fragment>','#include <map_fragment>\n#ifdef USE_MAP\nvec3 gCol=texture2D(uGrassDiff,vMapUv*uGrassRep).rgb;\nfloat isGrass=smoothstep(0.015,0.06,diffuseColor.g-max(diffuseColor.r,diffuseColor.b)*0.82);\ndiffuseColor.rgb=mix(diffuseColor.rgb,mix(diffuseColor.rgb,diffuseColor.rgb*(gCol/max(vec3(0.18),vec3(0.28,0.34,0.22))),0.68),isGrass);\n#endif')
   }
  }
  scene.add(new T.Mesh(g,mat))}
 put(pos,uv,f.ground,index,f);put(unpack(f.keep,Float32Array),unpack(f.uv,Float32Array),f.scan)
 const F=unpack(f.frames,Float32Array),n=F.length/9,alu=new T.MeshStandardMaterial({color:0xb4b8bb,roughness:.5}),glass=new T.MeshStandardMaterial({map:image(f.cells),roughness:.3})
 const panels=new T.InstancedMesh(new T.BoxGeometry(),[alu,alu,alu,alu,glass,alu],n*f.rows),o=new T.Object3D()
 for(let i=0;i<n;i++){const [x,y,zz,a,b,c,d,W,H]=F.subarray(i*9,i*9+9)
  for(let j=0;j<f.rows;j++){o.quaternion.set(a,b,c,d);o.position.set(0,(j+.5-f.rows/2)*H,0).applyQuaternion(o.quaternion).add(V(x,y,zz));o.scale.set(W-.02,H-.02,.035);o.updateMatrix();panels.setMatrixAt(i*f.rows+j,o.matrix)}}
 scene.add(panels)
 const L=unpack(f.posts,Float32Array),posts=new T.InstancedMesh(new T.BoxGeometry(),alu,L.length/6);o.quaternion.identity()
 for(let i=0;i<L.length/6;i++){o.position.fromArray(L,i*6);o.scale.fromArray(L,i*6+3);o.updateMatrix();posts.setMatrixAt(i,o.matrix)}
 scene.add(posts)
 return {height,clear,pose,panels:n*f.rows,mesh:panels}
}
function read(){return sim.read()}
let selected=0,travel=0,returning=false,trail=[],rain=0
function choose(){
 const row=+$('row').value
 const ids=sim.panels.flatMap((p,i)=>p.row===row?[i]:[])
 select('panel',ids,Object.fromEntries(ids.map(i=>[i,sim.panels[i].id])))
 pick()
}
function pick(){
 selected=+$('panel').value
 if(!pulse)sim.site.injection=[selected]
 if(mode==='closeup')view(mode)
 sample()
}
function save(name,content){
 const el=document.createElement('a');el.download=layout.preset+'-'+name
 el.href=URL.createObjectURL(new Blob([content],{type:name.endsWith('.zip')?'application/zip':name.endsWith('.csv')?'text/csv':'application/json'}))
 el.click();setTimeout(()=>URL.revokeObjectURL(el.href),5000)
}
$('day').onclick=()=>{
 const files=day(layout,sim,live.enabled&&live.data?live.data:null)
 const data=zipSync(Object.fromEntries(Object.entries(files).map(([k,v])=>[k,strToU8(v)])),{level:1})
 save('24h.zip',data)
}
renderer.domElement.addEventListener('dblclick',e=>{
 const b=renderer.domElement.getBoundingClientRect(),ray=new T.Raycaster()
 ray.setFromCamera({x:2*(e.clientX-b.x)/b.width-1,y:1-2*(e.clientY-b.y)/b.height},cam)
 const hit=ray.intersectObject(modules,false)[0];if(!hit)return
 $('row').value=sim.panels[hit.instanceId].row;choose()
 $('panel').value=hit.instanceId;pick();view('closeup')
})
$('one').onclick=()=>save('row-'+$('row').value+'.csv',csv(layout,read(),+$('hour').value,+$('row').value))
$('all').onclick=()=>save('panels.csv',csv(layout,read(),+$('hour').value))
$('rows').onclick=()=>save('rows.csv',csv(layout,read(),+$('hour').value,null,'rows'))
$('row').onchange=choose;$('panel').onchange=pick
function obstacles(){
 const boxes=[]
 for(const p of site.catalogue){
  const [x,y,z]=p.center,[a,b,t]=p.size,r=(p.yaw_deg||0)*rad
  for(const f of p.supports||[])boxes.push([...f.xy,.04,.04,1,0])
  if(['road','lane','irrigation','cable_tray'].includes(p.kind)||z-t/2-b*Math.abs(Math.sin((p.tilt_deg||0)*rad))/2>.72)continue
  boxes.push([x,y,a/2,b/2,Math.cos(r),Math.sin(r)])
 }
 const [x,y,X,Y]=site.bounds
 return (a,b)=>a>x+.43&&a<X-.43&&b>y+.43&&b<Y-.43&&!boxes.some(([u,v,w,h,c,s])=>Math.abs((a-u)*c+(b-v)*s)<w+.43&&Math.abs((b-v)*c-(a-u)*s)<h+.43)
}
let clear,arcs
function mesh(g,color){return new T.Mesh(g,new T.MeshStandardMaterial({color}))}
function setup(){
 if(scene)scene.traverse(o=>{o.geometry?.dispose();for(const m of [o.material??[]].flat()){for(const k of ['map','normalMap','roughnessMap'])m[k]?.dispose();m.dispose()}})
 scene=new T.Scene()
 const sky=layout.preset==='europe'?0xb2c4ca:0xa6d5ed
 scene.background=new T.Color(sky);scene.fog=new T.FogExp2(sky,haze())
 const hemi=new T.HemisphereLight(0xeaf7ff,0xb59c7b,1.8);hemi.position.set(0,0,1);scene.add(hemi)
 sun=new T.DirectionalLight(0xfff2db,2);scene.add(sun)
 land=null
 if(layout.farm){surroundings(maps[layout.preset]);land=farmland(layout.farm)}else{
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
 const map=maps[layout.preset];if(map){mat.color.setRGB(...map.tint);surroundings(map)}
 }
 const parts=[],leaves=[],panels=[]
 const obj=new T.Object3D()
 function add(pool,c,size,color,yaw=0,tilt=0){
  obj.position.fromArray(c);obj.scale.fromArray(size);obj.rotation.set(tilt*rad,0,yaw*rad,'ZYX');obj.updateMatrix()
  pool.push([obj.matrix.clone(),new T.Color(color)])
 }
 for(const p of site.catalogue){
  if(land)continue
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
  }else add(parts,p.center,p.size,({gate:0x28685a,irrigation:0x202f33,landmark:0xe98526,inverter:0xe8eaec,building:0xd8cfc0})[p.kind]||0xc5c8bc,p.yaw_deg,p.tilt_deg)
 }
 function group(pool,geom,material=new T.MeshStandardMaterial()){
  const m=new T.InstancedMesh(geom,material,pool.length)
  pool.forEach(([a,c],i)=>{m.setMatrixAt(i,a);m.setColorAt(i,c)})
  scene.add(m);return m
 }
 group(parts,new T.BoxGeometry());if(leaves.length)group(leaves,new T.SphereGeometry(.5,7,5))

 if(land)modules=land.mesh
 clear=land?land.clear:obstacles()
 const grid=document.createElement('canvas');grid.width=256;grid.height=512
 const g=grid.getContext('2d');g.fillStyle='white';g.fillRect(0,0,256,512);g.fillStyle='#678599'
 for(let j=0;j<12;j++){g.fillRect(0,j*512/12,256,2);g.fillRect(j*256/6,0,2,512)}
 if(!land)modules=group(panels,new T.BoxGeometry(),new T.MeshStandardMaterial({map:new T.CanvasTexture(grid),roughness:.34}))
 if(land){for(let i=0;i<sim.panels.length;i++)modules.setColorAt(i,new T.Color(1,1,1))}
 else sim.panels.forEach((p,i)=>modules.setColorAt(i,new T.Color(.018,.052,.103)))
 robot=new T.Group();scene.add(robot)
 if(window.roverGlb){
  const raw=Uint8Array.from(atob(window.roverGlb),c=>c.charCodeAt(0)).buffer
  new GLTFLoader().parse(raw,'',g=>{
   const m=g.scene
   // UGV Ratel X GLB is Y-up metres (y_min=-0.708, +Z front). Scale 0.54 -> 0.65m wide, 1.02m long, tires at z=0, +X front.
   const wrap=new T.Group()
   m.scale.setScalar(.54)
   m.rotation.order='ZXY';m.rotation.x=Math.PI/2;m.rotation.z=Math.PI/2
   m.position.z=.70759*.54
   wrap.add(m);robot.add(wrap)
  })
 }else{
  const body=mesh(new T.BoxGeometry(.7,.45,.2),0xe68419);body.position.z=.25;robot.add(body)
  for(const x of [-.22,.22])for(const y of [-.26,.26]){
   const w=mesh(new T.CylinderGeometry(.13,.13,.08,20),0x242527);w.position.set(x,y,.13);robot.add(w)
  }
 }
 const geom=new T.BufferGeometry();geom.setAttribute('position',new T.BufferAttribute(new Float32Array(4096*3),3))
 points=new T.Points(geom,new T.PointsMaterial({color:0xe4c698,size:.018}));points.frustumCulled=false;scene.add(points)
 route=layout.poses.map(a=>land?land.pose(...a):new T.Matrix4().set(...a.flat()))
}
function load(){
 layout=parks[$('park').value+'-'+$('seed').value+'-'+$('stage').value]
 hour=layout.power?.find?.(r=>r.hour===+$('hour').value)
 const catalogue=layout.catalogue.map(p=>{let a=hour?.panel_poses?.[p.id];return a?{...p,center:a.slice(0,3),yaw_deg:a[3],tilt_deg:a[4]}:p})
 site={...layout,catalogue}
 const h=+$('hour').value
 const solar=layout.sky[h]
 sim=experiment(site,{...ref,reference_am:solar.am,sun:solar},{cloud:+$('cloud').value/100,aod:+$('aod').value,wind:+$('wind').value})

 manual=null;returning=false;travel=0;trail=[];time=d=wh=energy=0;running=pulse=false;log=[];setup()
 arcs=[0]
 for(let i=1;i<route.length;i++){
  const a=route[i-1].elements,b=route[i].elements
  arcs.push(arcs.at(-1)+Math.hypot(b[12]-a[12],b[13]-a[13]))
 }
 view('orbit');weather()
 const rows=Object.keys(read().rows)
 select('row',rows,Object.fromEntries(rows.map(k=>[k,'Row '+(+k+1)])))
 $('row').value=sim.panels[sim.site.injection[0]].row
 choose();$('panel').value=(layout.targets??[selected])[0];pick()
 $('run').textContent='Drive'
 $('spec').textContent=(layout.modules||sim.panels.length).toLocaleString('en')+' modules · '+layout.terrain+' · '+(land?(layout.length/1000).toFixed(1)+' km patrol':layout.length.toFixed(1)+' m lane')+(maps[layout.preset]?' · Isaac Sim: bash studio/isaac-map.sh '+maps[layout.preset].name:'')
 if(live.enabled)refreshLive(true)
 else renderLiveCard()
}
function view(name){
 mode=name;controls.enabled=mode==='orbit'||mode==='closeup'
 for(const id of ['orbit','chase','nav','closeup'])$(id).classList.toggle('active',id===name)
 if(mode==='orbit'){
  const [x,y,X,Y]=layout.bounds;controls.target.set((X+x)/2,(Y+y)/2,1)
  cam.position.copy(controls.target).add(V(.52,-.93,.8).multiplyScalar(Math.max(X-x,Y-y)*(land?.62:1)))
 }else if(mode==='closeup'){
  const p=sim.panels[selected]
  controls.target.set(p.x,p.y,p.z);cam.position.copy(controls.target).add(V(...p.n).multiplyScalar(3)).add(V(.4,-1,1))
 }
 cam.near=land&&mode==='orbit'?.5:.025;cam.updateProjectionMatrix()
 if(controls.enabled)controls.update()
}
function renderLiveCard(){
 const card=$('liveCard'),btn=$('liveBtn'),nowBtn=$('liveNow'),refBtn=$('liveRefresh'),hdr=$('hdrMeta')
 btn.classList.toggle('active',live.enabled)
 btn.textContent=live.enabled?'Live weather: ON':'Live weather'
 nowBtn.style.display=live.enabled?'':'none'
 refBtn.style.display=live.enabled?'':'none'
 nowBtn.classList.toggle('active',live.enabled&&live.mode==='now')
 card.classList.remove('live-on','live-err')
 if(live.error){
  card.classList.add('live-err')
  card.innerHTML='<span class=badge>OFFLINE</span>Live fetch failed ('+live.error+'). Manual controls remain active.'
  if(hdr)hdr.textContent='Maps RC4  /  Manual synthetic weather'
  return
 }
 if(!live.enabled||!live.data||!live.entry){
  card.innerHTML='<span class=badge>MANUAL</span>Synthetic clear-sky weather · click <b>Live weather</b> for real-time Open-Meteo + CAMS data.'
  if(hdr)hdr.textContent='Maps RC4  /  Live Weather & Synthetic Physics'
  return
 }
 card.classList.add('live-on')
 const d=live.data,e=live.entry,isNight=e.sun.elevation<=0
 const tag=live.mode==='now'?'LIVE NOW':'TODAY '+String(e.hour).padStart(2,'0')+':00'
 card.innerHTML='<span class="badge on">'+tag+'</span><b>'+d.site_name+'</b><br>'
  +d.source+' · '+e.time.replace('T',' ')+' '+(d.tz_abbr||d.timezone)+'<br>'
  +e.temp_c.toFixed(1)+' °C · RH '+e.rh_pct+'% · Cloud '+e.cloud_pct+'% · Wind '+e.wind_mps.toFixed(1)+' m/s<br>'
  +'Rain '+e.rain_mm_h.toFixed(1)+' mm/h · AOD '+e.aod.toFixed(2)+' · Dust '+e.dust_ug_m3.toFixed(0)+' µg/m³<br>'
  +(isNight?'Night at site (Sun el '+e.sun.elevation.toFixed(1)+'° · drag Local hour to preview today)':'Sun el '+e.sun.elevation.toFixed(1)+'° · az '+e.sun.azimuth.toFixed(0)+'° · DNI '+e.dni_w_m2.toFixed(0)+' · DHI '+e.dhi_w_m2.toFixed(0)+' W/m²')
 if(hdr)hdr.textContent='LIVE · '+d.site_name+' · '+e.time.replace('T',' ')+' '+(d.tz_abbr||'')
}
function applyLiveEntry(entry){
 live.entry=entry
 $('hour').value=String(entry.hour)
 $('cloud').value=String(Math.round(entry.cloud_pct))
 $('aod').value=String(Math.min(1,entry.aod).toFixed(2))
 $('wind').value=String(entry.wind_east_mps.toFixed(2))
 $('rain').value=String(Math.min(80,Math.round(entry.rain_mm_h/5)*5))
 rain=entry.rain_mm_h
 hour=layout.power?.find?.(r=>r.hour===entry.hour)
 sim.site.sun={...entry.sun,shade:layout.sky[entry.hour]?.shade}
 sim.update({cloud:entry.cloud,aod:entry.aod,wind:entry.wind_east_mps,wind_speed_mps:entry.wind_mps,ambient_c:entry.temp_c,elev:entry.sun.elevation})
 for(const [k,u] of Object.entries({hour:':00',wind:' m/s',cloud:'%',aod:'',speed:' m/s'}))$(k+'V').value=$(k).value+u
 $('rainV').value=entry.rain_mm_h.toFixed(1)+' mm/h'
 scene.fog.density=haze()+Math.max(0,Math.min(1,entry.aod)-.12)*(maps[layout.preset]?.014:.056)
 renderLiveCard();sample()
}
async function refreshLive(forceNow=false,forceFetch=false){
 const targetPreset=layout.preset
 live.error=null
 $('liveCard').innerHTML='<span class=badge>LOADING</span>Fetching Open-Meteo + CAMS live weather for '+targetPreset+'...'
 try{
  const data=await fetchLiveWeather(targetPreset,globalThis.fetch,{force:forceFetch})
  if(!live.enabled||layout.preset!==targetPreset)return
  live.data=data
  if(forceNow||live.mode==='now'){live.mode='now';applyLiveEntry(data.current)}
  else applyLiveEntry(data.hourly[+$('hour').value]||data.current)
 }catch(err){
  live.error=err?.message||String(err)
  live.enabled=false
  if(live.timer){clearInterval(live.timer);live.timer=null}
  renderLiveCard()
 }
}
async function setLiveWeather(on,hourOpt=null){
 live.enabled=!!on;live.error=null
 if(live.timer){clearInterval(live.timer);live.timer=null}
 if(!live.enabled){
  live.entry=null;weather();renderLiveCard();sample();return
 }
 live.mode=hourOpt===null?'now':'hourly'
 if(hourOpt!==null)$('hour').value=String(hourOpt)
 await refreshLive(hourOpt===null)
 if(live.enabled)live.timer=setInterval(()=>{if(live.enabled&&live.mode==='now')refreshLive(true)},300000)
}
function weather(){
 if(live.enabled&&live.data&&live.data.preset===layout.preset){
  const h=+$('hour').value
  live.mode='hourly'
  const entry=live.data.hourly[h]||live.data.current
  applyLiveEntry(entry)
  return
 }
 const cloud=+$('cloud').value/100,aod=+$('aod').value,wind=+$('wind').value
 rain=+$('rain').value
 const h=+$('hour').value
 hour=layout.power?.find?.(r=>r.hour===h);sim.site.sun=layout.sky[h]
 sim.update({cloud,aod,wind,ambient_c:25,wind_speed_mps:null,elev:sim.site.sun.elevation})
 for(const [k,u] of Object.entries({rain:' mm/h',hour:':00',wind:' m/s',cloud:'%',aod:'',speed:' m/s'}))$(k+'V').value=$(k).value+u
 scene.fog.density=haze()+aod*(maps[layout.preset]?.014:.056)
}
function sample(){
 const r=read(),h=hour||{}
 const beam=r.direct/Math.max(ref.sun.dni,.001)
 const dc=r.watts
 rate=r.ac
 const p=sim.panels[selected],q=r.panels[p.id],row=r.rows[p.row],sr=q.tr
 $('meter').innerHTML='<b>'+q.dc.toFixed(3)+' W DC</b> · clean '+q.clean.toFixed(2)+' W<br>'+q.temp.toFixed(1)+' °C · '+q.poa.toFixed(1)+' W/m² · '+(q.kg*1000).toFixed(3)+' g<br>Row '+(p.row+1)+' · '+row.n+' modules · '+(row.dc/1000).toFixed(3)+' kW DC<br>SR '+(q.sr==null?'—':(q.sr*100).toFixed(3)+'%')+' · shade '+(100*q.shade)+'%'
 for(const [id,v] of Object.entries({dc:(dc/1000).toFixed(2)+' kW',energy:energy.toFixed(2)+' Wh',mass:(1000*r.retained).toFixed(2)+' g',sr:(sr*100).toFixed(2)+'%',mission:wh.toFixed(3)+' Wh'}))$(id).textContent=v
 const sun=sim.site.sun;sunlight(sun,beam)
 for(const id of Object.keys(sim.state.bins)){
  const q=r.panels[id]
  modules.setColorAt(q.i,new T.Color(...(land?[1,1,1]:[.018,.052,.103])).lerp(new T.Color(...(land?[3.5,2,1]:[.73,.52,.3])),1-q.tr))
  modules.instanceColor.needsUpdate=true
 }
 const a=points.geometry.attributes.position
 sim.state.air.forEach((b,i)=>a.setXYZ(i,b.x,b.y,b.z));a.needsUpdate=true;points.geometry.setDrawRange(0,sim.state.air.length)
 const light=Object.values(h.crop_light||{}).map(x=>x.fraction)
 $('note').textContent=(manual?.blocked?'Blocked · ':'')+travel.toFixed(1)+' m travelled · '+time.toFixed(1)+' s · '+sim.site.rating+' W/module · '+(rate/1000).toFixed(3)+' kW AC · direct row shading. '+(light.length?'Clear-sky crop light '+(Math.min(...light)*100).toFixed(0)+'–'+(Math.max(...light)*100).toFixed(0)+'%.':'')
 if(!log.length||time-log.at(-1).elapsed_s>=.999||time===log.at(-1).elapsed_s||!running&&!pulse&&!manual){
  log.push({row_w:Object.fromEntries(Object.entries(r.rows).map(([k,v])=>[k,v.dc])),panel_id:p.id,panel_dc_w:q.dc,panel_clean_dc_w:q.clean,...q,seed:layout.seed,park:layout.preset,hour:+$('hour').value,elapsed_s:time,distance_m:travel,wh,ac_wh:energy,ac_w:rate,dc_w:r.watts,retained_kg:r.retained,cloud:sim.c.cloud,aod:sim.c.aod,wind:sim.c.wind,wind_speed_mps:sim.wind_speed_mps??Math.abs(sim.c.wind),ambient_c:sim.ambient_c??25,rain,weather_mode:live.enabled?('live_'+live.mode):'manual',weather_source:live.enabled?live.data?.source:'synthetic_clear_sky',observed_time:live.enabled?live.entry?.time:null,dust_ug_m3:live.enabled?live.entry?.dust_ug_m3:null})
 }
}
function sunlight(s,b){
 sun.position.set(s.east,s.north,s.up);sun.intensity=2.2*b
 const light=Math.max(0,Math.min(1,s.up*3))
 scene.children[0].intensity=.05+1.75*light
 scene.background.set(layout.preset==='europe'?0xb2c4ca:0xa6d5ed).multiplyScalar(.02+light*(1-.35*sim.c.cloud))
 scene.fog.color.copy(scene.background)
}
for(const k of ['park','seed','stage'])$(k).onchange=filter
$('hour').oninput=()=>{weather();if(!live.enabled)sample()}
for(const k of ['rain','cloud','aod','wind'])$(k).oninput=()=>{if(live.enabled){live.enabled=false;live.entry=null;if(live.timer){clearInterval(live.timer);live.timer=null}renderLiveCard()}weather();sample()}
$('speed').oninput=()=>{for(const [k,u] of Object.entries({speed:' m/s'}))$(k+'V').value=$(k).value+u}
$('liveBtn').onclick=()=>setLiveWeather(!live.enabled)
$('liveNow').onclick=()=>{if(live.enabled&&live.data){live.mode='now';applyLiveEntry(live.data.current)}}
$('liveRefresh').onclick=()=>{if(live.enabled)refreshLive(live.mode==='now',true)}
for(const k of ['orbit','chase','nav','closeup'])$(k).onclick=()=>view(k)
$('reset').onclick=load
$('pulse').onclick=()=>{if(pulse)return;sim.state.issued=0;sim.site.injection=[selected];pulse=true;view('closeup')}
$('wash').onclick=()=>{sim.wash();sample()}
$('run').onclick=()=>{returning=!!manual&&trail.length>0;if(!returning)manual=null;running=!running;$('run').textContent=running?'Pause':'Drive';if(running)view('chase')}
$('export').onclick=()=>save('observations.json',JSON.stringify({profile:'Maps RC4',layout:layout.hash,weather_mode:live.enabled?('live_'+live.mode):'manual',weather_source:live.enabled?live.data?.source:'synthetic_clear_sky',weather_observed_time:live.enabled?live.entry?.time:null,log,events:sim.state.events}))
const keys=new Set(),axis=(a,b)=>+a.some(k=>keys.has(k))-+b.some(k=>keys.has(k))
addEventListener('keydown',e=>{const k=e.key.toLowerCase();if(!/^(arrow(up|down|left|right)|[wasd])$/.test(k)||/SELECT|INPUT/.test(document.activeElement.tagName))return;keys.add(k);e.preventDefault()})
addEventListener('keyup',e=>keys.delete(e.key.toLowerCase()));addEventListener('blur',()=>keys.clear())
function steer(dt){
 const go=axis(['arrowup','w'],['arrowdown','s']),turn=axis(['arrowleft','a'],['arrowright','d'])
 if(!go&&!turn)return false
 running=returning=false;$('run').textContent='Drive'
 if(!manual){const e=new T.Euler().setFromQuaternion(robot.quaternion,'ZYX');manual={x:robot.position.x,y:robot.position.y,a:e.z,blocked:false};running=false;$('run').textContent='Drive'}
 if(mode==='orbit'||mode==='closeup')view('chase')
 trail.push({...manual});manual.a+=turn*1.2*dt
 const v=go*+$('speed').value*dt,x=manual.x+v*Math.cos(manual.a),y=manual.y+v*Math.sin(manual.a)
 manual.blocked=go!==0&&!clear(x,y)
 if(go&&!manual.blocked){manual.x=x;manual.y=y;travel+=Math.abs(v)}
 return true
}
window.studio={get ready(){return !!sim},get robot(){return robot.position.toArray()},get modules(){return sim.panels.length},get blocked(){return manual?.blocked},read:()=>read(),get liveWeather(){return {enabled:live.enabled,mode:live.mode,site:live.data?.site_name||null,source:live.data?.source||null,hour:live.entry?.hour??null,observed_time:live.entry?.time||null,temp_c:live.entry?.temp_c??null,cloud_pct:live.entry?.cloud_pct??null,aod:live.entry?.aod??null,dust_ug_m3:live.entry?.dust_ug_m3??null,dni_w_m2:live.entry?.dni_w_m2??null,sun_el:live.entry?.sun?.elevation??null,error:live.error}},enableLiveWeather:(on,h=null)=>setLiveWeather(on,h),clear:(x,y)=>clear(x,y),warp:(x,y,a)=>{manual={x,y,a,blocked:false};view('chase')}}
let last=performance.now(),acc=0
function frame(now){
 const dt=Math.min(.15,(now-last)/1000);acc+=dt;last=now
 while(acc>=1/30){
  acc-=1/30
  const steering=steer(1/30)
  if(running||pulse||steering){
   const previous=rate
   sim.tick(pulse,rain)
   if(pulse)pulse=sim.state.issued<sim.c.count||sim.state.air.length>0
   if(running||steering)wh+=85/108000
   if(running&&returning){
    const q=trail.pop();travel+=Math.hypot(q.x-manual.x,q.y-manual.y);manual=q
    if(!trail.length){manual=null;returning=false}
   }else if(running){
    const step=Math.min(layout.length-d,+$('speed').value/30);travel+=step;d+=step
    if(d>=layout.length-1e-8){running=false;$('run').textContent='Finished'}
   }
   time+=1/30;energy+=(previous+read().ac)/216000;sample()
  }
 }
 const n=route.length-1
 let lo=0,hi=n
 while(hi-lo>1){const mid=(lo+hi)>>1;if(arcs[mid]<=d)lo=mid;else hi=mid}
 const i=lo,f=Math.min(1,(d-arcs[i])/Math.max(1e-9,arcs[i+1]-arcs[i]))
 route[i].decompose(robot.position,robot.quaternion,robot.scale);robot.position.lerp(V().setFromMatrixPosition(route[i+1]),f);robot.quaternion.slerp(new T.Quaternion().setFromRotationMatrix(route[i+1]),f)
 if(manual)(land?land.pose(manual.x,manual.y,manual.a):new T.Matrix4().makeRotationZ(manual.a).setPosition(manual.x,manual.y,0)).decompose(robot.position,robot.quaternion,robot.scale)
 if(!controls.enabled){
  const point=q=>q.applyQuaternion(robot.quaternion).add(robot.position)
  cam.position.copy(point(mode==='nav'?V(0,0,.6):V(-2.4,-1.1,1.25)))
  cam.lookAt(point(mode==='nav'?V(4,0,.56):V(.4,0,.22)))
 }else controls.update()
 if(!window.mapsHidden)renderer.render(scene,cam)
 requestAnimationFrame(frame)
}
filter();requestAnimationFrame(frame)
