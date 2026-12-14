import fs from 'node:fs'
import {buildSync} from '../studio/node_modules/esbuild/lib/main.js'
const out=process.argv[2],read=f=>fs.readFileSync(f,'utf8')
const js=buildSync({entryPoints:['v88/studio.mjs'],bundle:true,nodePaths:[process.cwd()+'/studio/node_modules'],minify:true,write:false}).outputFiles[0].text
const script=('window.inputs='+read(out+'/inputs.json')+';\n'+js).replaceAll(/<\/script/gi,'<\\/script')
const html=read('v88/studio.html').replace('<!--app-->',()=>'<script>'+script+'</script><!--'+read('studio/node_modules/three/LICENSE')+'-->')
fs.writeFileSync(out+'/SolarLab-Parks-Studio.html',html,{flag:'wx'})
