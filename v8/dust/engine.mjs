// Source shared by offline Studio and the Isaac state exporter. SI except displayed micrometres.
import {ac} from '../../studio/engine.js'
export const defaults={seed:100,count:4096,weight:220000,wind:.18,cross:0,retention:.88,aod:0,cloud:0,min_um:20,max_um:44}
const pi=Math.PI,rad=pi/180,mu=1.81e-5,rho=2650,g=9.80665,dt=1/30
export const W=16,H=32,diameter_m=.012
// Derived drag is excluded from checkpoint JSON and recomputed on restore.
const drag=Symbol('drag')
function constants(tau){
 const e=Math.exp(-dt/tau)
 return {e,k:tau*(1-e),vz:-g*(1-1.2/rho)*tau}
}
const sum=a=>a.reduce((v,x)=>v+x,0)
function plane(p){
 const [w,h,t]=p.size,a=p.yaw_deg*rad,b=p.tilt_deg*rad,co=Math.cos(a),si=Math.sin(a),c=Math.cos(b),s=Math.sin(b)
 if(p.rotation){const [a,b,d]=p.rotation;return {id:p.id,w,h,t,x:p.center[0],y:p.center[1],z:p.center[2],row:p.row,R:p.rotation,n:[a[2],b[2],d[2]],c:d[2]}}
 return {id:p.id,w,h,t,x:p.center[0],y:p.center[1],z:p.center[2],co,si,c,s,n:[si*s,-co*s,c],row:p.row}
}
export class Dust{
 constructor(site,config={}){
  this.site=site;this.panels=site.panels.map(plane);const c=this.c={...defaults,elev:site.sun.elevation,...config}
  if(!Number.isInteger(c.seed)||c.seed<100||c.seed>109||!Number.isInteger(c.count)||c.count<0||c.count>8192||c.min_um<10||c.max_um>50||c.max_um<c.min_um||c.weight<1||c.weight>1e6||Object.values(c).some(x=>!Number.isFinite(x)))throw Error('invalid particle profile')
  this.state={tick:0,rng:c.seed,issued:0,emitted:0,ground:0,out:0,washed:0,fallen:0,escaped:0,hits:0,air:[],events:[],bins:{},wh:0}
  this.update({})
 }
 update(p){
  const c={...this.c,...p}
  for(const [k,v] of Object.entries(p))if(!['wind','cross','retention','aod','cloud','elev'].includes(k)||!Number.isFinite(v))throw Error('new run required')
  if(Math.abs(c.wind)>2||Math.abs(c.cross)>2||c.retention<0||c.retention>1||c.aod<0||c.aod>2||c.cloud<0||c.cloud>1||c.elev< -90||c.elev>90)throw Error('invalid weather')
  this.previousAC=undefined
  this.c=c
  if(Object.keys(p).length)this.state.events.push({tick:this.state.tick,patch:p})
 }
 random(){const s=this.state;return (s.rng=(Math.imul(s.rng,1664525)+1013904223)>>>0)/4294967296}
 emit(){
  const c=this.c,s=this.state,d=1e-6*(c.min_um+(c.max_um-c.min_um)*this.random()),kg=rho*pi*d**3/6*c.weight
  // A prescribed near-glass injection over three adjacent modules. Independent of wind.
  let x,y,z
  if(this.site.injection){
   // A seeded near-glass pulse in a chosen module's tangent plane.
   const ids=this.site.injection,p=this.panels[ids[s.issued%ids.length]]
   const u=(this.random()-.5)*p.w*.94,v=(this.random()-.5)*p.h*.9
   if(p.R){[x,y,z]=p.R.map((r,i)=>[p.x,p.y,p.z][i]+u*r[0]+v*r[1]+p.t*r[2]/2);z+=.14+.43*this.random()}else{
   x=p.x+u*p.co-v*p.c*p.si
   y=p.y+u*p.si+v*p.c*p.co
   z=p.z+v*p.s+p.t/2+.14+.43*this.random()}
  }else x=.04+3.35*this.random(),y=5.02+1.96*this.random(),z=1.081362+(y-6)*Math.tan(25*rad)+.14+.43*this.random()
  s.air.push({id:s.issued++,d,kg,x,y,z,vx:c.wind,vy:c.cross,vz:0,tau:rho*d*d/(18*mu),stick:this.random()})
  s.emitted+=kg
 }
 add(i,u,v,b){
  const p=this.panels[i],s=this.state
  const bin=s.bins[p.id]??={mass:Array(W*H).fill(0),area:Array(W*H).fill(0)}
  // Bilinear splat of the representative population. Clamp at boundaries to conserve mass.
  const x=(u/p.w+.5)*W-.5,y=(v/p.h+.5)*H-.5
  for(let a=Math.floor(x);a<=Math.floor(x)+1;a++)for(let j=Math.floor(y);j<=Math.floor(y)+1;j++){
   const f=(1-Math.abs(a-x))*(1-Math.abs(j-y)),k=Math.min(H-1,Math.max(0,j))*W+Math.min(W-1,Math.max(0,a))
   bin.mass[k]+=f*b.kg;bin.area[k]+=f*pi*b.d**2/4*this.c.weight
  }
  s.hits++;s.events.push({tick:s.tick,id:b.id,hit:p.id,u,v,kg:b.kg,d:b.d})
 }
 advance(b){
  const s=this.state,c=this.c,oldX=b.x,oldY=b.y,oldZ=b.z
  // Exact velocity and position integral under constant wind and linear Stokes drag.
  const {e,k,vz}=b[drag]??=constants(b.tau)
  b.x+=c.wind*dt+(b.vx-c.wind)*k;b.vx=c.wind+(b.vx-c.wind)*e
  b.y+=c.cross*dt+(b.vy-c.cross)*k;b.vy=c.cross+(b.vy-c.cross)*e
  b.z+=vz*dt+(b.vz-vz)*k;b.vz=vz+(b.vz-vz)*e
  let best=2,panel=-1,U,V
  const ids=this.site.near?.(b.x,b.y)
  for(let j=0;j<(ids?.length??this.panels.length);j++){
   const i=ids?ids[j]:j,p=this.panels[i]
   if(!ids&&(Math.abs(b.y-p.y)>2||Math.abs(b.x-p.x)>2))continue
   const a=(oldX-p.x)*p.n[0]+(oldY-p.y)*p.n[1]+(oldZ-p.z)*p.n[2]-p.t/2
   if(a<=0)continue
   const z=(b.x-p.x)*p.n[0]+(b.y-p.y)*p.n[1]+(b.z-p.z)*p.n[2]-p.t/2
   if(z>0)continue
   const t=a/(a-z),x=oldX+t*(b.x-oldX)-p.x,y=oldY+t*(b.y-oldY)-p.y
   const dz=oldZ+t*(b.z-oldZ)-p.z,R=p.R
   const u=R?x*R[0][0]+y*R[1][0]+dz*R[2][0]:x*p.co+y*p.si,v=R?x*R[0][1]+y*R[1][1]+dz*R[2][1]:(-x*p.si+y*p.co)*p.c+(oldZ+t*(b.z-oldZ)-p.z)*p.s
   if(Math.abs(u)<=p.w/2&&Math.abs(v)<=p.h/2&&t<best){best=t;panel=i;U=u;V=v}
  }
  if(panel>=0){
   if(b.stick<c.retention){this.add(panel,U,V,b);return false}
   // Rejected grains are an instantaneous runoff transfer to the ground sink.
   s.ground+=b.kg;s.fallen++;return false
  }
  if(b.z<=(this.site.height?.(b.x,b.y)??0)){s.ground+=b.kg;s.fallen++;return false}
  const bounds=this.site.bounds
  if(bounds?(b.x<bounds[0]||b.x>bounds[2]||b.y<bounds[1]||b.y>bounds[3]):(b.x< -1||b.x>15||b.y< -2||b.y>26)){s.out+=b.kg;s.escaped++;return false}
  return true
 }
 wash(fraction=1){
  this.previousAC=undefined
  if(!(fraction>=0&&fraction<=1))throw Error('invalid wash')
  const s=this.state
  for(const b of Object.values(s.bins)){
   s.washed+=sum(b.mass)*fraction
   for(let j=0;j<b.mass.length;j++){b.mass[j]*=1-fraction;b.area[j]*=1-fraction}
  }
  s.events.push({tick:s.tick,wash:fraction})
 }
 step(){
  const s=this.state,pre=this.previousAC??this.read().ac
  this.particles()
  this.previousAC=this.read().ac
  s.wh+=(pre+this.previousAC)*dt/7200
 }
 particles(){
  const s=this.state
  while(s.issued<Math.floor(this.c.count*Math.min(1,(s.tick+1)/180)))this.emit()
  s.tick++
  let live=0
  for(const b of s.air)if(this.advance(b))s.air[live++]=b
  s.air.length=live
 }
 transmission(p){
  const b=this.state.bins[p.id];if(!b)return null
  return b.area.map(x=>Math.exp(-x*W*H/(p.w*p.h)))
 }
 read(){
  const c=this.c,s=this.state,el=c.elev*rad,az=this.site.sun.azimuth*rad
  const sun=[Math.cos(el)*Math.sin(az),Math.cos(el)*Math.cos(az),Math.sin(el)]
  const am=c.elev<=0?null:c.elev===this.site.sun.elevation?this.site.reference_am:this.site.airmass[Math.round(c.elev*10)]
  const beam=am===null?0:this.site.sun.dni*Math.exp(-am*c.aod)
  const direct=beam*(1-c.cloud),diffuse=am===null?0:this.site.sun.dhi
  const panels={},rows={}
  let retained=0,watts=0,clean=0
  for(const p of this.panels){
   const b=s.bins[p.id],kg=b?sum(b.mass):0,t=this.transmission(p),tr=t?sum(t)/t.length:1
   const poa=direct*Math.max(0,sun[0]*p.n[0]+sun[1]*p.n[1]+sun[2]*p.n[2])+diffuse*(1+p.c)/2+(direct*Math.max(0,Math.sin(el))+diffuse)*.25*(1-p.c)/2
   const temp=25+poa*(Math.exp(-3.47-.0594*2)+.003),ref=.570*poa*(1-.0029*(temp-25)),dc=ref*tr
   panels[p.id]={kg,tr,sr:ref>0?dc/ref:null,poa,temp,clean:ref,dc}
   const r=rows[p.row]??={dc:0,clean:0,n:0};r.dc+=dc;r.clean+=ref;r.n++
   watts+=dc;clean+=ref;retained+=kg
  }
  let power=0
  for(const r of Object.values(rows)){r.sr=r.clean?r.dc/r.clean:null;r.ac=ac(r.dc,r.n*570);power+=r.ac}
  const air=s.air.reduce((a,b)=>a+b.kg,0),error=s.emitted-retained-s.ground-s.out-s.washed-air
  return {tick:s.tick,seconds:s.tick*dt,issued:s.issued,alive:s.air.length,emitted:s.emitted,retained,ground:s.ground,outflow:s.out,washed:s.washed,air,error,am,beam,direct,diffuse,panels,rows,watts,clean,ac:power,wh:s.wh}
 }
 save(){return JSON.stringify({version:1,layout:this.site.layout_sha256,c:this.c,state:this.state})}
 static restore(site,str){const d=JSON.parse(str);if(d.version!==1||d.layout!==site.layout_sha256)throw Error('layout mismatch');const sim=new Dust(site,d.c);sim.state=d.state;return sim}
}
