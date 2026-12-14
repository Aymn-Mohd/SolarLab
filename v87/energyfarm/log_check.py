"""Bounded TileCache.log check: totals equal full-log aggregates; bounded log equals the tail of the full log."""
import json
import sys
from v8.farm import Farm, TileCache
from v8.farm.cli import drive

farm = Farm(dict(seed=100, rows=100, columns=12, pitch=6.0, terrain='rolling',
                 features=dict(markers=True, combiners=True, inverters=True)))
full = TileCache(farm, log_limit=None)
small = TileCache(farm, log_limit=100)
default = TileCache(farm)
ra, rb, rc = (drive(farm, c, check=False) for c in (full, small, default))
log = list(full.log)
agg = dict(peak_objects=max(r['objects'] for r in log), peak_tiles=max(r['tiles'] for r in log),
           total_loads=sum(r['loaded'] for r in log), total_unloads=sum(r['unloaded'] for r in log))
strip = lambda r: {k: v for k, v in r.items() if not k.startswith('update_ms')}
ok = (all(ra[k] == v for k, v in agg.items()) and strip(ra) == strip(rb) == strip(rc)
      and list(small.log) == log[-100:] and len(small.log) == 100 and list(default.log) == log[-10000:])
print(json.dumps(dict(ok=ok, updates=len(log), agg=agg, bounded_len=len(small.log), default_len=len(default.log))))
sys.exit(0 if ok else 1)
