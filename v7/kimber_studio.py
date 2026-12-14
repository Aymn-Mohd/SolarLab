"""Headless CPU (SwiftShader) smoke of the isolated Kimber Studio bundle. Run from studio/."""
from pathlib import Path
import json
from playwright.sync_api import sync_playwright
out = Path('../data/v7/kimber/studio').resolve()
with sync_playwright() as pw:
    b = pw.chromium.launch(args=['--enable-unsafe-swiftshader', '--use-angle=swiftshader'])
    p = b.new_page(viewport={'width': 1420, 'height': 980}, accept_downloads=True)
    p.context.set_offline(True)
    errs = []
    p.on('pageerror', lambda e: errs.append(str(e)))
    p.goto((out / 'SolarLab-Studio.html').as_uri()); p.wait_for_timeout(1000)
    law = p.locator('#surfaceLaw').text_content(); rain = p.locator('#rainState').text_content()
    assert 'pvlib Kimber' in law and 'last 24 h' in rain, (law, rain)
    assert p.locator('#f-soiling').input_value() == 'kimber'
    with p.expect_download() as d: p.click('#save')
    d.value.save_as(out / 'kimber.json'); saved = json.loads((out / 'kimber.json').read_text())
    assert saved['version'] == '0.7-dev' and saved['config']['soiling'] == 'kimber'
    p.click('[data-tab=farm]'); p.locator('#f-soiling').select_option('legacy'); p.click('#farm .apply'); p.wait_for_timeout(300)
    legacy = p.locator('#surfaceLaw').text_content(); lrain = p.locator('#rainState').text_content()
    assert legacy.startswith('Legacy v0.6') and 'mm today' in lrain, (legacy, lrain)
    old = dict(saved, version='0.6-dev', config={k: v for k, v in saved['config'].items() if k != 'soiling'})
    (out / 'v06.json').write_text(json.dumps(old))
    p.locator('#f-soiling').select_option('kimber'); p.click('#farm .apply')
    p.set_input_files('#load', str(out / 'v06.json')); p.wait_for_timeout(500)
    loaded = p.locator('#surfaceLaw').text_content()
    assert loaded.startswith('Legacy v0.6') and p.locator('#f-soiling').input_value() == 'legacy', loaded
    assert not errs, errs
    print(json.dumps(dict(default=law, rain=rain, legacy=legacy, v06_load=loaded, errors=errs), indent=1))
    b.close()
