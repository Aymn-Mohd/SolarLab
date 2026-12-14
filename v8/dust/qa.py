from pathlib import Path
import json
from playwright.sync_api import sync_playwright
out=Path('data/v8dust')
with sync_playwright() as pw:
 b=pw.chromium.launch(args=['--enable-unsafe-swiftshader','--use-angle=swiftshader'])
 p=b.new_page(viewport=dict(width=1430,height=1020));errors=[]
 p.on('pageerror',lambda e:(errors.append(str(e)),print(e,flush=True)))
 p.context.set_offline(True);p.set_default_timeout(25000)
 p.goto(Path('releases/v0.8-dust-dev/SolarLab-Dust-Studio.html').resolve().as_uri())
 click=lambda i:p.click('#'+i)
 def val(id,x):p.locator('#'+id).evaluate(" (e,x)=>{e.value=x;e.dispatchEvent(new Event('input'))}",x)
 def dump(btn):
  with p.expect_download() as dl:click(btn)
  return json.loads(dl.value.path().read_text())
 p.wait_for_function("document.querySelector('#badge').innerText.includes('Live')")
 click('reset');p.select_option('#speed','6');click('play')
 p.wait_for_function("document.querySelector('#play').innerText==='Play'",timeout=95000)
 v=dump('export');ref=json.loads((out/'synced/settled.json').read_text())['metrics']
 print(v['summary']['retained'],v['summary']['tick'],flush=True)
 assert abs(v['summary']['retained']-ref['retained'])<1e-12
 assert v['summary']['tick']==ref['tick'] and abs(v['summary']['wh']-ref['wh'])<1e-8
 assert abs(v['summary']['watts']-ref['watts'])<1e-8
 p.screenshot(path=out/'studio.png',full_page=True)
 snap=dump('save');click('wash');assert dump('export')['summary']['retained']==0
 p.set_input_files('#file',dict(name='state.json',mimeType='application/json',buffer=json.dumps(snap).encode()))
 p.wait_for_selector('#notice:text("Checkpoint restored")')
 assert dump('export')['summary']['retained']==v['summary']['retained']
 click('night');assert dump('export')['summary']['watts']==0
 click('noon');val('aod',.2);val('cloud',.5);assert dump('export')['summary']['direct']<ref['direct']/2
 click('clear');click('ground');click('rock');click('rtx')
 for name in ('clean','airborne','settled','washed','sand','rocks'):
  p.select_option('#shot',name);p.wait_for_function("document.querySelector('#photo').naturalWidth===960")
  assert dump('export')['capture']['key']==name
 click('live');val('count',0);click('restart');click('step')
 assert dump('export')['summary']['issued']==0
 assert not errors,errors
 print('PASS offline WebGL checkpoint wash control RTX export',flush=True);b.close()
