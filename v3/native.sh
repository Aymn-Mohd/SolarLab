set -eu
root=data/v3/native
snapshot=$root/weekly-46-12
if ! test -e "$root/checksums.json"; then
  .cpu/bin/python -m solar run "$root" --seed 1631 --policy weekly
fi
.cpu/bin/python -m solar verify "$root"
.cpu/bin/python -m solar snapshot "$root" --day 46 --hour 12 --policy weekly
if ! test -e "$snapshot/render.json"; then
  nvidia-smi --query-gpu=timestamp,memory.used,utilization.gpu --format=csv,noheader,nounits -l 1 >runs/v3/native-gpu.csv &
  pid=$!
  trap 'kill "$pid" || true' EXIT
  bash v3/rtx.sh "$snapshot" full
  kill "$pid"; trap - EXIT
fi
.cpu/bin/python tools/crops.py "$snapshot"
.cpu/bin/python - <<'PY'
from solar.io import *
root=Path('data/v3/native');folder=root/'weekly-46-12'
h=pd.read_parquet(root/'weekly/sensors.parquet')
t=pd.read_parquet(root/'weekly/truth.parquet')
a=pd.read_parquet(folder/'crops.parquet')
keys=['policy','seed','row','layout_hash','time']
a['time']=pd.to_datetime(a.timestamp,utc=True).dt.tz_convert('Asia/Dubai')
j=a.merge(t[keys+['sr']],on=keys,how='left',validate='many_to_one').merge(h[keys+['meter_w']],on=keys,validate='many_to_one',how='left')
assert len(a)>0 and len(a)==len(j)
np.testing.assert_allclose(j.sr_x,j.sr_y,rtol=0,atol=1e-12)
np.testing.assert_allclose(j.p_meas_w,j.meter_w_y,rtol=0,atol=1e-9,equal_nan=True)
p=np.loadtxt(folder/'poses.tum');base=np.loadtxt(root/'base.tum')
assert len(p)==len(base)==229 and np.allclose(p[:,:3],base[:,:3],atol=1e-9)
print('native',len(a),a.row.unique(),len(p))
write('runs/v3/native.json',dict(crops=len(a),frames=len(p),rows=sorted(a.row.unique()),null_meter=int(a.p_meas_w.isna().sum()),peak_mib=int(pd.read_csv('runs/v3/native-gpu.csv',header=None)[1].max()),**json.loads((folder/'render.json').read_text())))
PY
