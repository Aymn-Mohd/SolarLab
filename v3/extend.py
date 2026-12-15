"""Consume validated completion markers from the already running v1 queue. Never launch a GPU job."""
from v3.archive import *
import time,datetime
def desired():
    yield from sequences()
    old=set(sequences())
    for seed in [200,300,201,301,202]:
        for day in [10,25,44,45,52,60,85,110]:
            for hour in [9,12,15]:
                k=f'{seed}/dry/none-{day}-{hour}'
                if k not in old:yield k
if __name__=='__main__':
    records=[];keys=list(desired());assert len(keys)==len(set(keys))==125
    for k in keys:
        while not (raw/k/'.done').exists():
            if Path('runs/v1/expand.exit').exists() or time.time()>datetime.datetime.fromisoformat('2026-12-15T15:00:00+04:00').timestamp():raise RuntimeError('incomplete capture '+k)
            time.sleep(10)
        records.append(shard(k))
        write('runs/v3/extended_progress.json',dict(last=k,verified=len(records),expected=len(keys)))
    audit(records)
