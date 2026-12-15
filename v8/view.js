import {fastView,combine} from '../studio/instances.js'
import * as T from 'three'
import {OrbitControls} from 'three/examples/jsm/controls/OrbitControls.js'
const $=id=>document.getElementById(id), data=window.pilot, stage=$('stage')
const renderer=new T.WebGLRenderer({antialias:true,preserveDrawingBuffer:true})
renderer.setPixelRatio(Math.min(2,devicePixelRatio));stage.appendChild(renderer.domElement)
const scene=new T.Scene(), camera=new T.PerspectiveCamera(43,1,.05,200)
camera.up.set(0,0,1)
const controls=new OrbitControls(camera,renderer.domElement)
controls.maxPolarAngle=Math.PI*.495;controls.minDistance=1;controls.maxDistance=80
scene.background=new T.Color(0xbddce9)
scene.add(new T.HemisphereLight(0xfffcf3,0xa9b5be,1.7))
let sun=new T.DirectionalLight(0xfff0db,2.35);sun.position.set(5,-4,12);scene.add(sun)
const cube=new T.BoxGeometry(),materials=new Map()
function box(group,size,pos,color){
 if(!materials.has(color))materials.set(color,new T.MeshStandardMaterial({color,roughness:.8}))
 const mesh=new T.Mesh(cube,materials.get(color));mesh.scale.set(...size);mesh.position.set(...pos);group.add(mesh);return mesh
}
const rover=new T.Group();scene.add(rover)
box(rover,[.7,.55,.22],[0,0,.24],0xf19b26)
box(rover,[.05,.05,.28],[.05,0,.46],0x343d41)
box(rover,[.18,.16,.12],[.08,0,.6],0xf8f3e9)
for(let x of [-.22,.22])for(let y of [-.34,.34]){
 const w=new T.Mesh(new T.CylinderGeometry(.13,.13,.09,24),new T.MeshStandardMaterial({color:0x20272c}));w.position.set(x,y,.13);rover.add(w)
}
const arrow=new T.ArrowHelper(new T.Vector3(1,0,0),new T.Vector3(.35,0,.38),1,0xe45c33,.3,.18);rover.add(arrow)
let farm=new T.Group(),run,path,playing=false,last=0,ground
scene.add(farm)
const draw=()=>renderer.render(scene,camera)
function reset(){camera.position.set(21,-16,18);controls.target.set(7,6,0);controls.update();draw()}
controls.addEventListener('change',draw)
new ResizeObserver(()=>{renderer.setSize(stage.clientWidth,stage.clientHeight);camera.aspect=stage.clientWidth/stage.clientHeight;camera.updateProjectionMatrix();draw()}).observe(stage)
function load(){
 run=data.scenes[$('scene').selectedIndex];farm.traverse(o=>{if(o.isInstancedMesh)o.dispose()});farm.clear();ground?.geometry.dispose();path?.geometry.dispose()
 if(run.ground){
  const h=run.ground,w=h[0].length,geo=new T.PlaneGeometry((w-1)*.25,(h.length-1)*.25,w-1,h.length-1)
  h.forEach((row,j)=>row.forEach((z,i)=>geo.attributes.position.setZ((h.length-1-j)*w+i,z)))
  geo.computeVertexNormals();ground=new T.Mesh(geo,new T.MeshStandardMaterial({color:0xd8bc92}))
  ground.position.set(-10+(w-1)/8,-6+(h.length-1)/8,0);farm.add(ground)
 }
 for(const obj of run.catalogue){
  const g=new T.Group();farm.add(g);g.position.set(...obj.center);g.rotation.order='ZYX';g.rotation.z=obj.yaw_deg*Math.PI/180;g.rotation.x=obj.tilt_deg*Math.PI/180
  if(obj.kind==='panel'){
   box(g,obj.size,[0,0,0],0xb7c4ce);box(g,[1.09,2.23,.02],[0,0,.018],obj.row===0?0x163353:0x354a60)
   for(const x of [-.2725,0,.2725])box(g,[.006,2.23,.006],[x,0,.03],0x8ba1bb)
   for(let j=-4;j<=4;j++)box(g,[1.09,.006,.006],[0,j*.223,.03],0x8ba1bb)
   for(const s of obj.supports)box(farm,[.07,.07,s.length],[...s.xy,s.ground_z+s.length/2],0x4d5554)
  }else box(g,obj.size,[0,0,0],obj.kind==='marker'?0xe87133:0x9cabb0)
 }
 if(fastView)combine(T,farm,o=>o.geometry===cube)
 path=new T.Line(new T.BufferGeometry().setFromPoints(run.frames.map(f=>new T.Vector3(f.xyz[0],f.xyz[1],f.xyz[2]+.08))),new T.LineBasicMaterial({color:0x00706b}))
 farm.add(path);$('clock').max=run.frames.length-1;$('clock').value=0;reset();update()
}
function update(){
 const f=run.frames[+$('clock').value]
 rover.position.set(...f.xyz.slice(0,3));rover.quaternion.fromArray(f.xyz.slice(3))
 $('frame').src=f[$('camera').value];$('time').textContent=f.t.toFixed(1)+' s'
 $('values').innerHTML=Object.entries({'Plant AC':(f.ac/1000).toFixed(2)+' kW','Mission':f.wh.toFixed(3)+' Wh','Panel r001_p000':f.loaded?'Loaded':'Unloaded','Row 1 SR':(f.sr*100).toFixed(2)+'%','After night wash':(run.next.sr[1]*100).toFixed(2)+'%','Resident objects':f.objects,'Active tiles':f.tiles.length}).map(([k,v])=>'<dt>'+k+'</dt><dd>'+v+'</dd>').join('')
 $('tiles').textContent='Tile keys · '+f.tiles.slice(0,6).join(' ')+' …';draw()
}
data.scenes.forEach(s=>$('scene').add(new Option(s.name)))
$('clock').oninput=$('camera').onchange=update;$('scene').onchange=load;$('home').onclick=reset
$('play').onclick=()=>{playing=!playing;$('play').textContent=playing?'Pause':'Play'}
function tick(t){if(playing&&t-last>100){$('clock').value=(+$('clock').value+1)%run.frames.length;last=t;update()}requestAnimationFrame(tick)}
$('export').onclick=()=>{const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(run)],{type:'application/json'}));a.download=run.name+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000)}
Object.keys(data.pv).forEach(x=>$('pv').add(new Option(x)))
$('pv').onchange=()=>{let r=data.pv[$('pv').value];$('case').textContent='Transmission '+(100*r.optical).toFixed(1)+'%　·　Electrical ratio '+(100*r.electrical_ratio).toFixed(1)+'%　·　'+r.w.toFixed(0)+' W DC　·　'+r.bypass.length+' bypassed substrings'}
$('pv').onchange();load();tick(0)
