import fs from 'node:fs'
import {experiment,day} from './model.mjs'
import assert from 'node:assert/strict'
const {parks,ref,maps}=JSON.parse(fs.readFileSync(process.argv[2])),out=process.argv[3]
fs.mkdirSync(out)
for(const l of Object.values(parks).filter(x=>x.stage==='mature')){
 const m=experiment(l,{...ref,sun:l.sky[12]})
 const rows=Object.keys(m.read().rows)
 m.site.injection=rows.map(k=>m.panels.findIndex(p=>p.row===+k))
 for(let i=0;i<6000&&(i<180||m.state.air.length);i++)m.tick(true,0)
 const before=m.read().watts,files=day(l,m),dir=out+'/'+maps[l.preset].name
 assert.equal(before,m.read().watts);fs.mkdirSync(dir)
 for(const [name,text] of Object.entries(files))fs.writeFileSync(dir+'/'+name,text,{flag:'wx'})
 for(const line of files['rows.csv'].trim().split('\n').slice(1)){
  const [h,n,k,count,w]=line.split(',').map(Number)
  const lines=files['panels-'+String(h).padStart(2,'0')+'.csv'].trim().split('\n').slice(1).filter(x=>+x.split(',',4)[2]===k)
  assert.equal(lines.length,count);assert(Math.abs(lines.reduce((t,x)=>t+Number(x.split(',')[4]),0)-w)<1e-6)
 }
 console.log(dir,rows.length*24,m.panels.length*24,'PASS')
}
