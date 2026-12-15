from playwright.sync_api import sync_playwright
from pathlib import Path
with sync_playwright() as pw:
 b=pw.chromium.launch()
 p=b.new_page();p.context.set_offline(True);errors=[]
 p.on('pageerror',lambda e:errors.append(str(e)))
 p.goto((Path('releases/v0.8.5-dev/SolarLab-Results.html')).resolve().as_uri())
 p.set_default_timeout(6000)
 p.select_option('select',label='101 / service')
 p.locator('input').evaluate("e=>{e.value=15;e.dispatchEvent(new Event('input'))}")
 p.wait_for_function("document.querySelector('output').textContent==='15 / 32 s' && document.images[0].naturalWidth===320")
 p.screenshot(path='releases/v0.8.5-dev/preview.png')
 for bt in p.locator('button').all():
  bt.click();print(bt.inner_text(),p.locator('tr').count()-1);assert p.locator('td').count()
  if bt.inner_text()=='Infrared':p.wait_for_function('document.images[1].naturalWidth>0')
 assert not errors
 b.close()
