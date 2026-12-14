import fs from 'node:fs'
import assert from 'node:assert/strict'
import {createHash} from 'node:crypto'
const load=(p)=>import(process.cwd()+'/'+p)
const t=()=>performance.now()
for (const prefix of ['data/v87/baseline/','']){
 const results={}
 if(process.argv[2]==='dust'){
 const {Dust}=await load(prefix+'v8/dust/engine.mjs'),{paint}=await load(prefix+'v8/dust/material.mjs')
 const site=JSON.parse(fs.readFileSync('data/v8dust/site.json'))
 let s=t();const d=new Dust(site)
 for(let i=0;i<1947;i++)d.step()
 results.settle=t()-s
 assert.deepEqual(d.read(),JSON.parse(fs.readFileSync('data/v8dust/synced/settled.json')).metrics)
 const map=d.transmission(d.panels[13])
 const hash=createHash('sha256');s=t()
 for(let i=0;i<120;i++)hash.update(paint(map,i))
 results.paint=t()-s;results.digest=hash.digest('hex')
 let restored=Dust.restore(site,fs.readFileSync('data/v8dust/synced/checkpoint.json','utf8'))
 while(restored.state.tick<1947)restored.step()
 assert.deepEqual(restored.read(),d.read())
 }else{
 const {defaults}=await load(prefix+'studio/engine.js'),{dataset}=await load(prefix+'studio/dataset.js')
 const hash=createHash('sha256');let start=t()
 for(let seed of [100,101]){
 let {bytes}=await dataset({config:{...defaults,seed,coupled:seed-100},events:[{t:77,patch:{rain:2}}],duration:86400,interval:300})
 hash.update(bytes)
 }
 results.ms=t()-start;results.digest=hash.digest('hex')
 }
 console.log(prefix||'after',results)
 if(prefix)globalThis.first=results.digest;else assert.equal(results.digest,first)
}
