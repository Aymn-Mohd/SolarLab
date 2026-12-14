// v0.7 soiling default: pvlib Kimber with a rolling 24 h rain sum. Imported by test.js.
import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, mkdtempSync, writeFileSync, rmSync } from 'node:fs'
import { execFileSync } from 'node:child_process'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { unzipSync, strFromU8 } from 'fflate'
import { Simulation, defaults, validate, VERSION } from './engine.js'
import { dataset } from './dataset.js'
import { kimberInit, kimberStep, kimberAction, rainWindow, inGrace, upgrade, law, KIMBER } from './kimber.js'
const here = (p) => new URL(p, import.meta.url).pathname
const fixture = JSON.parse(readFileSync(here('./kimber.fixture.json')))
const sim = (patch) => new Simulation({ ...defaults, ...patch })
const stub = (initial) => {
  const a = { c: { rain: 0, rate: 0, soil: 1, wind: 2, moisture: 0 }, factors: [1], loss: [initial] }
  a.kimber = kimberInit(a.loss)
  return a
}
test('Kimber is the default law for new runs, legacy stays named', () => {
  assert.equal(VERSION, '0.7-dev')
  assert.equal(defaults.soiling, 'kimber')
  assert.equal(law(sim().c), 'pvlib-kimber-rolling-24h')
  assert.equal(law(sim({ soiling: 'legacy' }).c), 'legacy-calendar-day-reset')
  assert.equal(law(sim({ coupled: 1 }).c), 'surface-extension')
  assert.throws(() => validate({ ...defaults, soiling: 'iec61853' }))
  assert.throws(() => sim().change({ soiling: 'legacy' }), /new run/)
})
test('replays pvlib.soiling.kimber fixtures exactly', () => {
  assert.equal(fixture.pvlib, '0.16.1')
  for (const [name, f] of Object.entries(fixture.cases)) {
    const a = stub(f.initial),
      wash = new Set(f.wash)
    assert.ok(Math.abs(Math.min(KIMBER.max, f.initial) - f.loss[0]) < 1e-12, name)
    for (let i = 1; i < f.rain.length; i++) {
      a.c.rain = (f.rain[i] * 3600) / f.dt
      a.c.rate = f.rate * 100
      kimberStep(a, f.dt)
      if (wash.has(i)) kimberAction(a, 'wash')
      assert.ok(Math.abs(a.loss[0] - f.loss[i]) < 1e-12, name + ' step ' + i + ': ' + a.loss[0] + ' vs ' + f.loss[i])
    }
  }
})
test('rolling 24 h window cleans rain across local midnight; legacy calendar day does not', () => {
  const k = sim({ hour: 23, rain: 4 }),
    l = sim({ hour: 23, rain: 4, soiling: 'legacy' })
  for (let t = 1; t <= 7200; t++) {
    k.step(), l.step()
    if (t === 5400) assert.ok(k.loss[1] > 0 && !inGrace(k.kimber)) // exactly 6 mm: not > threshold
    if (t === 5401) assert.ok(k.loss.every((x) => x === 0) && inGrace(k.kimber))
  }
  assert.ok(Math.abs(rainWindow(k.kimber) - 8) < 1e-9)
  assert.ok(l.loss[1] > 0 && l.grace === 0)
})
test('grace lasts 14 d after the last qualifying window, then deposition restarts from zero', () => {
  const a = stub(0.1)
  a.c.rate = 0.3
  a.c.rain = 7
  kimberStep(a, 3600) // 7 mm in hour 1: event at t = 1 h, window stays > 6 mm until t = 24 h
  a.c.rain = 0
  for (let h = 2; h < 24 + 14 * 24; h++) {
    kimberStep(a, 3600)
    assert.equal(a.loss[0], 0, 'hour ' + h)
  }
  assert.equal(a.kimber.event, 24 * 3600)
  kimberStep(a, 3600)
  assert.ok(Math.abs(a.loss[0] - 0.003 / 24) < 1e-15)
})
test('wash zeroes without grace; dust pulse is erased inside grace; row 0 stays the clean reference', () => {
  const a = sim({ rate: 3, wind: 8 })
  for (let i = 0; i < 300; i++) a.step()
  a.action('wash')
  assert.ok(a.loss.every((x) => x === 0) && !inGrace(a.kimber))
  a.step()
  assert.ok(a.loss[1] > 0 && a.loss[0] === 0)
  a.action('dust')
  assert.ok(a.loss[1] > 0.05 && a.loss[0] === 0)
  const before = a.loss[1]
  a.step()
  assert.ok(a.loss[1] > before)
  const b = sim({ rain: 60 })
  for (let i = 0; i < 361; i++) b.step()
  assert.ok(inGrace(b.kimber))
  b.action('dust')
  assert.ok(b.loss[1] >= 0.05)
  b.step()
  assert.equal(b.loss[1], 0)
  assert.ok(b.current.rows[0].sr === 1)
})
test('surface extension is unchanged by the soiling choice', () => {
  const a = sim({ coupled: 1, rain: 3, wind: 8 }),
    b = sim({ coupled: 1, rain: 3, wind: 8, soiling: 'legacy' })
  for (let i = 0; i < 900; i++) {
    a.step(), b.step()
    if (i === 100) a.action('dust'), b.action('dust')
  }
  assert.deepEqual(a.current.rows, b.current.rows)
  assert.equal(a.wh, b.wh)
})
test('archive records law, resolved config and rolling rain; v0.6 specs upgrade to legacy', async () => {
  const spec = { config: { ...defaults, hour: 23, rain: 4 }, events: [{ t: 30, action: 'wash' }], duration: 60, interval: 30 }
  const { bytes, manifest } = await dataset(spec)
  assert.equal(manifest.soiling_law, 'pvlib-kimber-rolling-24h')
  assert.match(manifest.soiling_reference, /IEC 61724-1/)
  assert.doesNotMatch(JSON.stringify(manifest), /61853/)
  const files = unzipSync(bytes)
  assert.equal(JSON.parse(strFromU8(files['experiment.json'])).config.soiling, 'kimber')
  const farm = strFromU8(files['farm.csv']).trim().split('\n'),
    head = farm[0].split(',')
  assert.deepEqual(head.slice(-2), ['rain_24h_mm', 'kimber_grace'])
  assert.ok(Math.abs(+farm.at(-1).split(',').at(-2) - (4 * 60) / 3600) < 1e-9)
  const old = { version: '0.6-dev', config: { ...defaults, soiling: undefined }, events: [], duration: 10, interval: 10 }
  delete old.config.soiling
  assert.equal(upgrade(old).config.soiling, 'legacy')
  assert.equal(upgrade({ ...old, version: VERSION }).config.soiling, undefined)
  const legacy = await dataset({ ...upgrade(old) })
  assert.equal(legacy.manifest.soiling_law, 'legacy-calendar-day-reset')
  const blank = strFromU8(unzipSync(legacy.bytes)['farm.csv']).trim().split('\n').at(-1).split(',')
  assert.deepEqual(blank.slice(-2), ['', ''])
})
test('CLI selects the law and accepts v0.6 specs as named legacy', () => {
  const dir = mkdtempSync(join(tmpdir(), 'kimber-cli-'))
  try {
    const cli = (...args) => JSON.parse(execFileSync('node', [here('./cli.js'), ...args], { cwd: dir, stdio: 'pipe' }).toString())
    assert.equal(cli('default', join(dir, 'k.zip')).soiling_law, 'pvlib-kimber-rolling-24h')
    assert.equal(cli('default', join(dir, 'l.zip'), '--soiling', 'legacy').soiling_law, 'legacy-calendar-day-reset')
    const old = { version: '0.6-dev', config: { ...defaults }, events: [], duration: 20, interval: 10 }
    delete old.config.soiling
    writeFileSync(join(dir, 'old.json'), JSON.stringify(old))
    assert.equal(cli(join(dir, 'old.json'), join(dir, 'o.zip')).soiling_law, 'legacy-calendar-day-reset')
    assert.equal(cli(join(dir, 'old.json'), join(dir, 'p.zip'), '--soiling', 'kimber').soiling_law, 'pvlib-kimber-rolling-24h')
    assert.throws(() => cli('default', join(dir, 'x.zip'), '--soiling', 'iec'), /Command failed/)
  } finally {
    rmSync(dir, { recursive: true })
  }
})
test('twin clock checkpoints Kimber state and resumes bit-identically inside an open rain window', () => {
  const dir = mkdtempSync(join(tmpdir(), 'kimber-clock-'))
  try {
    const clock = here('../twin/clock.mjs')
    const run = (cfg, ck) => {
      writeFileSync(join(dir, 'c.json'), JSON.stringify(cfg))
      const args = [clock, join(dir, 'c.json')]
      if (ck) writeFileSync(join(dir, 'k.json'), JSON.stringify(ck)), args.push(join(dir, 'k.json'))
      return execFileSync('node', args, { maxBuffer: 1 << 28 }).toString().trim().split('\n').map((l) => JSON.parse(l))
    }
    const cfg = {
      seed: 101,
      duration: 4 * 3600,
      period: 300,
      studio: { hour: 23, dust: 12 },
      events: [
        { t: 600, patch: { rain: 4 } },
        { t: 9000, patch: { rain: 0 } },
        { t: 12000, action: 'dust' },
      ],
    }
    const full = run(cfg)
    const k = 10 // t = 3000 s: rain window open, before the clean at 600 + 5400 s
    assert.ok(full[k].checkpoint.state.kimber.seg.length === 1)
    assert.equal(full[k].checkpoint.state.law, 'pvlib-kimber-rolling-24h')
    const rest = run(cfg, full[k].checkpoint)
    assert.equal(rest.length, full.length - k - 1)
    for (let i = 0; i < rest.length; i++) assert.deepEqual(rest[i].s, full[k + 1 + i].s)
    const clean = full.find((l) => l.s.t === 6300)
    assert.ok(clean.s.rows.every((r) => r.sr === 1))
    // A v0.6 checkpoint (no kimber, no soiling) resumes under the named legacy law.
    const v06 = structuredClone(full[k].checkpoint)
    delete v06.state.kimber
    delete v06.state.law
    delete v06.state.c.soiling
    const old = run(cfg, v06)
    assert.equal(old[0].checkpoint.state.c.soiling, 'legacy')
    assert.equal(old[0].checkpoint.state.law, 'legacy-calendar-day-reset')
  } finally {
    rmSync(dir, { recursive: true })
  }
})
