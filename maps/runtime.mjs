// Native Isaac uses the same material and power solver as the offline page.
import {experiment,csv} from './model.mjs'
import fs from 'node:fs'
import readline from 'node:readline'
const [input,key,state,folder,hour,cloud,wind,aod,rain,livePath='-']=process.argv.slice(2)
const {ref,parks,maps}=JSON.parse(fs.readFileSync(input))
const l=Object.values(parks).find(l=>l.stage==='mature'&&maps[l.preset].name===key)
let sun=l.sky[+hour],rainRate=+rain,liveMeta=null
let cfg={cloud:+cloud,wind:+wind,aod:+aod}
function loadLive(p){
 const snap=JSON.parse(fs.readFileSync(p,'utf8')),a=snap.active
 sun={...a.sun,shade:l.sky[a.hour]?.shade}
 rainRate=a.rain_mm_h
 cfg={cloud:a.cloud,wind:a.wind_east_mps,wind_speed_mps:a.wind_mps,aod:a.aod,ambient_c:a.temp_c,elev:a.sun.elevation}
 liveMeta={weather_source:snap.source,weather_mode:snap.mode,observed_time:snap.observed_time,site_name:snap.site_name,
  ambient_c:a.temp_c,rh_pct:a.rh_pct,cloud:a.cloud,aod:a.aod,rain_mm_h:a.rain_mm_h,wind_mps:a.wind_mps,
  dust_ug_m3:a.dust_ug_m3,dni_w_m2:a.dni_w_m2,dhi_w_m2:a.dhi_w_m2}
 return snap
}
const liveSnap=livePath&&livePath!=='-'?loadLive(livePath):null
const m=experiment(l,{...ref,sun},cfg)
const ids=Object.keys(m.read().rows).map(k=>m.panels.findIndex(p=>p.row===+k))
if(state!=='live')m.site.injection=ids
function advance(n){
 while(m.state.tick<n){
  const i=m.state.tick
  m.tick(state!=='clean'&&(i<180||m.state.air.length),rainRate)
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
if(folder!=='-'){
 const csvHour=liveMeta?sun.hour:hour
 for(const scope of ['rows','panels'])fs.writeFileSync(folder+'/'+scope+'.csv',csv(l,m.read(),csvHour,null,scope),{flag:'wx'})
 if(liveSnap)fs.writeFileSync(folder+'/live_weather.json',JSON.stringify(liveSnap,null,2),{flag:'wx'})
}
for await(const line of readline.createInterface({input:process.stdin})){
 if(line.startsWith('LIVE:')){
  loadLive(line.slice(5).trim())
  m.site.sun=sun
  m.update(cfg)
 }else if(state==='live'){
  advance(+line)
 }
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
 const beam=liveMeta?(sun.elevation>0?Math.min(1.15,r.direct/820):0):(r.direct/Math.max(1,sun.dni))
 console.log(JSON.stringify({hash:l.hash,id,dc:r.panels[id].dc,temp:r.panels[id].temp,dc_w:r.watts,ac_w:r.ac,mass:r.retained,rows:r.rows,dots,az:sun.azimuth,el:sun.elevation,beam,...(liveMeta??{})}))
}
