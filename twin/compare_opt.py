"""Rescore immutable dev sequences, testing regenerated data on one reference per backend."""
import json,sys,time
from pathlib import Path
from types import SimpleNamespace
from .bench import generate,score,Plugin,groups,check
def compare(out,experiment):
    total=frames=0
    for f in sorted(Path("data/v5/bench",experiment).glob("*/twin*/results.json")):
        root=f.parent
        meta=check(root)
        assert set(meta['seeds'])=={100,101}
        plugin=Plugin(SimpleNamespace(model=meta['model'],timeout=3,device='cpu'))
        try:
            for folder in sorted(root.glob('1??-???')):
                raw=root.parent/('raw-'+root.name[-1])/folder.name
                dest=out/root.parent.name/root.name/folder.name
                dest.mkdir(parents=True,exist_ok=True)
                cfg=check(raw)
                if cfg['seed']==100 and (cfg['case'].get('reference') or folder.name=='100-000'):
                    new=dest/'regenerated'
                    generate(new,experiment,cfg['case'],100,cfg['noise_seed'],cfg['backend'])
                    check(new)
                    for (t,x),(u,y) in zip(groups(raw),groups(new),strict=True):
                        assert t==u and x.keys()==y.keys()
                        for k in x:assert x[k][0]==y[k][0],(raw,t,k)
                result=score(raw,plugin,experiment,dest)
                expected=json.loads((folder/'score.json').read_text())
                for k,v in result.items():
                    if k!='latency_ms':assert json.loads(json.dumps(v))==expected[k],(raw,k)
                def predictions(path):
                    return [(p['sim_ns'],p['output']) for p in json.loads((path/'outputs.json').read_text())]
                p=predictions(dest)
                assert p==predictions(folder),folder
                total+=1;frames+=len(p)
                if total%20==0:print(experiment,total,frames,flush=True)
        finally:plugin.close()
    assert total==dict(e1a=48,e1b=360,e2=20,e3=40)[experiment]
    print('PASS',experiment,total,frames)
if __name__=='__main__':compare(Path(sys.argv[1]),sys.argv[2])
