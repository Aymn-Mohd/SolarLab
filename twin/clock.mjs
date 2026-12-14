// Stream only one sample at a time. The parent commits the entire state with each bag.
import {advance} from '../studio/surface.js'
import {kimberStep,law} from '../studio/kimber.js'
import {Simulation,defaults,ac,robot} from '../studio/engine.js'
import {readFileSync} from 'node:fs'
import {once} from 'node:events'
const read=p=>JSON.parse(readFileSync(p))
const cfg=read(process.argv[2]), resume=process.argv[3]?read(process.argv[3]):null
const a=new Simulation({...defaults,...cfg.studio,seed:cfg.seed})
let idx=0,next=0,poa=null,fault=false
if(resume){
 Object.assign(a,resume.state)
 // v0.6 checkpoints carry no Kimber state and ran the legacy law: resume them under that name.
 if(!resume.state.kimber)a.c={...a.c,soiling:'legacy'}
 ;({idx,next,poa,fault}=resume)
}
function readAsset(){
 const s=a.read(),c=a.c
 if(poa!==null||fault){
  s.dc=s.ac=s.cleanAC=s.poa=0
  for(const r of s.rows){r.clean=r.dc=r.poa=0}
  const heat=Math.exp(-3.47-.0594*c.wind)+.003
  for(const p of s.panels){
   if(poa!==null)p.poa=poa
   p.temp=c.air+p.poa*heat*(1-.23*(s.surface?.wet??0))
   p.clean=(s.surface?.film??1)*c.rating*p.poa/1000*(1-.0029*(p.temp-25))
   p.dc=p.clean*p.sr*(fault&&p.row===1?.5:1)
   const r=s.rows[p.row];r.clean+=p.clean;r.dc+=p.dc;r.poa+=p.poa/c.columns
  }
  const cap=c.columns*c.rating
  for(const r of s.rows){
   r.ac=ac(r.dc,cap);r.cleanAC=ac(r.clean,cap)
   s.dc+=r.dc;s.ac+=r.ac;s.cleanAC+=r.cleanAC;s.poa+=r.poa/c.rows
  }
 }
 return s
}
function tick(dt){
 const c=a.c,prev=a.current
 a.t+=dt;a.dx+=dt*c.wind*Math.sin(c.bearing*Math.PI/180);a.dy+=dt*c.wind*Math.cos(c.bearing*Math.PI/180)
 a.rain+=dt*c.rain/3600
 if(c.coupled)advance(a,dt)
 else if(c.soiling==='kimber')kimberStep(a,dt)
 else if(a.rain>6+1e-10){a.loss.fill(0);a.grace=14*86400}
 else if(a.grace>0)a.grace=Math.max(0,a.grace-dt)
 else{
  const inc=dt*c.rate/8640000*c.soil*(.5+c.wind/4)*(1-c.moisture/100)
  for(let i=0;i<a.loss.length;i++)a.loss[i]=Math.min(.30,a.loss[i]+inc*a.factors[i])
 }
 if((a.start/1000+a.t+Math.round(c.offset*3600))%86400===0)a.rain=0
 const s=readAsset()
 s.wh=a.wh+=dt*(prev.ac+s.ac)/7200;s.cleanWh=a.cleanWh+=dt*(prev.cleanAC+s.cleanAC)/7200
 for(let i=0;i<s.rows.length;i++){s.rows[i].wh=a.rowsWh[i]+=dt*(prev.rows[i].ac+s.rows[i].ac)/7200}
 a.current=s
}
a.current=readAsset()
const hz=cfg.sensor_rate
for(let i=next;i<=(hz?Math.round(cfg.duration*hz):Math.ceil(cfg.duration/cfg.period));i++){
 const sample=hz?i/hz:Math.min(cfg.duration,i*cfg.period),log=[]
 const target=hz?Math.floor(i/Math.round(hz*cfg.period))*cfg.period:sample
 while(true){
  while(idx<cfg.events.length&&cfg.events[idx].t<=a.t){
   const e=cfg.events[idx++];log.push(e)
   if(e.patch)a.change(e.patch)
   if(e.action)a.action(e.action)
   if(e.poa!==undefined)poa=e.poa
   if(e.fault!==undefined)fault=e.fault
   a.events=[];a.current=readAsset()
  }
  if(a.t>=target)break
  tick(Math.min(1,target-a.t,(cfg.events[idx]?.t??Infinity)-a.t))
 }
 const state={wet:a.wet,mud:a.mud,t:a.t,c:a.c,loss:a.loss,dx:a.dx,dy:a.dy,rain:a.rain,grace:a.grace,wh:a.wh,cleanWh:a.cleanWh,clearWh:a.clearWh,rowsWh:a.rowsWh,kimber:a.kimber,law:law(a.c)}
 const s=hz?{...a.current,t:sample,ms:a.start+1000*sample,rover:robot(a.c,a.layout,sample),plant_t:a.t}:a.current
 const out={s,log,checkpoint:{state,idx,next:i+1,poa,fault},layout:i===next?a.layout:undefined}
 if(!process.stdout.write(JSON.stringify(out)+'\n'))await once(process.stdout,'drain')
}
