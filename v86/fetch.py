from pathlib import Path
import hashlib,json,subprocess,sys
d=Path('data/v86/assets')
for asset in sys.argv[1:]:
 spec=json.loads((d/(asset+'.json')).read_text())
 for key in ('Diffuse','nor_gl','Rough'):
  if Path('runs/usage-hold/PAUSED').exists():raise SystemExit(75)
  a=spec[key]['1k']['jpg'];url=a['url'];p=d/Path(url).name
  if not p.exists():
   subprocess.run(['curl','--retry','2','-fsSL',url,'-o',str(p)+'.tmp'],check=True)
   Path(str(p)+'.tmp').rename(p)
  buf=p.read_bytes()
  assert hashlib.md5(buf).hexdigest()==a['md5']
  print(f'- [{asset} {key}]({url}) · [CC0](https://polyhaven.com/license) · SHA-256 `{hashlib.sha256(buf).hexdigest()}`',flush=True)
