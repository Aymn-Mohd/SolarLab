import {paint} from '../v8/dust/material.mjs'
import path from 'node:path'
import fs from 'node:fs'
import {createHash} from 'node:crypto'
import assert from 'node:assert/strict'
import {experiment} from './weather.mjs'
const [file,out,options]=process.argv.slice(2)
const ref=JSON.parse(fs.readFileSync('data/v8dust/site.json'))
const sky=JSON.parse(fs.readFileSync(path.join(path.dirname(file),'sky.json')));ref.sun=sky[12];ref.reference_am=ref.sun.am
const input=fs.readFileSync(file),layout=JSON.parse(input)
layout.hash=createHash('sha256').update(input).digest('hex')
const sim=experiment(layout,ref,JSON.parse(options||'{}'))
const clean=sim.read()
for(let i=0;i<10800;i++){
 if(i%90===0&&fs.existsSync('runs/usage-hold/PAUSED'))process.exit(75)
 sim.step()
 if(i>=600&&!sim.state.air.length)break
}
const dusty=sim.read(),maps=Object.fromEntries(sim.panels.filter(p=>sim.state.bins[p.id]).map(p=>[p.id,sim.transmission(p)]))
sim.wash()
const washed=sim.read()
console.log("ticks",dusty.tick,"air",dusty.alive,"residual",dusty.error)
assert(dusty.alive===0&&Math.abs(dusty.error)<1e-10&&clean.watts===washed.watts)
if(sim.c.count&&sim.c.retention&&sim.c.wind===.18)assert(dusty.retained>0)
fs.writeFileSync(out,JSON.stringify({layout:layout.hash,config:sim.c,clean,dusty,washed,maps,sun:ref.sun}),{flag:'wx'})
console.log(layout.preset,sim.state.hits,dusty.retained,clean.watts,dusty.watts,washed.watts)

const folder=path.join(path.dirname(out),'glass')
fs.mkdirSync(folder)
for(const [i,p] of sim.panels.entries()){
 if(maps[p.id])fs.writeFileSync(path.join(folder,i+'.rgba'),paint(maps[p.id],i))
}
fs.writeFileSync(path.join(folder,'clean.rgba'),paint(null))
