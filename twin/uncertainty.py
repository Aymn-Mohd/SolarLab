"""Paired, equal-weight layout analysis of existing v0.2 synthetic validation."""
import pandas as pd,numpy as np,itertools,json
from twin.metrics import interval
x=pd.read_parquet('data/v3/grid.parquet')
assert len(x)==240 and set(x.seed)=={300,301}
d=x[['constant','power','image','fusion']].sub(x.truth,axis=0).abs()*100
d['fusion_minus_image']=d.fusion-d.image
g=d.groupby(x.seed).mean()
diff=g.fusion_minus_image.to_numpy()
p=np.mean([abs(np.mean(diff*s))>=abs(diff.mean()) for s in itertools.product([-1,1],repeat=len(g))])
print(json.dumps(dict(synthetic_only=True,rows=len(x),per_layout_pp=g.to_dict(),mae_pp={c:interval(g[c]) for c in g},two_sided_p=p),indent=2))
