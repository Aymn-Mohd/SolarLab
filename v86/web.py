from pathlib import Path
import json,cv2,base64
from playwright.sync_api import sync_playwright
r=Path('releases/v0.8.6-dev');r.mkdir(exist_ok=True)
maps={}
for seed in (100,101):
 maps[seed]={}
 for k,f in zip(['map','normalMap','roughnessMap'],['color','normal','rough']):
  img=cv2.imread(f'data/v86/desert-{seed}/{f}.jpg')
  maps[seed][k]='data:image/jpeg;base64,'+base64.b64encode(cv2.imencode('.jpg',cv2.resize(img,(1536,1536),interpolation=cv2.INTER_AREA))[1]).decode()
html=Path('studio/dist/SolarLab-Studio.html').read_text()
out=r/'SolarLab-Studio.html'
out.write_text(html.replace('<script>','<script>window.SolarGround='+json.dumps(maps)+';</script><script>',1))
with sync_playwright() as pw:
 b=pw.chromium.launch(args=['--enable-unsafe-swiftshader','--use-angle=swiftshader'])
 p=b.new_page(viewport=dict(width=1400,height=900));errors=[]
 p.on('pageerror',lambda e:errors.append(str(e)))
 p.on('console',lambda e:errors.append(e.text[:450]) if e.type=='error' else None)
 p.context.set_offline(True);p.set_default_timeout(10000)
 p.goto(out.resolve().as_uri());p.click('#groundMode')
 p.wait_for_selector('#groundMode:text("Ground · textured")')
 p.wait_for_timeout(1800);p.screenshot(path=str(r/'studio.png'))
 p.click('#groundMode');assert not errors,errors
 print('WEB_PASS');b.close()
