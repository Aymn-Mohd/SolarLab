"""Exercise real file:// playback and physics offline in both delivery modes."""
from pathlib import Path
from playwright.sync_api import sync_playwright

root = Path('releases/dubai').resolve()
with sync_playwright() as driver:
    browser = driver.chromium.launch(args=['--disable-gpu'])
    for folder in [root,root/'external']:
        page = browser.new_page(viewport={'width':1250,'height':960})
        page.set_default_timeout(5000)
        page.context.set_offline(True)
        errors = []
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.on('requestfailed',lambda req:errors.append(req.url[:100]) if req.failure!='net::ERR_ABORTED' else None)
        page.goto((folder/'SolarLab.html').as_uri())
        assert not errors,errors
        assert page.locator('#pick option').count()==4
        assert page.evaluate("el('compare').naturalWidth")==1920
        assert page.evaluate("""async()=>{for(const t of data){
          for(const f of t.frames){
            let im=new Image(); im.src=f.src; await im.decode();
            if(im.naturalWidth!==640||im.naturalHeight!==480)return false;
          }
        }return true}""")
        for i in range(4):
            page.select_option('#pick',index=i)
            page.evaluate("""()=>{for(let j=0;j<58;j++){
                seek.value=j;seek.dispatchEvent(new Event('input'));
                if(!el('clock').innerText.startsWith('Frame '+j*4+' /'))throw Error('seek');
                if(/NaN|undefined/.test(el('stats').innerText))throw Error('stats');
            }}""")
            assert page.evaluate("track().rows.every((r,i)=>Math.abs(r.dc-calculate(track(),settings(),12).rows[i].dc)<1e-8)")
            page.locator('#seek').press('Home')
            page.click('#play')
            page.wait_for_function('+seek.value>0')
            page.click('#play')
            assert page.locator('#play').inner_text()=='Play'
        page.select_option('#pick',index=0)
        page.evaluate("seek.value=2;update()")
        page.wait_for_function("el('cam').complete")
        page.screenshot(path='runs/dubai/desktop.png')
        power = lambda: page.evaluate('calculate(track(),settings(),settings().hour).dc')
        initial = power()
        assert page.evaluate('''()=>{
            let c=settings(),t=track();
            const run=opts=>calculate(t,{...c,...opts},12);
            const base=run({}),dust=run({days:12});
            const cloudy=run({cover:65}).rows[1].panels;
            return run({rain:6}).dc===base.dc && run({rain:6.5}).rows.every(r=>r.sr===1)
              && run({days:12,soil:1.6}).dc<dust.dc && run({days:12,moist:100}).dc===base.dc
              && run({days:12,soil:.35}).dc>dust.dc && cloudy[0].dc>cloudy[11].dc
              && run({light:0}).dc===0 && run({wind:8}).dc>base.dc
              && run({pulse:25,days:60}).rows.every(r=>r.sr>=.7)
              && base.rows[0].sr===1;
        }''')
        page.click('#storm')
        assert power()<initial
        page.click('#shower')
        assert power()>initial
        page.click('#cloud')
        assert power()<initial
        page.click('[data-index="64"]')
        assert 'r005_p004' in page.inner_text('#detail')
        page.click('#reset')
        assert initial==power()
        page.locator('#air').press('End')
        assert power()<initial
        page.locator('#hour').press('Home')
        assert power()==0
        page.click('#reset')
        page.evaluate("el('lab').scrollIntoView()")
        page.screenshot(path='runs/dubai/lab.png')
        page.set_viewport_size({'width':375,'height':812})
        assert page.evaluate('document.documentElement.scrollWidth<=375')
        assert not errors,errors
        print(browser.version,folder,'PASS, 232 decoded frames, playback, controls, mobile width')
        page.close()
    browser.close()
