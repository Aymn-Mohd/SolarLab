import {experiment,csv} from './model.mjs'
import fs from 'node:fs'
import assert from 'node:assert/strict'
// RC3/RC4 layout counts; RC1 inputs (60/90 modules, 5/3 rows) are still accepted so old files do not hard-fail.
const RC4={count:{sand:576,agri:200,europe:10824},rows:{sand:12,agri:5,europe:24}}
const RC1={count:{sand:60,agri:90,europe:10824},rows:{sand:5,agri:3,europe:24}}
const {parks,ref,maps}=JSON.parse(fs.readFileSync(process.argv[2])),out=process.argv[3]
fs.mkdirSync(out)
for(const l of Object.values(parks)){
 const key=maps[l.preset].name,dir=out+'/'+key+'-'+l.stage
 fs.mkdirSync(dir)
 const m=experiment(l,{...ref,sun:l.sky[12]})
 const write=(name,data)=>fs.writeFileSync(dir+'/'+name,data,{flag:'wx'})
 const stats=[],ids=new Set(m.panels.map(p=>p.id)),rows=Object.keys(m.read().rows)
 assert.equal(ids.size,m.panels.length)
 const prof=ids.size===RC4.count[key]?RC4:RC1,name=prof===RC4?'RC3/RC4':'legacy RC1'
 assert.equal(ids.size,prof.count[key],key+' module count matches neither RC3/RC4 nor RC1')
 assert.equal(rows.length,prof.rows[key],key+' row count does not match the '+name+' profile')
 console.log(key,l.stage,'detected profile',name,ids.size,'modules',rows.length,'rows')
 function save(label,h=12){
  m.site.sun=l.sky[h];m.update({elev:m.site.sun.elevation})
  const r=m.read()
  assert(Math.abs(r.error)<1e-10)
  for(const k of rows){
   const q=Object.values(r.panels).filter(p=>p.row===+k)
   assert.equal(q.length,r.rows[k].n)
   assert(Math.abs(q.reduce((t,p)=>t+p.dc,0)-r.rows[k].dc)<1e-7)
  }
  for(const scope of ['panels','rows'])write(label+'-'+scope+'.csv',csv(l,r,h,null,scope))
  stats.push({label,h,elapsed_s:r.seconds,count:ids.size,rows:rows.length,dc_w:r.watts,ac_w:r.ac,kg:r.retained,error_kg:r.error,cloud:m.c.cloud,aod:m.c.aod})
  return r.watts
 }
 const clean=save('clean')
 assert.equal(save('night',0),0)
 m.update({cloud:.7,aod:.2});assert(save('cloud')<clean)
 m.update({cloud:0,aod:0})
 const targets=rows.map(k=>m.panels.findIndex(p=>p.row===+k))
 m.site.injection=targets
 for(let i=0;i<6000&&(i<180||m.state.air.length);i++)m.tick(true,0)
 assert.equal(m.state.air.length,0)
 const dusty=save('dust')
 assert(dusty<clean)
 for(const q of Object.values(m.read().rows))assert(q.kg>0)
 for(let i=0;i<1800;i++)m.tick(false,30)
 const rain=save('rain')
 assert(rain>dusty&&rain<clean)
 m.wash();assert.equal(save('wash'),clean)
 write('results.json',JSON.stringify(stats,null,2))
 console.log(key,l.stage,clean,dusty,rain,'PASS')
}
