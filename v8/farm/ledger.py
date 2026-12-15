"""Site-wide panel state that never depends on tile residency.

A minimal bookkeeping container keyed by catalogue panel ID. The soiling and
power numbers here are placeholders for tests; the real energy and soiling
models stay in the existing SolarLab packages and should write into this ledger
(or an equivalent) rather than into tile-resident scene objects.
"""
import hashlib
import json


class SiteLedger:
    def __init__(self, farm):
        self.state = {e['id']: dict(string=e['string'], row=e['row_id'], soiling=0.0, wh=0.0, cleanings=0, faults=[],
                                    temperature_c=None)
                      for e in farm.panels()}
        self.events = []

    def advance(self, hours, power_w, soiling_per_day=0.0015, temperature_c=None):
        """Advance every panel, resident or not. power_w: {id: W} or a single float."""
        for pid, s in self.state.items():
            p = power_w.get(pid, 0.0) if isinstance(power_w, dict) else float(power_w)
            s['wh'] += p * (1 - s['soiling']) * hours
            s['soiling'] = min(.30, s['soiling'] + soiling_per_day * hours / 24)
            if temperature_c is not None:
                s['temperature_c'] = temperature_c
        self.events.append(dict(op='advance', hours=hours))

    def wash(self, ids):
        for pid in sorted(ids):
            self.state[pid]['soiling'] = 0.0
            self.state[pid]['cleanings'] += 1
        self.events.append(dict(op='wash', ids=sorted(ids)))

    def fault(self, pid, code):
        self.state[pid]['faults'].append(code)
        self.events.append(dict(op='fault', id=pid, code=code))

    def checksum(self):
        return hashlib.sha256(json.dumps(self.state, sort_keys=True).encode()).hexdigest()
