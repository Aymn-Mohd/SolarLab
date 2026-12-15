// Legacy-compatibility regression: the named legacy law and the surface extension must reproduce the
// v0.6 engine (source 232b296) bit for bit, in Studio and in the twin clock, including resume of a
// v0.6 checkpoint. Run from the repo root: node v7/kimber_legacy.mjs
import { execFileSync } from 'node:child_process'
import { mkdirSync, writeFileSync, readFileSync } from 'node:fs'
import assert from 'node:assert/strict'
const out = 'data/v7/kimber',
  ref = out + '/ref-v06'
for (const d of ['studio', 'twin']) mkdirSync(ref + '/' + d, { recursive: true })
for (const f of ['studio/engine.js', 'studio/surface.js', 'twin/clock.mjs'])
  writeFileSync(ref + '/' + f, execFileSync('git', ['show', '232b296:' + f]))
const Old = await import('../' + ref + '/studio/engine.js'),
  New = await import('../studio/engine.js')
const dunes = JSON.parse(readFileSync('v6/dunes.json')).config
const base = { seed: 100, dust: 16, cover: 0, wind: 8, bearing: 90, startDelay: 580 }
const cases = {
  dry: {},
  light: { rain: 2 },
  heavy: { rain: 36 },
  dust: { soil: 1.6, wind: 7 },
  midnight: { hour: 23.5, rain: 4 },
  uneven: { ...dunes, rain: 0, cover: 0, bearing: 90 },
}
const events = [
  [200, (s) => s.action('dust')],
  [900, (s) => s.change({ rain: 30, wind: 3 })],
  [1500, (s) => s.action('wash')],
  [1700, (s) => s.change({ rain: 0 })],
]
const report = { studio: {}, clock: {} }
for (const coupled of [0, 1])
  for (const [name, patch] of Object.entries(cases)) {
    const a = new Old.Simulation({ ...Old.defaults, ...base, coupled, ...patch }),
      b = new New.Simulation({ ...New.defaults, ...base, coupled, ...patch, soiling: 'legacy' })
    let max = 0
    for (let t = 1; t <= 2400; t++) {
      a.step(), b.step()
      for (const [k, f] of events) if (k === t) f(a), f(b)
      const x = a.current,
        y = b.current
      assert.deepEqual(y.rows, x.rows)
      assert.equal(y.wh, x.wh)
      assert.deepEqual(b.loss, a.loss)
      assert.equal(b.grace, a.grace)
      max = Math.max(max, Math.abs(y.ac - x.ac))
    }
    assert.equal(max, 0)
    report.studio[(coupled ? 'surface-' : 'legacy-') + name] = { steps: 2400, max_ac_diff_w: max, final_sr_row1: b.current.rows[1].sr }
  }
// Twin clock: v0.6 clock vs new clock, fresh and resumed from a v0.6 checkpoint.
const tmp = out + '/tmp'
mkdirSync(tmp, { recursive: true })
const run = (clock, cfg, ck) => {
  writeFileSync(tmp + '/cfg.json', JSON.stringify(cfg))
  const args = [clock, tmp + '/cfg.json']
  if (ck) writeFileSync(tmp + '/ck.json', JSON.stringify(ck)), args.push(tmp + '/ck.json')
  return execFileSync('node', args, { maxBuffer: 1 << 30 })
    .toString()
    .trim()
    .split('\n')
    .map((l) => JSON.parse(l))
}
const ev = [
  { t: 120, action: 'dust' },
  { t: 500, patch: { rain: 30 } },
  { t: 1300, action: 'wash' },
  { t: 1400, patch: { rain: 0, wind: 4 } },
]
for (const coupled of [0, 1]) {
  const studio = { dust: 16, wind: 8, coupled }
  const cfg = { seed: 100, duration: 2400, period: 60, events: ev, studio }
  const a = run(ref + '/twin/clock.mjs', cfg),
    b = run('twin/clock.mjs', { ...cfg, studio: { ...studio, soiling: 'legacy' } })
  assert.equal(a.length, b.length)
  for (let i = 0; i < a.length; i++) assert.deepEqual(b[i].s, a[i].s)
  // Resume the new clock from a v0.6 checkpoint (no kimber state, no soiling key) with the v0.6 config.
  const k = 12,
    c = run('twin/clock.mjs', cfg, a[k].checkpoint)
  assert.equal(c[0].checkpoint.state.c.soiling, 'legacy')
  assert.equal(c[0].checkpoint.state.law, coupled ? 'surface-extension' : 'legacy-calendar-day-reset')
  for (let i = 0; i < c.length; i++) assert.deepEqual(c[i].s, a[k + 1 + i].s)
  // The same v0.6 config started fresh under v0.7 is a new run and uses the Kimber default (flat only).
  const d = run('twin/clock.mjs', cfg)
  assert.equal(d[0].checkpoint.state.law, coupled ? 'surface-extension' : 'pvlib-kimber-rolling-24h')
  report.clock[coupled ? 'surface' : 'legacy'] = {
    samples: a.length,
    identical_fresh: true,
    resumed_from_v06_checkpoint_at: a[k].checkpoint.next,
    identical_resumed: true,
    fresh_v06_config_law_v07: d[0].checkpoint.state.law,
  }
}
writeFileSync(out + '/legacy_regression.json', JSON.stringify(report, null, 1) + '\n')
console.log(JSON.stringify(report, null, 1))
