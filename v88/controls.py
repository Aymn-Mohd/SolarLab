from playwright.sync_api import sync_playwright
from pathlib import Path
import sys
with sync_playwright() as pw:
 b=pw.chromium.launch(args=['--enable-unsafe-swiftshader','--use-angle=swiftshader'])
 p=b.new_page(viewport=dict(width=1280,height=840));errors=[]
 p.on('pageerror',lambda e:errors.append(str(e)))
 p.goto(Path(sys.argv[1]).resolve().as_uri())
 p.select_option('#park','agrisolar')
 for seed in ('100','101'):
  p.select_option('#seed',seed)
  for stage in ('seedling','mid','mature','harvested'):
   p.select_option('#stage',stage)
   assert p.evaluate("()=>window.inputs.parks[park.value+'-'+seed.value+'-'+stage.value].stage")==stage
   assert 'Crop' in p.inner_text('#note') or 'crop' in p.inner_text('#note')
 p.select_option('#park','tracker')
 readings=[]
 for h in [8,12,16]:
  p.eval_on_selector('#hour','(e,h)=>{e.value=h;e.dispatchEvent(new Event("input"))}',h)
  readings.append(p.inner_text('#dc'))
 assert len(set(readings))==3 and not errors,(errors,readings)
 print('PASS both seeds and all crop stages. Tracker 08/12/16',readings)
 b.close()
