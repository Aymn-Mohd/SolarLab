// Native Isaac uses the same material and power solver as the offline page.
import {experiment,csv} from './model.mjs'
import fs from 'node:fs'
import readline from 'node:readline'
const [input,key,state,folder,hour,cloud,wind,aod,rain]=process.argv.slice(2)
const {ref,parks,maps}=JSON.parse(fs.readFileSync(input))
const l=Object.values(parks).find(l=>l.stage==='mature'&&maps[l.preset].name===key)
const sun=l.sky[+hour],m=experiment(l,{...ref,sun},{cloud:+cloud,wind:+wind,aod:+aod})
const ids=Object.keys(m.read().rows).map(k=>m.panels.findIndex(p=>p.row===+k))
if(state!=='live')m.site.injection=ids
function advance(n){
 while(m.state.tick<n){
  const i=m.state.tick
  m.tick(state!=='clean'&&(i<180||m.state.air.length),+rain)
  if(state==='live'&&i===900){
   for(const b of m.state.air)m.state.ground+=b.kg
   m.state.fallen+=m.state.air.length;m.state.air.length=0;m.wash()
  }
 }
}
if(['dust','wash'].includes(state)){
 advance(180)
 while(m.state.air.length&&m.state.tick<6000)advance(m.state.tick+1)
 if(state==='wash')m.wash()
}
if(folder!=='-')for(const scope of ['rows','panels'])fs.writeFileSync(folder+'/'+scope+'.csv',csv(l,m.read(),hour,null,scope),{flag:'wx'})
for await(const line of readline.createInterface({input:process.stdin})){
 if(state==='live')advance(+line)
 const r=m.read(),dots=[]
 for(const [id,b] of Object.entries(m.state.bins)){
  const p=m.panels[r.panels[id].i],t=m.transmission(p)
  t.forEach((tr,k)=>{
   if(tr>=1)return
   const u=((k%16+.5)/16-.5)*p.w,v=((Math.floor(k/16)+.5)/32-.5)*p.h
   const R=p.R??[[p.co,-p.si*p.c,p.n[0]],[p.si,p.co*p.c,p.n[1]],[0,p.s,p.c]]
   const xyz=R.map((a,i)=>[p.x,p.y,p.z][i]+u*a[0]+v*a[1]+a[2]*(p.t/2+.004))
   dots.push([...xyz,Math.sqrt((1-tr)*p.w*p.h/512)*1.13])
  })
 }
 for(const b of m.state.air)dots.push([b.x,b.y,b.z,.012])
 const id=m.panels[m.site.injection[0]].id
 console.log(JSON.stringify({hash:l.hash,id,dc:r.panels[id].dc,temp:r.panels[id].temp,dc_w:r.watts,ac_w:r.ac,mass:r.retained,rows:r.rows,dots,az:sun.azimuth,el:sun.elevation,beam:r.direct/Math.max(1,sun.dni)}))
}
