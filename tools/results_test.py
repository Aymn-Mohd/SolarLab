from playwright.sync_api import sync_playwright
from pathlib import Path
url=(Path(__file__).resolve().parents[1]/'releases/results-05/SolarLab-Results.html').as_uri()
with sync_playwright() as pw:
    b=pw.chromium.launch(args=['--enable-unsafe-swiftshader'])
    for w in [1210,390]:
        p=b.new_page(viewport={'width':w,'height':860})
        p.context.set_offline(True);errors=[];p.on('pageerror',lambda e:errors.append(str(e)))
        p.set_default_timeout(4000);p.goto(url)
        for i in range(6):
            p.click(f'[data-tab="{i}"]')
            if i==0:
                for v in ('mask','depth','rgb'):p.select_option('#stream',v)
            if i==2:
                p.click('#miss');assert 'Missed' in p.inner_text('main')
                p.select_option('#height','0');assert 'Detected' in p.inner_text('main')
            else:
                if i==3:p.select_option('#subset','3');p.select_option('#landmarks','1')
                if i==5:p.click('[data-t="8640"]');assert '206.53' in p.inner_text('#stats')
                p.click('#play');p.wait_for_timeout(520);p.click('#play')
                assert p.evaluate('frame>0')
            assert p.evaluate('document.documentElement.scrollWidth<=innerWidth'),(w,i)
            assert p.evaluate('[...document.images].every(x=>x.naturalWidth>0)'),(w,i)
            print(w,i,p.inner_text('h1'),flush=True)
        assert not errors,errors
        p.close()
    b.close()
