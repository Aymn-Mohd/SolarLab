from pathlib import Path
import sys
from playwright.sync_api import sync_playwright
root=Path(sys.argv[1]).resolve()
with sync_playwright() as pw:
 b=pw.chromium.launch(args=['--enable-unsafe-swiftshader','--use-angle=swiftshader'])
 for file in ['studio/dist/SolarLab-Studio.html','releases/v0.8-dev/SolarLab-Results.html','releases/v0.8-dust-dev/SolarLab-Dust-Studio.html']:
  for fast in [0,1]:
   p=b.new_page(viewport={'width':1280,'height':900})
   p.context.set_offline(True)
   p.add_init_script("""window.stats={draws:0,instanced:0};const g=WebGL2RenderingContext.prototype;
   for(const key of ['drawArrays','drawElements','drawElementsInstanced','drawArraysInstanced']){
    const f=g[key];g[key]=function(...args){stats.draws++;if(key.endsWith('Instanced'))stats.instanced++;return f.apply(this,args)}
   }""")
   p.goto((root/file).as_uri()+'?instances='+str(fast));p.wait_for_function('stats.draws>0')
   p.wait_for_timeout(500)
   result=p.evaluate("""async()=>{stats.draws=stats.instanced=0;const t=performance.now();dispatchEvent(new Event('resize'));document.querySelector('canvas').parentNode.style.width='96%';for(let i=0;i<6;i++)await new Promise(requestAnimationFrame);return {...stats,elapsed:performance.now()-t}}""")
   print(file,fast,result,flush=True)
   p.close()
 b.close()
