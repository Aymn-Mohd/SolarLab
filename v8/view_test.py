from pathlib import Path
from playwright.sync_api import sync_playwright
import json
with sync_playwright() as pw:
 b=pw.chromium.launch(args=['--enable-unsafe-swiftshader','--use-angle=swiftshader'])
 p=b.new_page(viewport=dict(width=1380,height=970));errors=[]
 p.on('pageerror',lambda e:errors.append(str(e)))
 p.context.set_offline(True)
 p.goto(Path('releases/v0.8-dev/SolarLab-Results.html').resolve().as_uri())
 p.set_default_timeout(15000)
 p.wait_for_selector('canvas')
 for name in ['physical','stream-100-5-flat','stream-100-5-rolling']:
  p.select_option('#scene',label=name)
  p.select_option('#camera','nav')
  p.locator('#clock').evaluate("e=>{e.value=60;e.dispatchEvent(new Event('input'))}")
  p.wait_for_function("document.getElementById('frame').naturalWidth===160")
  print(name,p.inner_text('#values').replace('\n',' '),flush=True)
 p.select_option('#pv','edge')
 assert '42.2%' in p.inner_text('#case')
 p.click('#play');p.wait_for_function("document.getElementById('clock').value!== '60'");p.click('#play')
 p.click('#home')
 p.screenshot(path='data/v8/view.png')
 with p.expect_download() as download:p.click('#export')
 data=json.loads(Path(download.value.path()).read_text())
 assert len(data['frames'])==120 and not errors,errors
 print('PASS offline playback, WebGL, export',len(data['frames']))
 b.close()
