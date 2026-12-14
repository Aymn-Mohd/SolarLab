"""Direct pvlib reference and rolling-window parity control, distinct from the interactive law."""
from pathlib import Path
import pvlib,pandas as pd,numpy as np,json
index=pd.date_range('2027-01-01',periods=60*24,freq='h',tz='Asia/Dubai')
rain=pd.Series(0.,index=index)
rain.iloc[47:49]=3.
rain.iloc[49]=.1
rain.iloc[960]=7.
ref=pvlib.soiling.kimber(rain,cleaning_threshold=6,soiling_loss_rate=.0015,grace_period=14,max_soiling=.30,initial_soiling=.12,manual_wash_dates=[index[720].date()])
v=.12;grace=-1;loss=[]
for i in range(len(rain)):
 if rain.iloc[max(0,i-23):i+1].sum()>6:grace=i+14*24
 if i<grace or i==720:v=0
 elif i:v=min(.3,v+.0015/24)
 loss.append(v)
err=float(np.abs(ref-loss).max())
assert err<1e-10 and ref.iloc[48]>0 and ref.iloc[49]==0
pd.DataFrame(dict(rain_mm=rain,loss=ref,sr=1-ref,reimplementation=loss)).to_csv('data/v6/kimber.csv')
print(json.dumps(dict(version=pvlib.__version__,hours=len(ref),max_error=err)))
