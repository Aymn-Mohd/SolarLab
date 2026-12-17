import {Dust} from '../v8/dust/engine.mjs'
import {ac} from '../studio/engine.js'
const sum=a=>a.reduce((x,y)=>x+y,0)
export function terrain(f){
 if(!f)return ()=>0
 const z=new Int16Array(Uint8Array.from(atob(f.z),c=>c.charCodeAt(0)).buffer),{w,h,lo,cell}=f
 return (x,y)=>{
  const a=Math.max(0,Math.min(w-1.001,(x-lo[0])/cell)),b=Math.max(0,Math.min(h-1.001,(y-lo[1])/cell)),i=a|0,j=b|0,u=a-i,v=b-j,q=j*w+i
  return ((z[q]*(1-u)+z[q+1]*u)*(1-v)+(z[q+w]*(1-u)+z[q+w+1]*u)*v)/1000
 }
}
export function experiment(l,ref,config={}){
 const panels=l.catalogue.filter(p=>p.kind==='panel'),grid=new Map(),empty=[]
 const key=(x,y)=>x*65536+y
 panels.forEach(({center:[x,y],size:[w,h]},i)=>{
  const r=Math.hypot(w,h)/2+.2
  for(let a=Math.floor((x-r)/2);a<=Math.floor((x+r)/2);a++)for(let b=Math.floor((y-r)/2);b<=Math.floor((y+r)/2);b++){
   const k=key(a,b);if(!grid.has(k))grid.set(k,[]);grid.get(k).push(i)
  }
 })
 const injection=l.targets??panels.flatMap((p,i)=>p.row===1?[i]:[]).slice(0,3)
 return new Plant({...ref,layout_sha256:l.hash,panels,injection,bounds:l.bounds,height:terrain(l.farm),
  near:(x,y)=>grid.get(key(Math.floor(x/2),Math.floor(y/2)))??empty,rating:l.farm?225:550},{seed:l.seed,...config})
}
class Plant extends Dust{
 constructor(site,config={}){
  const {ambient_c,wind_speed_mps,...dustCfg}=config
  super(site,dustCfg)
  this.ambient_c=Number.isFinite(ambient_c)?ambient_c:25
  this.wind_speed_mps=Number.isFinite(wind_speed_mps)?wind_speed_mps:null
 }
 update(c){
  const {ambient_c,wind_speed_mps,...dustCfg}=c
  if(ambient_c!==undefined)this.ambient_c=Number.isFinite(ambient_c)?ambient_c:25
  if(wind_speed_mps!==undefined)this.wind_speed_mps=Number.isFinite(wind_speed_mps)?wind_speed_mps:null
  if(Object.keys(dustCfg).length)super.update(dustCfg)
  this.base=null
 }
 wash(f=1){super.wash(f);this.last=null}
 tick(pulse,rain){
  if(pulse)this.particles();else this.state.tick++
  if(rain>0&&this.state.tick%30===0)this.wash(-Math.expm1(-rain/3600/5))
 }
 read(){
  const s=this.state,c=this.c,h=this.site.sun
  if(!this.base){
   const am=h.up>0?h.am:null
   const beam=am===null?0:(h.live_irradiance?h.dni:h.dni*Math.exp(-am*c.aod))
   const direct=h.live_irradiance?beam:beam*(1-c.cloud),diffuse=am===null?0:h.dhi
   const amb=this.ambient_c??25,ws=this.wind_speed_mps??Math.abs(c.wind)
   const panels={},rows={},rating=this.site.rating
   this.panels.forEach((p,i)=>{
    const shade=h.shade?.[i]??0,poa=direct*(1-shade)*Math.max(0,h.east*p.n[0]+h.north*p.n[1]+h.up*p.n[2])+diffuse*(1+p.c)/2+(direct*Math.max(0,h.up)+diffuse)*.25*(1-p.c)/2
    const temp=amb+poa*(Math.exp(-3.47-.0594*ws)+.003),clean=rating*.001*poa*(1-.0029*(temp-25))
    panels[p.id]={i,row:p.row,shade,poa,temp,clean,dc:clean,kg:0,tr:1,sr:clean?1:null}
    const r=rows[p.row]??={n:0,clean:0};r.n++;r.clean+=clean
   })
   this.base={am,beam,direct,diffuse,panels,rows};this.last=null
  }
  const {panels,rows}=this.base
  if(!this.last||this.last.hits!==s.hits){
   for(const r of Object.values(rows)){r.dc=r.clean;r.kg=0}
   for(const [id,b] of Object.entries(s.bins)){
    const q=panels[id],a=this.transmission(this.panels[q.i])
    q.kg=sum(b.mass);q.tr=sum(a)/a.length;q.sr=q.clean?q.tr:null;q.dc=q.clean*q.tr
    rows[q.row].dc+=q.dc-q.clean;rows[q.row].kg+=q.kg
   }
   let watts=0,clean=0,power=0,retained=0
   for(const r of Object.values(rows)){
    r.sr=r.clean?r.dc/r.clean:null;r.ac=ac(r.dc,r.n*this.site.rating)
    watts+=r.dc;clean+=r.clean;power+=r.ac;retained+=r.kg
   }
   this.last={hits:s.hits,watts,clean,ac:power,retained}
  }
  const air=s.air.reduce((a,b)=>a+b.kg,0),error=s.emitted-this.last.retained-s.ground-s.out-s.washed-air
  return {...this.base,...this.last,air,error,tick:s.tick,seconds:s.tick/30,washed:s.washed,ground:s.ground,outflow:s.out,emitted:s.emitted}
 }
}
export function csv(l,r,hour,row=null,scope='panels'){
 const out=[],prefix=[l.preset,l.hash,l.seed,l.stage,hour,r.seconds]
 const fields=['park','layout_sha256','seed','stage','local_hour','elapsed_s','row','dc_w','clean_dc_w','sr','deposit_kg']
 if(scope==='rows'){
  out.push([...fields,'modules','ac_w'].join(','))
  for(const [k,q] of Object.entries(r.rows))out.push([...prefix,k,q.dc,q.clean,q.sr,q.kg,q.n,q.ac].join(','))
 }else{
  out.push([...fields,'panel_id','usd_index','string','table','column','tier','x_m','y_m','z_m','transmission','poa_w_m2','cell_c','beam_shade'].join(','))
  for(const p of l.catalogue)if(p.kind==='panel'&&(row===null||p.row===row)){
   const q=r.panels[p.id];out.push([...prefix,p.row,q.dc,q.clean,q.sr,q.kg,p.id,q.i,p.string,p.table,p.column,p.tier,...p.center,q.tr,q.poa,q.temp,q.shade].join(','))
  }
 }
 return out.join('\n')+'\n'
}

