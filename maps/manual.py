from playwright.sync_api import sync_playwright
from pathlib import Path
import sys,json
with sync_playwright() as pw:
    b=pw.chromium.launch(args=['--enable-unsafe-swiftshader','--use-angle=swiftshader'])
    p=b.new_page();p.add_init_script("window.mapsHidden=true")
    errors=[];p.on('pageerror',lambda e:errors.append(str(e)))
    p.goto(Path(sys.argv[1]).resolve().as_uri())
    for i in range(3):
        p.select_option('#park',index=i);p.locator('#park').blur()
        start=p.evaluate('studio.robot')
        p.keyboard.down('w');p.wait_for_timeout(800);p.keyboard.up('w')
        p.wait_for_timeout(150);end=p.evaluate('studio.robot')
        assert sum((x-y)**2 for x,y in zip(start,end))>.001,(start,end)
        p.click('#run');p.wait_for_timeout(1800);p.click('#run')
        p.eval_on_selector('#hour',"(e)=>{e.value=13;e.dispatchEvent(new Event('input'))}")
        with p.expect_download() as info:p.click('#export')
        log=json.loads(info.value.path().read_text())['log']
        v=log[-1];assert v['wh']>0 and v['ac_wh']>0 and v['distance_m']>.2 and v['hour']==13
        print(i,'MANUAL PASS',v['distance_m'],v['wh'],v['ac_wh'])
    assert not errors,errors
    b.close()
