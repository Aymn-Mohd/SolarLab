import sys,struct,hashlib
from pathlib import Path
src,dst=map(Path,sys.argv[1:])
tmp=dst.with_suffix('.partial')
with src.open('rb') as f,tmp.open('xb') as out:
    h=list(map(int,next(f).split()))
    assert h==[10,6,0,0]
    out.write(bytes(24))
    for n,line in enumerate(f,1):
        a=line.split()
        assert len(a)==35 and int(a[0])<n
        out.write(struct.pack('<IB32sd',int(a[0]),int(a[1]),bytes(map(int,a[2:-1])),float(a[-1])))
    out.seek(0)
    out.write(struct.pack('<6I',0x37424c53,*h,n))
assert not dst.exists()
tmp.rename(dst)
for p in (src,dst):print(p,hashlib.sha256(p.read_bytes()).hexdigest())
