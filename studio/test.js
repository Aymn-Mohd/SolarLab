import test from 'node:test'
import assert from 'node:assert/strict'
import { unzipSync, strFromU8 } from 'fflate'
import { Simulation, defaults, ac, robot, validate } from './engine.js'
import { dataset } from './dataset.js'
import './kimber.test.js'
const near = (x, y, tol = 1e-8) => assert.ok(Math.abs(x - y) <= tol, x + ' != ' + y)
const sim = (patch) => new Simulation({ ...defaults, ...patch })
test('reject sealed seeds, invalid dates and corridors', () => {
  for (const patch of [
    { seed: 3 },
    { rows: 2.5 },
    { date: '2027-02-30' },
    { pitch: 2 },
    { tau: -1 },
    { speed: 0 },
    { extra: true },
  ])
    assert.throws(() => validate({ ...defaults, ...patch }))
})
test('default mission and reserve exhaustion', () => {
  const a = sim(),
    b = sim({ battery: 1, startDelay: 10 })
  const r = robot(a.c, a.layout, 300)
  near(r.wh, 6.67840277778)
  near(r.duration, 282.85)
  near(r.traveled, 113.14)
  assert.equal(r.state, 'Complete')
  const stopped = robot(b.c, b.layout, 200)
  assert.equal(stopped.state, 'Depleted')
  near(stopped.wh, 1)
  near(stopped.traveled, robot(b.c, b.layout, 500).traveled)
})
test('reverse route continuity and idle energy', () => {
  const a = sim({ passes: 2, startDelay: 100 })
  near(robot(a.c, a.layout, 100).wh, (25 * 100) / 3600)
  const end = robot(a.c, a.layout, 800)
  near(end.x, -2)
  near(end.y, 3)
  near(end.traveled, 226.28)
})
test('night has no PV including diffuse light', () => {
  const a = sim({ hour: 0 })
  for (let i = 0; i < 120; i++) a.step()
  near(a.wh, 0)
  near(a.current.dc, 0)
  assert.ok(a.current.rover.wh > 0)
})
test('moving cloud, beam attenuation and clean sky control', () => {
  const a = sim(),
    b = sim({ cover: 0 }),
    d = sim({ cover: 100, tau: 5 })
  const first = a.current.panels.map((p) => p.cloud)
  assert.ok(new Set(first).size > 1)
  for (let i = 0; i < 300; i++) {
    near(a.step().clearAC, b.step().ac)
    d.step()
  }
  assert.notDeepEqual(
    a.current.panels.map((p) => p.cloud),
    first,
  )
  assert.ok(b.wh > a.wh && a.wh > d.wh)
  near(a.clearWh, b.wh)
  a.change({ tau: 0 })
  near(a.current.ac, b.current.ac)
})
test('no retroactive energy on edits and exact trapezoid accounting', () => {
  const a = sim()
  let expected = 0
  for (let i = 0; i < 200; i++) {
    if (i === 10) a.action('wash')
    if (i === 25) a.change({ cover: 100 })
    if (i === 35) a.action('dust')
    near(a.wh, expected)
    const before = a.current.ac
    const s = a.step()
    expected += (before + s.ac) / 7200
    near(s.wh, expected)
    near(
      s.rows.reduce((n, r) => n + r.wh, 0),
      s.wh,
    )
    for (const p of s.panels) near(p.dc, p.clean * p.sr, 1e-9)
  }
})
test('legacy law: rain threshold, soil, retained deposition and clean reference', () => {
  const a = sim({ rain: 60, soiling: 'legacy' }),
    b = sim({ soil: 1.6, soiling: 'legacy' }),
    d = sim({ soil: 0.35, soiling: 'legacy' })
  for (let i = 0; i < 360; i++) {
    a.step()
    b.step()
    d.step()
  }
  assert.ok(a.loss[1] > 0)
  a.step()
  assert.ok(a.loss.every((x) => x === 0))
  a.change({ rain: 0 })
  a.step()
  near(a.loss[1], 0)
  assert.ok(b.loss[1] > d.loss[1])
  near(b.loss[0], 0)
})
test('PVWatts no negative export, inverter limiting', () => {
  near(ac(0, 1000), 0)
  near(ac(0.001, 1000), 0)
  near(ac(1400, 1000), 960)
})
test('reproducible archive, joins and independent sampling interval', async () => {
  const spec = {
    config: defaults,
    events: [
      { t: 7, patch: { tau: 3 } },
      { t: 51, action: 'wash' },
    ],
    duration: 64,
    interval: 10,
  }
  const a = await dataset(spec),
    b = await dataset(spec),
    c = await dataset({ ...spec, interval: 1 })
  assert.deepEqual(a.bytes, b.bytes)
  near(a.manifest.ac_wh, c.manifest.ac_wh)
  assert.equal(a.manifest.samples, 8)
  const files = unzipSync(a.bytes)
  const lines = (k) =>
    strFromU8(files[k + '.csv'])
      .trim()
      .split('\n')
      .slice(1)
      .map((x) => x.split(','))
  const rows = lines('rows'),
    panels = lines('panels')
  const keys = new Set(rows.map((r) => r.slice(0, 3).join()))
  assert.equal(rows.length, 8 * 6)
  assert.equal(keys.size, rows.length)
  assert.equal(panels.length, 8 * 72)
  assert.ok(panels.every((r) => keys.has(r.slice(0, 3).join())))
  assert.equal(new Set(panels.map((r) => r.slice(0, 4).join())).size, panels.length)
  await assert.rejects(dataset({ ...spec, duration: 86400, interval: 1 }))
})
test('wheel spin = distance / radius, sides differ in turns; odometry ghost drifts with slip and bias', async () => {
  const { WHEEL_R, wheelSpin, odomStep, ODOM } = await import('./odometry.js')
  near(wheelSpin(1, 0, 0.245), 1 / WHEEL_R)
  near(wheelSpin(0, 0.5, 0.245), -wheelSpin(0, 0.5, -0.245))
  assert.ok(wheelSpin(1, 0.2, -0.245) > wheelSpin(1, 0.2, 0.245)) // left turn: right wheels roll farther
  let o = { x: 0, y: 0, yaw: 0 }
  for (let i = 0; i < 100; i++) o = odomStep(o, 0.5, 0, 1)
  near(o.yaw, 100 * ODOM.gyroBias, 1e-12)
  assert.ok(Math.hypot(o.x - 50, o.y) > 50 * ODOM.longSlip) // drifted from the true 50 m straight line
  const ideal = odomStep({ x: 0, y: 0, yaw: 0 }, 1, 0.1, 1, { longSlip: 0, latSlip: 0, gyroBias: 0, halfTrack: 0.31 })
  near(ideal.x, Math.cos(0.1)); near(ideal.y, Math.sin(0.1))
})
