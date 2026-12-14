from v8.farm import Farm
from v8.farm.layout import footprint,obb_overlap
f=Farm(dict(seed=100,rows=100,columns=12,terrain='rolling',features=dict(fence=True,vegetation_per_100m2=3,rocks_per_100m2=2)))
ob=[p for p in f.catalogue if p['kind']=='fence']
near=[p for p in f.catalogue if p['kind'] in ('vegetation','rock')]
hits=[p['id'] for p in near if any(obb_overlap(footprint(p),footprint(q)) for q in ob)]
print(f.digest,len(near),len(hits),hits[:5])
assert near and ob and not hits
