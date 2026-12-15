from pathlib import Path
import json
from playwright.sync_api import sync_playwright
r=Path('releases/v0.8.7-review')
t=json.loads((r/'tables.json').read_text())
for section in t.values():assert all(len(row)==len(section['header']) for row in section['rows'])
assert len(t['E2 by scene']['rows'])==8
with sync_playwright() as pw:
 b=pw.chromium.launch();p=b.new_page();p.goto((r/'SolarLab-Results.html').resolve().as_uri())
 for k,v in t.items():
  p.get_by_role('button',name=k,exact=True).click()
  assert p.locator('tr').count()==len(v['rows'])+1
  if k=='E2 by scene':assert all(s in p.inner_text('body') for s in ['0.75','plain','service','WRR'])
 b.close()
print('PASS',len(t))
