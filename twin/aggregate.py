"""Audit the pilot inputs and tie each score to its recorded raw manifest."""
from .run import check,sha,Path,json,np
from .metrics import interval
from collections import defaultdict
base=Path('data/v5/bench')
for path in sorted(base.glob('*/*/twin*/results.json')):
    root=path.parent;meta=check(root);exp=meta['exp']
    data=json.loads(path.read_text());assert {r['seed'] for r in data}=={100,101}
    print(root,len(data))
    for folder in sorted(root.glob('1??-???')):
        n=root.name[-1];raw=root.parent/('raw-'+n)/folder.name
        assert sha(raw/'manifest.json')==json.loads((folder/'score.json').read_text())['raw_manifest']
        check(raw)
    for key in ['ate_m','along_m','across_m','relative_ate','rpe_per_m','wrr','recall_at_1','detect_rate']:
        if key in data[0]:print(key,interval([np.mean([r[key] for r in data if r['seed']==s]) for s in (100,101)]))
    if exp=='e2':
        for b in (False,True):
            subset=[r for r in data if r['case']['landmarks']==b]
            print('landmarks',b,{k:sum(r[k] for r in subset) for k in ('correct','right_row_wrong_position','wrong_row','n')})
    if exp=='e3':
        print('false positives',sum(r['false_positive'] for r in data))
        for dt in ['2','5','10','20','40']:print(dt,sum(r['by_delta'][dt] for r in data))
