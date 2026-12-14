"""Micro-timing: 40 bisection steps with Plant.evaluate(...)['dc'] vs Plant.dc (fresh caches each repeat)."""
import time
import numpy as np
from v8.energy import study as st, weather as wx
df, meta = wx.load_csv('data/v8energy/weather/dubai_sarah3_2023.csv')
day = st.pick_days(df)
hrs = st.hours_for(df[(df.index >= day) & (df.index < day + np.timedelta64(1, 'D'))], meta)
ref = max(hrs, key=lambda h: h.beam + h.diffuse)
res = {}
for name in ('evaluate', 'dc'):
    best = 1e9
    for _ in range(3):
        plant = st.Plant(st.el.cec_module())
        site = st.Site(100, plant.module); shade = st.Shade(site)
        tb = shade.beam(ref, casters=False); clean = np.ones_like(tb)
        half = np.zeros_like(tb, bool); half[:, 6:, :] = True
        t = time.perf_counter(); out = []
        for k in range(40):
            x = (k + .5) / 40
            m = np.where(half, x * tb, tb)
            out.append(plant.evaluate(ref, m, clean)['dc'] if name == 'evaluate' else plant.dc(ref, m, clean))
        best = min(best, time.perf_counter() - t)
    res[name] = (round(best, 4), out)
print({k: v[0] for k, v in res.items()}, 'equal', res['evaluate'][1] == res['dc'][1])
