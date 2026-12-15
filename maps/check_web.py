"""Exercise map switching, controls, per-module inspection and downloads."""
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright
root = Path(sys.argv[1]); errors = []
with sync_playwright() as pw:
    b = pw.chromium.launch(args=['--enable-unsafe-swiftshader', '--use-angle=swiftshader'])
    p = b.new_page(viewport=dict(width=1440, height=900)); p.set_default_timeout(60000)
    p.on('pageerror', lambda e: errors.append(str(e)))
    p.on('console', lambda e: errors.append(e.text[:500]) if e.type == 'error' else None)
    p.goto((root / 'SolarLab-Studio.html').resolve().as_uri())
    p.wait_for_timeout(3000)
    names = p.locator('#park option').all_inner_texts(); print(names)
    assert names == ['Sand - Solar Farm', 'Solar Farm in Europe', 'Agriculture PhotoVoltaic']
    for i, n in enumerate(names):
        p.select_option('#park', index=i); p.wait_for_timeout(2500)
        assert 'isaac-map.sh' in p.inner_text('#spec')
        p.screenshot(path=root / f'map-{i}.png')
        p.click('#chase'); p.wait_for_timeout(600); p.screenshot(path=root / f'map-{i}-follow.png'); p.click('#orbit')
    # The converted scan: every module is there, and the rover is stopped by panels but not by open lanes.
    p.evaluate("window.mapsHidden=true");p.select_option('#park', index=1); p.wait_for_timeout(2500); p.locator('#park').blur()
    assert p.evaluate('studio.modules') == 10824
    p.evaluate('studio.warp(8,2.6,Math.PI/2)'); start = [8, 2.6]
    p.keyboard.down('ArrowUp'); p.wait_for_function('studio.blocked', timeout=90000); p.keyboard.up('ArrowUp')
    stop = p.evaluate('studio.robot'); assert abs(stop[1] - start[1]) < 4, (start, stop)
    p.evaluate('studio.warp(8,2.6,-.0187)'); p.keyboard.down('ArrowUp')
    p.wait_for_function('studio.robot[0]>11', timeout=90000);  p.keyboard.up('ArrowUp')
    assert not p.evaluate('studio.blocked'); print('SOLID', start, stop)
    p.evaluate("window.mapsHidden=true")
    for i,n in enumerate([12,24,5]):
        p.select_option('#park',index=i)
        assert p.locator('#row option').count()==n
        count=0
        for k in range(n):
            p.select_option('#row',index=k);count+=p.locator('#panel option').count()
        assert count==[576,10824,200][i]
        for btn,total in [('rows',n),('all',count),('one',p.locator('#panel option').count())]:
            with p.expect_download() as info:p.click('#'+btn)
            assert len(info.value.path().read_text().splitlines())==total+1
        import zipfile
        with p.expect_download() as info:p.click('#day')
        with zipfile.ZipFile(info.value.path()) as z:
            assert len(z.read('one-panel-per-row.csv').splitlines())==24*n+1
            assert len(z.read('panels-12.csv').splitlines())==count+1
        p.click('#pulse');p.wait_for_function("parseFloat(document.querySelector('#mass').textContent)>0",timeout=90000)
        p.eval_on_selector('#hour',"(e)=>{e.value=0;e.dispatchEvent(new Event('input'))}")
        assert p.inner_text('#dc')=='0.00 kW'
        p.click('#wash')
        print('PASS meter / export / pulse / night / wash',i,count)
    assert not errors,errors
print('STUDIO QA PASS')
