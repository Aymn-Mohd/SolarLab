from playwright.sync_api import sync_playwright
from pathlib import Path
with sync_playwright() as p:
 b=p.chromium.launch()
 t=b.new_page(viewport={'width':1250,'height':900})
 errors=[]
 t.on('pageerror',lambda e:errors.append(str(e)))
 t.context.set_offline(True)
 t.goto(Path('releases/v0.6-dev/SolarLab-Results.html').resolve().as_uri())
 t.set_default_timeout(4000)
 for i in range(5):
  t.locator('nav button').nth(i).click()
  if i==0:
   t.select_option('#capture','1');t.click('#play')
   t.wait_for_function("document.querySelector('#scrub').value>0");t.click('#play')
  if i==2:t.select_option('#pitch','3')
  if i==3:t.select_option('#contrast','1')
  if i==4:t.select_option('#condition','9')
  t.wait_for_function("Array.from(document.images).every(a=>a.complete && a.naturalWidth>0)")
  t.screenshot(path=f'data/v6/tab{i}.png')
  print(t.locator('h1').inner_text())
  t.set_viewport_size({'width':390,'height':820})
  assert t.evaluate('document.documentElement.scrollWidth<=390')
  t.set_viewport_size({'width':1250,'height':900})
 assert not errors,errors
 print('PASS offline',b.version)
 b.close()
