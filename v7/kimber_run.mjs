// JS side of the pvlib parity check. node v7/kimber_run.mjs scenario.json > out.json
// module: drive studio/kimber.js directly with uniform steps (one row, rate multiplier 1).
// engine: drive the real 1 s Studio Simulation with events (dataset.js ordering: step, then events at t).
import { readFileSync } from 'node:fs'
import { kimberInit, kimberStep, kimberAction } from '../studio/kimber.js'
import { Simulation, defaults } from '../studio/engine.js'
const sc = JSON.parse(readFileSync(process.argv[2]))
let out
if (sc.mode === 'module') {
  const a = { c: { rain: 0, rate: 0, soil: 1, wind: 2, moisture: 0 }, factors: [1], loss: [sc.initial] }
  a.kimber = kimberInit(a.loss)
  const washes = new Set(sc.wash ?? []),
    loss = [Math.min(0.3, sc.initial)]
  for (let i = 1; i < sc.rain.length; i++) {
    a.c.rain = (sc.rain[i] * 3600) / sc.dt // mm in the step -> mm/h over the step
    a.c.rate = sc.rate[i] * 100 // fraction/day -> pp/day
    kimberStep(a, sc.dt)
    if (washes.has(i)) kimberAction(a, 'wash')
    loss.push(a.loss[0])
  }
  out = { loss }
} else {
  const sim = new Simulation({ ...defaults, ...sc.config })
  const samples = [],
    ev = sc.events
  let k = 0
  for (let t = 0; t <= sc.duration; t++) {
    if (t) sim.step()
    while (ev[k]?.t === t) {
      const e = ev[k++]
      if (e.action) sim.action(e.action)
      else sim.change(e.patch)
    }
    if (t % sc.every === 0) samples.push([t, ...sim.current.rows.map((r) => 1 - r.sr)])
  }
  out = { factors: sim.factors, c: sim.initial, samples }
}
process.stdout.write(JSON.stringify(out))
