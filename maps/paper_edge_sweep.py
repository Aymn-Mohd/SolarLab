"""Edge-band dust profile sweep: how sensitive is the lower-edge mismatch multiplier to the assumed profile?

Sweeps band height, edge-to-centre gradient, monotone vs inverted profile and area-mean SR on full72 and
half144 strings (12 modules), reusing the clear-sky hours and string evaluation of paper_energy_electrical.
Multiplier = DC loss fraction / optical loss fraction (same definition as the bypass study).
Dev seed 100 conditions only; synthetic and uncalibrated.

    python3 maps/paper_edge_sweep.py docs/paper/edge_sweep.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from maps.paper_energy_electrical import (MODULES_PER_STRING, SITES, TOPOLOGIES, clearsky_day,
                                          edge_from_soiling_monotone, eval_string_hour)
from v8.energy import electrical as el

HEIGHTS = (1 / 12, 1 / 6, 1 / 4, 1 / 3, 1 / 2, 1.0)  # band height as a fraction of module height
GRADIENTS = (1.0, 0.5, 0.0)  # loss at band top / loss at band bottom (1 = flat band)
SRS = (0.95, 0.90, 0.85, 0.80, 0.75)
DIRTY = (12, 6, 3)  # modules carrying the band; string-mean SR held by scaling their loss by 12/k
TAU_FLOOR = 0.05  # thickest allowed cell transmission; profiles needing less are skipped as infeasible


def band(loss: float, shape: tuple[int, int], height: float, gradient: float, inverted: bool,
         dirty: int = MODULES_PER_STRING) -> np.ndarray | None:
    """String transmission map: dust in the bottom `height` of the first `dirty` modules, row loss linear in row."""
    r, c = shape
    n = max(1, round(height * r))
    w = 1.0 - (1.0 - gradient) * np.arange(n) / max(1, n - 1)  # index 0 = bottom edge row
    if inverted:
        w = w[::-1]
    row_loss = loss * MODULES_PER_STRING / dirty * r * w / w.sum()
    if row_loss.max() > 1.0 - TAU_FLOOR:
        return None
    t = np.ones((MODULES_PER_STRING, r, c))
    t[:dirty, r - n:, :] = (1.0 - row_loss[::-1])[None, :, None]  # flip so index 0 lands on the bottom row
    assert abs(t.mean() - (1.0 - loss)) < 1e-9
    return t


def main():
    out = Path(sys.argv[1] if len(sys.argv) > 1 else 'docs/paper/edge_sweep.json')
    inv = el.Inverter()
    models = {t: el.StringModel(el.cec_module(topology=t), modules_per_string=MODULES_PER_STRING) for t in TOPOLOGIES}
    rows = []
    for site_key, site in SITES.items():
        hours = clearsky_day(site, '2027-06-21', 1.0)
        noon = max(hours, key=lambda h: h['poa_eff'])
        for topo, sm in models.items():
            ones = np.ones((MODULES_PER_STRING,) + sm.m.shape)
            c_noon = eval_string_hour(sm, inv, noon, ones)['dc_w']
            c_day = sum(eval_string_hour(sm, inv, h, ones)['dc_w'] for h in hours)

            def score(tau, loss, **kw):
                res = eval_string_hour(sm, inv, noon, tau)
                day = sum(eval_string_hour(sm, inv, h, tau)['dc_w'] for h in hours)
                rows.append(dict(site=site_key, topology=topo, sr=sr, **kw,
                                 dc_loss_pct=round(100 * (1 - res['dc_w'] / c_noon), 2),
                                 mult=round((1 - res['dc_w'] / c_noon) / loss, 3),
                                 daily_mult=round((1 - day / c_day) / loss, 3),
                                 bypass_active=res['bypass_active'], bypass_total=res['bypass_total']))

            for sr in SRS:
                loss = 1.0 - sr
                score(edge_from_soiling_monotone(loss, sm.m.shape, MODULES_PER_STRING), loss,
                      profile='fill_monotone', height=None, gradient=None)
                score(np.full_like(ones, sr), loss, profile='uniform', height=1.0, gradient=1.0)
                for h in HEIGHTS:
                    for g in GRADIENTS:
                        for inverted in ((False,) if g == 1.0 else (False, True)):
                            for k in DIRTY:
                                tau = band(loss, sm.m.shape, h, g, inverted, k)
                                if tau is None:
                                    continue
                                score(tau, loss, profile='inverted' if inverted else 'monotone',
                                      height=round(h, 4), gradient=g, dirty_modules=k)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(dict(
        meta=dict(heights=HEIGHTS, gradients=GRADIENTS, srs=SRS, dirty_modules=DIRTY, tau_floor=TAU_FLOOR,
                  note='Synthetic clear-sky summer solstice, cell-resolved CEC + bypass diodes; uncalibrated.'),
        rows=rows), indent=1))
    for topo in TOPOLOGIES:
        b = [r for r in rows if r['topology'] == topo and r['profile'] in ('monotone', 'inverted')]
        m = [r['mult'] for r in b]
        on = [r for r in b if r['bypass_active'] > 0]
        print(f"{topo}: {len(b)} band configs, noon mult {min(m):.2f}-{max(m):.2f}, bypass on in {len(on)}")
        for k in DIRTY:
            bk = [r for r in b if r['dirty_modules'] == k]
            mk = [r['mult'] for r in bk]
            print(f"  dirty {k:2d}/12: n={len(bk)} mult {min(mk):.2f}-{max(mk):.2f} median {np.median(mk):.2f}, "
                  f"bypass on {sum(r['bypass_active'] > 0 for r in bk)}")
    print('wrote', out)


if __name__ == '__main__':
    main()
