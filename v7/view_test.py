from playwright.sync_api import sync_playwright
from pathlib import Path
with sync_playwright() as pw:
 b=pw.chromium.launch()
 p=b.new_page()
 p.context.set_offline(True)
 errors=[]
 p.on('pageerror',lambda e:errors.append(str(e)))
 p.goto(Path('releases/v0.7-dev/SolarLab-Results.html').resolve().as_uri())
 p.locator('select').select_option(index=1)
 for title in ['Lidar','Reflection','Infrared','Soiling','Visual SLAM']:
  p.get_by_role('button',name=title).click()
  assert p.locator('tbody tr').count()
  if title=='Infrared':
   p.wait_for_function('Array.from(document.images).every(i=>i.complete && i.naturalWidth>0)')
  print(title,p.locator('tbody tr').count())
 assert not errors,errors
 b.close()
