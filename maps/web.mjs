import fs from 'node:fs'
import {buildSync} from '../studio/node_modules/esbuild/lib/main.js'
const out=process.argv[2],read=f=>fs.readFileSync(f,'utf8')
const js=buildSync({entryPoints:['maps/studio.mjs'],bundle:true,nodePaths:[process.cwd()+'/studio/node_modules'],minify:true,write:false}).outputFiles[0].text
const glbPath='data/maps/assets/rover/ugv_ratel_x_web.glb'
const roverDecl=fs.existsSync(glbPath)?'window.roverGlb='+JSON.stringify(fs.readFileSync(glbPath).toString('base64'))+';\n':''
const script=('window.inputs='+read(out+'/inputs.json')+';\n'+roverDecl+js).replaceAll(/<\/script/gi,'<\\/script')
const html=read('maps/studio.html').replace('<!--app-->',()=>'<script>'+script+'</script><!--'+read('studio/node_modules/three/LICENSE')+'-->')
fs.writeFileSync(out+'/SolarLab-Studio.html',html,{flag:'wx'})
