import {Simulation,defaults} from '../studio/engine.js'
import {height} from '../studio/surface.js'
import {writeFileSync,mkdirSync,readFileSync} from 'node:fs'
import assert from 'node:assert/strict'
const root='data/v6/paired'
mkdirSync(root,{recursive:true})
const dunes=JSON.parse(readFileSync('v6/dunes.json')).config
const cfg={...defaults,coupled:1,seed:100,dust:16,cover:0,wind:8,bearing:90,startDelay:580}
const cases={clean:{dust:0,rate:0},dry:{},light:{rain:2},heavy:{rain:36},reverse:{bearing:270},haze:{turbidity:9},cloud:{cover:100},hot:{air:50},cold:{air:10},uneven:{...dunes,rain:0,cover:0,bearing:90}}
const results={}
for(const [name,patch] of Object.entries(cases)){
 const sim=new Simulation({...cfg,...patch})
 for(let i=0;i<600;i++)sim.step()
 const s=sim.current
 assert(s.panels.every(p=>p.sr>=0&&p.sr<=1&&Math.abs(p.clean*p.sr-p.dc)<1e-9))
 assert(s.ac>=0&&s.wh>=0&&s.cleanWh>=s.wh-1e-7)
 const r=s.rover
 assert(Math.abs(r.x-6)<1e-6&&r.y===3)
 writeFileSync(root+'/'+name+'.json',JSON.stringify({s,c:sim.c,layout:sim.layout}))
 results[name]={sr:s.rows[1].sr,ac:s.ac,dc:s.dc,lostWh:s.cleanWh-s.wh,temp:s.panels[12].temp,wet:s.surface.wet,mud:s.surface.mud[1],wh:r.wh,need:r.need}
 if(name==='uneven'){
  for(let i=0;i<264;i++){
   const r=sim.current.rover
   for(const [x,y,z] of r.wheels)assert(Math.abs(z-height(sim.c,x,y))<1e-9)
   assert(r.remaining>=0&&r.terrainWh>=-1e-8);sim.step()
  }
  assert(sim.current.rover.state==='Complete')
  assert(Math.abs(sim.current.rover.wh-sim.current.rover.need)<1e-8)
 }
}
assert(results.light.mud>0&&results.heavy.sr>results.light.sr&&results.heavy.sr>results.dry.sr)
assert(results.cold.ac>results.hot.ac&&results.cloud.ac<results.dry.ac&&results.uneven.need>results.dry.need)
writeFileSync(root+'/summary.json',JSON.stringify(results))
console.table(results)
