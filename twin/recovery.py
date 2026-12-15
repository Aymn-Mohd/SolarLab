"""Compare decoded fields. CDR alignment padding need not match across processes."""
import sys
from collections import Counter
from .inspect_run import groups,chunks,Path
def compare(a,b):
    count=0;different=Counter()
    def frames(path):
        for folder in chunks(Path(path)):yield from groups(folder)
    for (t,x),(u,y) in zip(frames(a),frames(b),strict=True):
        assert t==u and x.keys()==y.keys()
        for key,(msg,raw) in x.items():
            assert msg==y[key][0],(t,key)
            if raw!=y[key][1]:different[key]+=1
            count+=1
    assert count
    print('PASS decoded messages',count,'non-identical serialized buffers',sum(different.values()))
if __name__=='__main__':compare(*sys.argv[1:])
