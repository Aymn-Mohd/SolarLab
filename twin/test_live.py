from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(args=['--enable-unsafe-swiftshader','--use-angle=swiftshader'])
    p=b.new_page()
    p.on('pageerror',lambda e:print('ERROR',e))
    p.goto('http://127.0.0.1:8765/')
    p.wait_for_timeout(1200)
    print(p.inner_text('#linkstate'),p.inner_text('#clock'),p.inner_text('#ac'))
    t=p.inner_text('#clock')
    p.wait_for_function('document.getElementById("clock").textContent!=='+repr(t),timeout=6000)
    assert p.evaluate("document.getElementById('latest-rgb').naturalWidth")==128
    p.wait_for_timeout(1350);assert p.inner_text('#clock')!=t;print('PASS live clock',p.inner_text('#clock'));b.close()
