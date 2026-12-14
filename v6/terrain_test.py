from playwright.sync_api import sync_playwright
from pathlib import Path
import json,zipfile
out=Path('data/v6')
with sync_playwright() as pw:
 b=pw.chromium.launch(args=['--enable-unsafe-swiftshader','--use-angle=swiftshader'])
 p=b.new_page(viewport={'width':1460,'height':980},accept_downloads=True)
 p.context.set_offline(True)
 errs=[]
 p.on('pageerror',lambda e:errs.append(str(e)))
 p.on('console',lambda e:errs.append(e.text[:600]) if e.type=='error' else None)
 p.goto(Path('studio/dist/SolarLab-Studio.html').resolve().as_uri())
 p.click('#dunes')
 for mode in ['orbit','follow','rover']:
  p.click('[data-mode='+mode+']')
  p.wait_for_timeout(800)
  p.locator('#stage').screenshot(path=out/('dunes-'+mode+'.png'))
 p.select_option('#speed',label='120×');p.click('#run')
 p.wait_for_function('parseInt(document.querySelector("#elapsed").textContent.split(" ")[1])>=12')
 p.click('#run')
 p.click('[data-tab=data]')
 p.click('#until')
 with p.expect_download() as d:p.click('#zip')
 d.value.save_as(out/'terrain.zip')
 with zipfile.ZipFile(out/'terrain.zip') as z:
  print(json.loads(z.read('manifest.json'))['terrain_sha256'])
  assert b'wheel_xyz_m' in z.read('surface.csv')
 assert not errs,errs
 print('PASS')
 b.close()
