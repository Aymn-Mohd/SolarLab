import fs from 'node:fs'
import assert from 'node:assert/strict'
import {Dust} from './engine.mjs'
const root='data/v8dust',site=JSON.parse(fs.readFileSync(root+'/site.json'))
const out={}
for(const [name,opts] of Object.entries({calm:{wind:0},east:{wind:.35},west:{wind:-.35},zero:{count:0},repeat:{seed:101},bounce:{retention:0},outflow:{wind:-1}})){
 let d=new Dust(site,opts)
 for(let i=0;i<600;i++){
  if(i===90)out.checkpoint=d.save()
  d.step()
 }
 const r=d.read()
 assert(Math.abs(r.error)<1e-12)
 assert.equal(d.state.hits+d.state.escaped+d.state.fallen+r.alive,r.issued)
 const q=Dust.restore(site,out.checkpoint)
 for(let i=90;i<600;i++)q.step()
 assert.equal(q.save(),d.save())
 if(name==='zero'||name==='bounce')assert.equal(r.retained,0)
 if(name==='outflow')assert(r.outflow>0)
 const clean=r.clean
 d.update({elev:-5});assert.equal(d.read().watts,0);assert.equal(d.read().ac,0);assert.equal(d.read().rows[1].sr,null)
 d.update({elev:site.sun.elevation,aod:.2})
 let a=d.read()
 assert(Math.abs(a.direct-r.direct*Math.exp(-.2*r.am))<1e-10&&a.diffuse===r.diffuse)
 d.update({cloud:.5});assert.equal(d.read().direct,a.direct*.5)
 d.update({aod:0,cloud:0});d.wash(.5);assert(Math.abs(d.read().retained-r.retained*.5)<1e-12)
 d.wash();assert.equal(d.read().watts,clean);assert(Math.abs(d.read().error)<1e-12)
 out[name]={emitted:r.emitted,kg:r.retained,ground:r.ground,outflow:r.outflow,air:r.air,panel:r.panels.r001_p001,error:r.error}
 delete out.checkpoint
 console.log('PASS',name,out[name].kg)
}
assert.notEqual(out.east.kg,out.west.kg)
fs.writeFileSync(root+'/tests.json',JSON.stringify(out))
