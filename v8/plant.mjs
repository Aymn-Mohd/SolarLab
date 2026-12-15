// Global dry Kimber state and electrical topology. Integrate by trapezoids on meteorological ticks.
import {defaults,sunAt,ac} from '../studio/engine.js'
import {kimberInit,kimberStep} from '../studio/kimber.js'
import {readFileSync} from 'node:fs'
const {seed,rows,columns,times,rate=.15,dust=12}=JSON.parse(readFileSync(0))
if(!Number.isInteger(seed)||seed<100||seed>109||rows<2||rows>100)throw Error('dev site')
const c={...defaults,rate,dust,seed,rows,columns,cover:0}
let state=seed^0x413bd2
const factors=Array.from({length:rows},(_,i)=>i?.75+.5*((state=Math.imul(1664525,state)+1013904223)>>>0)/4294967296:0)
const loss=factors.map(v=>v*c.dust/100),a={c,loss,kimber:kimberInit(loss),factors}
const t0=Date.parse('2027-02-15T08:00Z')
function read(t){
 const sun=sunAt(t0+t*1000,c),r=c.tilt*Math.PI/180,sky=(1+Math.cos(r))/2
 const poa=sun.dni*Math.max(0,sun.up*Math.cos(r)-sun.north*Math.sin(r))+sun.dhi*sky+(sun.dni*Math.max(0,sun.up)+sun.dhi)*c.albedo*(1-sky)
 const temp=c.air+poa*(Math.exp(-3.47-.0594*c.wind)+.003)
 const clean=c.rating*poa/1000*(1-.0029*(temp-25))
 const sr=a.loss.map(v=>1-v),dc=sr.map(v=>v*clean*columns)
 const watts=dc.map(v=>ac(v,c.rating*columns))
 return {t,sun,poa,temp,clean,sr,dc,watts}
}
let now=0,last=read(0),wh=Array(rows).fill(0)
for(const t of times){
 if(t<now)throw Error('clock reversal')
 while(t>now){
  const dt=Math.min(60,t-now,now<43200?43200-now:Infinity)
  kimberStep(a,dt);now+=dt
  if(now===43200)a.kimber.u[1]=a.loss[1]=.002
  const next=read(now)
  wh=wh.map((v,i)=>v+dt*(last.watts[i]+next.watts[i])/7200)
  last=next
 }
 console.log(JSON.stringify({...last,wh}))
}
