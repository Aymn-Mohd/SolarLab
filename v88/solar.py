"""Clear-sky inputs only, never a lookup table of PV output."""
import pvlib,pandas as pd,numpy as np,json,sys
from pathlib import Path
layout=json.loads(Path(sys.argv[1]).read_text())
lat,lon,tz=(25.2,55.3,'Asia/Dubai')
# Fallback for archived smoke fixtures. All generated presets override this table below.
location=pvlib.location.Location(lat,lon,tz=tz,altitude=16)
times=pd.date_range('2027-02-15',periods=24,freq='h',tz=tz)
s=location.get_solarposition(times);irr=location.get_clearsky(times)
rows=[]
for i,t in enumerate(times):
 e=float(s.apparent_elevation.iloc[i]);a=float(s.azimuth.iloc[i])
 E,A=np.deg2rad([e,a])
 if layout.get('power'):
  record=layout['power'][i]
  e,a=record['sun_elevation_deg'],record['sun_azimuth_deg']
  E,A=np.deg2rad([e,a])
  irr.loc[t,['dni','dhi']]=record['dni_w_m2'],record['dhi_w_m2']
 rows.append(dict(hour=i,elevation=e,azimuth=a,dni=float(irr.dni.iloc[i]),dhi=float(irr.dhi.iloc[i]),east=float(np.cos(E)*np.sin(A)),north=float(np.cos(E)*np.cos(A)),up=float(np.sin(E)),am=float(pvlib.atmosphere.get_relative_airmass(90-e)) if e>0 else None))
with Path(sys.argv[2]).open('x') as file:json.dump(rows,file,allow_nan=False)
