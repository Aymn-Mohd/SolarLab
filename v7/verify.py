"""Read-only verification of dense frames. One compact record per complete sequence."""
from pathlib import Path
import hashlib,json,struct,sys
from itertools import product
d=Path('data/v7')
out=d/'integrity';out.mkdir(exist_ok=True)
def check(seq):
    key=seq.parent.name+'-'+seq.name
    dst=out/(key+'.json')
    if dst.exists() and dst.stat().st_mtime>(seq/'done.json').stat().st_mtime:return
    w=640 if seq.parent.name=='native' else 320
    rows=[json.loads(line) for line in (seq/'frames.jsonl').read_text().splitlines()]
    tags=(seq/'rgb.txt').read_text().splitlines()
    assert len(rows)==len(tags)==json.loads((seq/'done.json').read_text())['n']==5506
    assert rows[0]['corridor_id']==0 and rows[0]['x']==1 and rows[0]['y']==3
    assert set(r['corridor_id'] for r in rows)==set(range(-1,5))
    h=hashlib.sha256()
    prev=None
    for i,(r,line) in enumerate(zip(rows,tags)):
        assert i==r['frame'] and r['sim_ns']==1802678400000000000+i*50000000
        tag=line.split()[0]
        assert abs(float(tag)-r['sim_ns']/1e9)<1e-6
        for folder,bits,col in [('rgb',8,2),('depth',16,0),('instance',8,0)]:
            f=seq/folder/(tag+'.png')
            b=f.read_bytes()
            assert b[:8]==b'\x89PNG\r\n\x1a\n' and b[-8:]==b'IEND\xaeB`\x82',f
            assert struct.unpack('>IIBB',b[16:26])==(w,w*3//4,bits,col),f
            digest=hashlib.sha256(b).digest()
            h.update(digest)
            if folder=='rgb':
                assert prev!=digest,(f,'duplicate')
                prev=digest
    tmp=dst.with_suffix('.tmp')
    tmp.write_text(json.dumps(dict(sequence=key,n=len(rows),ordered_png_sha256=h.hexdigest())))
    tmp.replace(dst);print(key,flush=True)
for seq in sorted((d/'dense').glob('*/10[01]-??/done.json')):check(seq.parent)
if '--final' in sys.argv:
    expected={f'{p}-{s}-{k:02}' for p,s,k in product(['native','compact'],[100,101],range(12))}
    assert {p.stem for p in out.glob('*.json')}==expected
    assert {p.stem for p in (d/'spec').glob('*.json')}==expected
    for k in expected:
        assert sum(1 for _ in open(d/'spec'/(k+'.csv')))==5507
        for mode,r in product(['mono','rgbd'],range(5)):
            tag=f'{k}-{mode}-{r}-base'
            row=json.loads((d/'orb'/tag/'score.json').read_text())
            assert row['tag']==tag and 0<=row['tracked']<=1
    print('PASS 48 sequences, 264288 poses, 792864 PNGs, 480 base trials')
