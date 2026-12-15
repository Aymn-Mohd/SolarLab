import fs from 'node:fs'
import {createHash} from 'node:crypto'
import {Dust,diameter_m} from './engine.mjs'
import {paint} from './material.mjs'
import assert from 'node:assert/strict'
import {deflateSync} from 'node:zlib'
import {crc32} from 'node:zlib'
const root='data/v8dust',site=JSON.parse(fs.readFileSync(root+'/site.json'))
const path=root+'/'+(process.argv[2]||'default')
fs.mkdirSync(path)
const packed=process.argv.includes('--packed')
const configPath=process.argv.slice(3).find(v=>!v.startsWith('--'))
const cfg=configPath?JSON.parse(fs.readFileSync(configPath)):{}
const bank=packed?fs.openSync(path+'/textures.bin','wx'):null
let offset=0
const index={}
const sim=new Dust(site,cfg)
const save=(name,obj)=>{fs.writeFileSync(path+'/'+name+'.tmp',JSON.stringify(obj));fs.renameSync(path+'/'+name+'.tmp',path+'/'+name)}
const uint=x=>{let b=Buffer.alloc(4);b.writeUInt32BE(x);return b}
function png(name,a){
 if(packed&&name!=='clean.png'){
  const bytes=deflateSync(a,{level:1})
  fs.writeFileSync(bank,bytes);index[name]=[offset,bytes.length];offset+=bytes.length
  return
 }
 const record=(k,raw)=>{let b=Buffer.concat([Buffer.from(k),raw]);return Buffer.concat([uint(raw.length),b,uint(crc32(b))])}
 const scan=Buffer.alloc(512*1025)
 for(let j=0;j<512;j++)scan.set(a.subarray(j*1024,(j+1)*1024),j*1025+1)
 fs.writeFileSync(path+'/'+name,Buffer.concat([Buffer.from('89504e470d0a1a0a','hex'),record('IHDR',Buffer.concat([uint(256),uint(512),Buffer.from([8,6,0,0,0])])),record('IDAT',deflateSync(scan,{level:1})),record('IEND',Buffer.alloc(0))]))
}
png('clean.png',paint(null))
const frames=[],textures={},archive={},keys={}
function sample(name){
 const r=sim.read(),s=sim.state
 assert(Math.abs(r.error)<1e-12&&r.alive+s.hits+s.escaped+s.fallen===r.issued)
 {
  for(const [i,p] of sim.panels.entries()){
   const b=s.bins[p.id];if(!b)continue
   const tr=sim.transmission(p)
   if(!r.panels[p.id].kg){textures[p.id]='clean.png';continue}
   const sha=createHash('sha256').update(JSON.stringify(tr)).digest('hex')
   if(!archive[sha]){
    archive[sha]=p.id+'-'+s.tick+'.png'
    png(archive[sha],paint(tr,i))
   }
   textures[p.id]=archive[sha]
  }
 }
 const air=s.air.filter(b=>b.id%4===0).map(b=>[b.id,b.x,b.y,b.z,b.d])
 if(name){keys[name]=r;save(name+'.json',{metrics:r,bins:s.bins});console.log(name,r.tick,r.alive,r.retained,r.panels.r001_p001.dc)}
 frames.push({tick:r.tick,name,air,textures:{...textures},retained:r.retained,dc:r.panels.r001_p001.dc,direct:r.direct,diffuse:r.diffuse})
}
sample('clean')
for(let i=1;i<=3600;i++){
 if(i%30===0&&fs.existsSync('runs/usage-hold/PAUSED'))process.exit(75)
 sim.step()
 if(i===90){fs.writeFileSync(path+'/checkpoint.tmp',sim.save());fs.renameSync(path+'/checkpoint.tmp',path+'/checkpoint.json')}
 if(i%3===0&&(i<=600||i%30===0))sample(i===120?'airborne':i===135?'moving':i===600?'deposited':null)
 if(i>=600&&sim.state.air.length===0)break
}
assert.equal(sim.state.air.length,0)
sample('settled')
sim.wash();sample('washed')
assert.equal(keys.clean.watts,keys.washed.watts)
save('impacts.json',sim.state.events)
save('summary.json',keys)
if(packed){fs.closeSync(bank);save('textures.json',index)}
save('movie.json',{config:sim.c,displayDiameter:diameter_m,site:site.stage_sha256,frames})
console.log('sealed',frames.length,Object.keys(archive).length)
