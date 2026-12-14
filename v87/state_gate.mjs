import {readFileSync} from 'node:fs'
import assert from 'node:assert/strict'
import {Dust} from '../v8/dust/engine.mjs'
import {Dust as Reference} from '../data/v87/baseline/v8/dust/engine.mjs'
import {cloudField} from '../studio/engine.js'
import {cloudField as original} from '../data/v87/baseline/studio/engine.js'
const site=JSON.parse(readFileSync('data/v8dust/site.json'))
for(const seed of [100,101]){
 const pixels=cloudField(seed)
 pixels.fill(0)
 assert.deepEqual(cloudField(seed),original(seed))
 const a=new Reference(site,{seed}),b=new Dust(site,{seed})
 for(let i=0;i<800;i++){
  for(const sim of [a,b]){
   if(i===110)sim.update({wind:-.3,cloud:.4})
   if(i===142)sim.update({elev:-5})
   if(i===180)sim.update({elev:40,aod:.25})
   if(i===250)sim.wash(.25)
   if(i===600)sim.wash()
   sim.step()
  }
  if(i%20===0)assert.deepEqual(a.read(),b.read())
 }
 assert.equal(a.save(),b.save())
 console.log('PASS',seed,'weather changes, partial and full wash, serialized state and cloud cache')
}