// 24 independent solar hours at the current, frozen surface state and weather (or today's live hourly Open-Meteo series).
export function day(l,m,live=null){
 const sun=m.site.sun,base=m.base,last=m.last,origC={...m.c},origAmb=m.ambient_c,origWs=m.wind_speed_mps
 const files={},energy=new Map(),pick=new Map()
 const header='hour,row_number,row,panel_id,dc_w,clean_dc_w,sr,deposit_kg,transmission,poa_w_m2,cell_c,beam_shade'
 const rr=['hour,row_number,row,modules,dc_w,clean_dc_w,sr,ac_w,deposit_kg'],one=[header]
 try{
  for(let h=0;h<24;h++){
   const lh=live?.hourly?.[h]
   if(lh){
    m.site.sun={...lh.sun,shade:l.sky[h]?.shade}
    m.c={...m.c,cloud:lh.cloud,aod:lh.aod,wind:lh.wind_east_mps,elev:lh.sun.elevation}
    m.ambient_c=lh.temp_c;m.wind_speed_mps=lh.wind_mps
   }else{
    m.site.sun=l.sky[h]
   }
   m.base=null
   const r=m.read(),lines=[header]
   for(const [k,q] of Object.entries(r.rows)){
    rr.push([h,+k+1,k,q.n,q.dc,q.clean,q.sr,q.ac,q.kg].join(','))
    const a=energy.get(k)??[0,0,0];a[0]+=q.dc/1000;a[1]+=q.clean/1000;a[2]+=q.ac/1000;energy.set(k,a)
   }
   for(const p of m.panels){
    const q=r.panels[p.id],s=[h,p.row+1,p.row,p.id,q.dc,q.clean,q.sr,q.kg,q.tr,q.poa,q.temp,q.shade].join(',')
    lines.push(s)
    if(!pick.has(p.row))pick.set(p.row,p.id)
    if(pick.get(p.row)===p.id)one.push(s)
   }
   files['panels-'+String(h).padStart(2,'0')+'.csv']=lines.join('\n')+'\n'
  }
 }finally{m.site.sun=sun;m.c=origC;m.ambient_c=origAmb;m.wind_speed_mps=origWs;m.base=base;m.last=last}
 files['rows.csv']=rr.join('\n')+'\n'
 files['one-panel-per-row.csv']=one.join('\n')+'\n'
 files['row-energy.csv']=['row_number,row,dc_kwh,clean_dc_kwh,ac_kwh',...Array.from(energy,([k,a])=>[+k+1,k,...a].join(','))].join('\n')+'\n'
 files['manifest.json']=JSON.stringify({profile:'Maps RC4',layout:l.hash,seed:l.seed,map:l.preset,stage:l.stage,config:m.c,elapsed_s:m.state.tick/30,
  weather_mode:live?'live_open_meteo_hourly':'synthetic_clear_sky',
  weather_source:live?.source??'Synthetic pvlib Ineichen clear-sky',
  weather_observed_time:live?.observed_time??null,
  weather_fetched_utc:live?.fetched_utc??null,
  method:live
   ?'24 hourly live Open-Meteo weather & CAMS aerosol snapshots for today at fixed surface deposits. Hourly rectangle integration. Synthetic PV/soiling model.'
   :'24 local solar snapshots, fixed deposits, wind, cloud and aerosol. Hourly rectangle integration. No rain, deposition or motion during sweep. Elevation from each hour overrides config.elev. Synthetic only.',
  keys:'hour + panel_id, row starts at 0, row_number starts at 1. One-panel sample uses first module of each row.',rating_w:m.site.rating},null,2)
 return files
}
