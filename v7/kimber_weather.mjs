// Weather comparison: legacy v0.6 law vs the v0.7 pvlib Kimber default on the same dev seed.
// node v7/kimber_weather.mjs [seed]   (dev seeds 100-109 only). Writes data/v7/kimber/weather-<seed>.{json,csv}
// A: the v0.6 600 s paired protocol (flat, coupled 0) plus the v0.6 surface reference.
// B: 48 h full engine from 08:00 local, energy included.
// C: 20 d soiling-only horizon (engine soiling code, electrical read stubbed), hourly SR.
import { Simulation, defaults } from '../studio/engine.js'
import { writeFileSync, mkdirSync } from 'node:fs'
const seed = +(process.argv[2] ?? 100)
if (!(seed >= 100 && seed <= 109)) throw Error('dev seeds 100-109 only')
const out = 'data/v7/kimber'
mkdirSync(out, { recursive: true })
const H = 3600
// Start 08:00 local: 22:00 is +14 h, 10:00 is +2 h, 14:00 is +6 h.
const scenarios = {
  dry: [],
  light: [
    [14 * H, { rain: 2 }],
    [18 * H, { rain: 0 }],
  ], // 8 mm across local midnight
  'light-day': [
    [2 * H, { rain: 2 }],
    [6 * H, { rain: 0 }],
  ], // 8 mm inside one calendar day
  heavy: [
    [6 * H, { rain: 36 }],
    [7 * H, { rain: 0 }],
  ],
  dust: [[2 * H, 'dust']],
}
const dustSite = { wind: 8, soil: 1.6 }
const base = { seed, date: '2027-02-15', hour: 8 }
function apply(sim, e) {
  if (e === 'dust' || e === 'wash') sim.action(e)
  else sim.change(e)
}
function run(name, soiling, duration, every, cheap) {
  const sim = new Simulation({ ...defaults, ...base, ...(name === 'dust' ? dustSite : {}), soiling })
  if (cheap)
    sim.read = function () {
      return { ac: 0, clearAC: 0, cleanAC: 0, rows: this.loss.map((l) => ({ sr: 1 - l, ac: 0 })) }
    }
  const ev = scenarios[name],
    sr = []
  let k = 0
  for (let t = 0; t <= duration; t++) {
    if (t) sim.step()
    while (ev[k]?.[0] === t) apply(sim, ev[k++][1])
    if (t % every === 0) sr.push(sim.loss.map((l) => 1 - l))
  }
  return { sim, sr }
}
const mean = (a) => a.reduce((x, y) => x + y, 0) / a.length
function compare(a, b) {
  // rows 1..5 (row 0 is the clean reference)
  const d = a.sr.map((r, i) => r.map((x, j) => b.sr[i][j] - x).slice(1))
  const flat = d.flat()
  return {
    mean_sr_legacy: mean(a.sr.map((r) => mean(r.slice(1)))),
    mean_sr_kimber: mean(b.sr.map((r) => mean(r.slice(1)))),
    mean_dsr: mean(flat),
    max_abs_dsr: Math.max(...flat.map(Math.abs)),
    final_sr_row1_legacy: a.sr.at(-1)[1],
    final_sr_row1_kimber: b.sr.at(-1)[1],
    min_sr_row1_legacy: Math.min(...a.sr.map((r) => r[1])),
    min_sr_row1_kimber: Math.min(...b.sr.map((r) => r[1])),
    samples_abs_dsr_gt_0p005: d.filter((r) => r.some((x) => Math.abs(x) > 0.005)).length,
    samples: d.length,
  }
}
const report = { seed, start: base, dust_site: dustSite, protocol_600s: {}, energy_48h: {}, horizon_20d: {} }
// A. v0.6 paired protocol: 600 s, seed, dust 16, cover 0, wind 8, bearing 90, startDelay 580.
const v6 = { seed, coupled: 0, dust: 16, cover: 0, wind: 8, bearing: 90, startDelay: 580 }
const v6cases = { dry: {}, light: { rain: 2 }, heavy: { rain: 36 }, dust: { soil: 1.6 } }
for (const [name, patch] of Object.entries(v6cases)) {
  const r = {}
  for (const law of ['legacy', 'kimber', 'surface']) {
    const sim = new Simulation({
      ...defaults,
      ...v6,
      ...patch,
      ...(law === 'surface' ? { coupled: 1 } : { soiling: law }),
    })
    for (let t = 1; t <= 600; t++) {
      sim.step()
      if (name === 'dust' && t === 60) sim.action('dust')
    }
    r[law] = { sr_row1: sim.current.rows[1].sr, ac_w: sim.current.ac, lost_wh: sim.cleanWh - sim.wh }
  }
  r.dsr_row1_kimber_minus_legacy = r.kimber.sr_row1 - r.legacy.sr_row1
  report.protocol_600s[name] = r
}
// B. 48 h full engine, energy.
const rows = ['protocol,scenario,law,t_h,sr_r1,sr_r2,sr_r3,sr_r4,sr_r5']
for (const name of Object.keys(scenarios)) {
  const a = run(name, 'legacy', 48 * H, 600),
    b = run(name, 'kimber', 48 * H, 600)
  report.energy_48h[name] = {
    ...compare(a, b),
    ac_kwh_legacy: a.sim.wh / 1000,
    ac_kwh_kimber: b.sim.wh / 1000,
    soiling_loss_kwh_legacy: (a.sim.cleanWh - a.sim.wh) / 1000,
    soiling_loss_kwh_kimber: (b.sim.cleanWh - b.sim.wh) / 1000,
    d_ac_kwh: (b.sim.wh - a.sim.wh) / 1000,
  }
}
// C. 20 d soiling horizon, hourly samples.
for (const name of Object.keys(scenarios)) {
  const a = run(name, 'legacy', 20 * 86400, H, true),
    b = run(name, 'kimber', 20 * 86400, H, true)
  report.horizon_20d[name] = compare(a, b)
  for (const [law, x] of [
    ['legacy', a],
    ['kimber', b],
  ])
    x.sr.forEach((r, i) => rows.push(['20d', name, law, i, ...r.slice(1)].join(',')))
}
writeFileSync(out + `/weather-${seed}.json`, JSON.stringify(report, null, 1) + '\n')
writeFileSync(out + `/weather-${seed}.csv`, rows.join('\n') + '\n')
console.log(JSON.stringify(report, null, 1))
