"""Scalar vs vectorized pvlib iam.physical / sapm_cell bit-equality over a weather year."""
import sys
import numpy as np
import pvlib
from v8.energy import weather as wx, study as st
df, meta = wx.load_csv(sys.argv[1])
hrs = st.hours_for(df, meta)
aoi = np.array([h.aoi for h in hrs])
sc = np.array([float(pvlib.iam.physical(a)) for a in aoi])
ve = np.asarray(pvlib.iam.physical(aoi), float)
same = np.array_equal(sc, ve, equal_nan=True)
print('iam scalar==vector', same, int((sc != ve).sum() - (np.isnan(sc) & np.isnan(ve)).sum()))
p = pvlib.temperature.TEMPERATURE_MODEL_PARAMETERS['sapm']['open_rack_glass_polymer']
E = np.array([h.beam * (0 if not np.isfinite(m) else m) + h.diffuse for h, m in zip(hrs, sc)])
ta = np.array([h.temp_air for h in hrs]); ws = np.array([h.wind for h in hrs])
s2 = np.array([float(pvlib.temperature.sapm_cell(e, t, w, **p)) for e, t, w in zip(E, ta, ws)])
v2 = np.asarray(pvlib.temperature.sapm_cell(E, ta, ws, **p), float)
print('sapm scalar==vector', np.array_equal(s2, v2), int((s2 != v2).sum()))
