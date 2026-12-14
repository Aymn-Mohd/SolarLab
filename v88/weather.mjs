import {Dust} from '../v8/dust/engine.mjs'
export function experiment(layout,reference,config={}){
 const panels=layout.catalogue.filter(p=>p.kind==='panel')
 const targets=panels.map((p,i)=>p.row===1?i:-1).filter(i=>i>=0).slice(0,3)
 if(!targets.length)throw Error('missing inspection row')
 const site={...reference,layout_sha256:layout.hash,panels,injection:targets,bounds:layout.bounds}
 return new Dust(site,{seed:layout.seed,...config})
}
