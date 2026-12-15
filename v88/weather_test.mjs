import {experiment} from './weather.mjs'
import fs from 'node:fs'
import assert from 'node:assert/strict'
const load=p=>JSON.parse(fs.readFileSync(p))
const ref=load('data/v8dust/site.json')
for(const root of process.argv.slice(2)){
 const layout=load(root+'/layout.json')
 const sky=load(root+'/sky.json')
 for(const i of [0,9,12,15]){
  const sun=sky[i]
  let poses=layout.power?.find?.(r=>r.hour===i)?.panel_poses||{}
  const catalogue=layout.catalogue.map(p=>poses[p.id]?{...p,center:poses[p.id].slice(0,3),yaw_deg:poses[p.id][3],tilt_deg:poses[p.id][4]}:p)
  const d=experiment({...layout,catalogue},{...ref,sun,reference_am:sun.am})
  const r=d.read()
  if(i===0){assert.equal(r.ac,0);assert.equal(r.watts,0);continue}
  d.update({cloud:.6});const cloud=d.read()
  assert(cloud.watts<r.watts&&cloud.direct===r.direct*.4&&cloud.diffuse===r.diffuse)
  d.update({aod:.5});assert(d.read().watts<cloud.watts)
  if(i===12){
   d.update({aod:0,cloud:0})
   for(let j=0;j<10800;j++){
    if(j%100===0&&fs.existsSync('runs/usage-hold/PAUSED'))process.exit(75)
    d.step();if(j>600&&!d.state.air.length)break
   }
   const dusty=d.read()
   assert(dusty.watts<r.watts&&Math.abs(dusty.error)<1e-10)
   d.wash();assert.equal(d.read().watts,r.watts)
   console.log(layout.preset,layout.seed,r.watts,dusty.watts,dusty.retained,dusty.error)
  }
 }
}
