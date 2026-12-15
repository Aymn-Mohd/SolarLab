// One offline file: the maps page is home; the Dust Studio and Farm Studio open unchanged in their own tabs.
import fs from 'node:fs'
const [out,dust,farm]=process.argv.slice(2),read=f=>fs.readFileSync(f,'utf8')
const embed=(id,f)=>`<script type="application/json" id="${id}-page">${JSON.stringify(read(f)).replaceAll('<','\\u003c')}</script>`
const tabs=`<nav role=tablist aria-label="Studio">${[['maps','Maps'],['dust','Dust lab'],['farm','Farm designer']].map(([k,n])=>`<button role=tab id=tab-${k} data-tab=${k} aria-selected=${k==='maps'}>${n}</button>`).join('')}</nav>`
const css='<style>nav{display:flex;gap:6px;margin-left:14px}nav button[aria-selected=true]{background:#a3e6c8;color:#10231d}.page{position:fixed;inset:65px 0 0;width:100%;height:calc(100dvh - 65px);border:0;background:#101c20}</style>'
const script=`<script>
document.querySelectorAll('[data-tab]').forEach(b=>b.onclick=()=>{
 const k=b.dataset.tab
 if(k!=='maps'&&!document.getElementById('page-'+k)){
  const f=document.createElement('iframe');f.id='page-'+k;f.className='page';f.title=b.textContent
  f.srcdoc=JSON.parse(document.getElementById(k+'-page').textContent);document.body.append(f)
 }
 document.querySelector('main').style.visibility=k==='maps'?'':'hidden'
 document.querySelectorAll('.page').forEach(f=>f.style.display=f.id==='page-'+k?'':'none')
 document.querySelectorAll('[data-tab]').forEach(t=>t.setAttribute('aria-selected',t===b))
 window.mapsHidden=k!=='maps'
})</script>`
let html=read(out+'/SolarLab-Parks-Studio.html')
const swap=(a,b)=>{const i=html.indexOf(a);if(i<0)throw Error('missing '+a);html=html.slice(0,i)+b+html.slice(i+a.length)}
swap('SolarLab | Park Studio','SolarLab Studio')
swap('<span>PARK STUDIO</span>',tabs);swap('</style>','</style>'+css)
swap('</main>','</main>'+embed('dust',dust)+embed('farm',farm)+script)
fs.writeFileSync(out+'/SolarLab-Studio.html',html+'\n<!--\n'+read('maps/CREDITS.md')+'\n-->',{flag:'wx'})
