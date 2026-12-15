import fs from 'node:fs'
import {buildSync} from '../../studio/node_modules/esbuild/lib/main.js'
const root='data/v8dust/',out='releases/v0.8-dust-dev/',dir=process.argv[2]||'kit3'
const read=path=>fs.readFileSync(path,'utf8'),json=p=>JSON.parse(read(root+p+'.json'))
fs.mkdirSync(out,{recursive:true})
const inputs={site:json('site'),rocks:json('rocks-100'),photos:{}}
const capture=json(dir+'/capture')
for(const [key,title] of Object.entries({clean:'Clean glass',airborne:'Airborne dust',moving:'Wind transport',deposited:'Deposition',settled:'Settled',washed:'Washed',sand:'Flat control',rocks:'Rocky strip'})){
 const record=json(capture.profile+'/'+(['sand','rocks'].includes(key)?'settled':key))
 record.capture={...capture,key}
 inputs.photos[key]={title,record,img:'data:image/png;base64,'+fs.readFileSync(root+dir+'/'+key+'.png').toString('base64')}
}
const js=buildSync({entryPoints:['v8/dust/app.js'],bundle:true,nodePaths:[process.cwd()+'/studio/node_modules'],minify:true,write:false}).outputFiles[0].text
const script=('window.inputs='+JSON.stringify(inputs)+';\n'+js).replaceAll(/<\/script/gi,'<\\/script')
const html=read('v8/dust/index.html').replace('<!--app-->',()=>'<script>'+script+'</script><!--'+read('studio/node_modules/three/LICENSE')+'-->')
fs.writeFileSync(out+'SolarLab-Dust-Studio.html',html)
