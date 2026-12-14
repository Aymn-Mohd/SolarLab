from pathlib import Path
import json,sys
from playwright.sync_api import sync_playwright
root=Path(sys.argv[1]);errors=[]
with sync_playwright() as pw:
 b=pw.chromium.launch(args=['--enable-unsafe-swiftshader','--use-angle=swiftshader'])
 p=b.new_page(viewport=dict(width=1440,height=900));p.set_default_timeout(12000)
 p.on('pageerror',lambda e:errors.append(str(e)))
 p.on('console',lambda e:errors.append(e.text[:500]) if e.type=='error' else None)
 p.goto((root/'SolarLab-Parks-Studio.html').resolve().as_uri())
 p.wait_for_timeout(1200);assert not errors,errors
 choices=p.locator('#park option').evaluate_all('o=>o.map(x=>x.value)')
 print(choices,flush=True)
 for park in choices:
  p.select_option('#park',park);p.wait_for_timeout(1000)
  p.screenshot(path=root/(park+'.png'))
  p.eval_on_selector('#hour','e=>{e.value=0;e.dispatchEvent(new Event("input"))}')
  assert float(p.inner_text('#dc').split()[0])==0
  p.eval_on_selector('#hour','e=>{e.value=12;e.dispatchEvent(new Event("input"))}')
  before=p.inner_text('#dc');p.eval_on_selector('#cloud','e=>{e.value=60;e.dispatchEvent(new Event("input"))}')
  assert float(p.inner_text('#dc').split()[0])<float(before.split()[0])
  p.eval_on_selector('#cloud','e=>{e.value=0;e.dispatchEvent(new Event("input"))}')
  p.click('#run');p.wait_for_function('parseFloat(document.querySelector("#mission").textContent)>0')
  p.click('#run');p.click('#nav');p.click('#orbit')
  p.click('#pulse');p.wait_for_function('parseFloat(document.querySelector("#mass").textContent)>0')
  p.click('#wash')
  with p.expect_download() as x:p.click('#export')
  data=json.loads(x.value.path().read_text())
  assert data['log'][-1]['park']==park and any('wash' in e for e in data['events'])
  print(park,before,len(data['log']),flush=True)
  assert not errors,errors
 b.close()
