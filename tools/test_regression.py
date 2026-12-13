import json,subprocess
from pathlib import Path
import numpy as np
import pandas as pd
def test_gpu_abi():
    subprocess.run(['bash','gpucheck.sh'],check=True)
def test_separate_night_state():
    h=pd.read_parquet('data/v1/100/dry/hourly.parquet')
    x=h[(h.row==1)&(h.time.dt.dayofyear==47)&(h.time.dt.hour==12)].set_index('policy')
    assert x.loc['night','applied'] and not x.loc['none','applied']
    assert x.loc['night','p_meas_w']>x.loc['none','p_meas_w']
    assert x.meter_factor.nunique()==1
def test_no_future_in_windows():
    p=Path('data/v1/200/ordinary')
    a=pd.read_parquet(p/'daily.parquet')
    w=pd.read_parquet(p/'windows.parquet')
    a=a[(a.policy=='none')&(a.row==1)]
    np.testing.assert_array_equal(w[w.row==1][[f'x{i}' for i in range(7)]].values,np.lib.stride_tricks.sliding_window_view(a.ratio.values,7))
def test_coverage_contrast():
    x=json.loads(Path('runs/v1/sweep.json').read_text())
    assert all(b['coverage']>a['coverage'] and b['contrast']<a['contrast'] for a,b in zip(x,x[1:]))
def test_pose():
    labels=[json.loads(line) for line in Path('data/v1/100/dry/none-45-12/labels.jsonl').read_text().splitlines()]
    assert len(labels)==229 and set(l['corridor'] for l in labels)==set(range(-1,5))
    assert all(b['seconds']>a['seconds'] and b['wh']>a['wh'] for a,b in zip(labels,labels[1:]))
