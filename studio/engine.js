// SolarLab Studio: SI, UTC milliseconds, east/north/up, fixed local UTC offset.
import {ground,contact,advance,surface} from './surface.js'
import {SOILING,kimberInit,kimberStep,kimberAction} from './kimber.js'
export const VERSION = '0.7-dev',
  D = Math.PI / 180,
  TILE = 512,
  SIZE = 256,
  HEIGHT = 120
export const defaults = {
  soiling:'kimber',
  coupled:0, grade:0,cross:0,rollHeight:0,rough:0,rut:0,terrainSeed:100,
  seed: 100,
  date: '2027-02-15',
  hour: 12,
  latitude: 25.2,
  longitude: 55.3,
  offset: 4,
  rows: 6,
  columns: 12,
  pitch: 6,
  tilt: 25,
  width: 1.134,
  length: 2.278,
  rating: 570,
  speed: 0.4,
  battery: 480,
  drive: 60,
  idle: 15,
  payload: 10,
  startDelay: 0,
  passes: 1,
  cover: 70,
  tau: 1.8,
  wind: 2,
  bearing: 75,
  air: 25,
  turbidity: 4.5,
  albedo: 0.25,
  dust: 12,
  rate: 0.15,
  moisture: 0,
  soil: 1,
  rain: 0,
}
export const limits = {
  coupled:[0,1,1],grade:[-8,8,.1],cross:[-8,8,.1],rollHeight:[0,.25,.01],rough:[0,.025,.001],rut:[0,.05,.001],terrainSeed:[100,109,1],
  seed: [5, 2147483647, 1],
  hour: [0, 23.99, 0.01],
  latitude: [-80, 80, 0.01],
  longitude: [-180, 180, 0.01],
  offset: [-12, 14, 0.25],
  rows: [2, 20, 1],
  columns: [2, 40, 1],
  pitch: [2, 15, 0.1],
  tilt: [0, 65, 1],
  width: [0.5, 2.5, 0.001],
  length: [1, 3, 0.001],
  rating: [100, 900, 1],
  speed: [0.1, 3, 0.1],
  battery: [1, 2000, 1],
  drive: [0, 300, 1],
  idle: [0, 80, 1],
  payload: [0, 100, 1],
  startDelay: [0, 3600, 1],
  passes: [1, 10, 1],
  cover: [0, 100, 1],
  tau: [0, 8, 0.1],
  wind: [0, 20, 0.1],
  bearing: [0, 360, 1],
  air: [-10, 60, 1],
  turbidity: [1.5, 10, 0.1],
  albedo: [0, 1, 0.01],
  dust: [0, 30, 0.1],
  rate: [0, 3, 0.01],
  moisture: [0, 100, 1],
  soil: [0.35, 1.6, 0.05],
  rain: [0, 60, 0.5],
}
export const weather = [
  'cover',
  'tau',
  'wind',
  'bearing',
  'air',
  'turbidity',
  'albedo',
  'rate',
  'moisture',
  'soil',
  'rain',
]
export function validate(c) {
  for (const k of Object.keys(c)) if (!Object.hasOwn(defaults, k)) throw Error('Unknown field ' + k)
  for (const [k, [lo, hi, step]] of Object.entries(limits)) {
    if (!Number.isFinite(c[k]) || c[k] < lo || c[k] > hi || (step === 1 && !Number.isInteger(c[k])))
      throw Error(k + ' must be ' + lo + '–' + hi)
  }
  if (
    !/^\d{4}-\d\d-\d\d$/.test(c.date) ||
    !Number.isFinite(Date.parse(c.date)) ||
    new Date(c.date).toISOString().slice(0, 10) !== c.date
  )
    throw Error('Invalid start date')
  if (!SOILING.includes(c.soiling)) throw Error('soiling must be ' + SOILING.join(' or '))
  if (c.pitch - c.length * Math.cos(c.tilt * D) < 0.75)
    throw Error('Increase pitch for rover clearance (0.75 m minimum gap).')
}
function random(seed) {
  let n = seed >>> 0
  return () => {
    n = (Math.imul(1664525, n) + 1013904223) >>> 0
    return n / 4294967296
  }
}
const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x))
const lerp = (a, b, t) => a + (b - a) * t
function sample(grid, n, x, y) {
  const i = Math.floor(x),
    j = Math.floor(y),
    a = x - i,
    b = y - j,
    m = n - 1,
    u0 = i & m,
    u1 = (i + 1) & m,
    r0 = (j & m) * n,
    r1 = ((j + 1) & m) * n
  return lerp(lerp(grid[r0 + u0], grid[r0 + u1], a), lerp(grid[r1 + u0], grid[r1 + u1], a), b)
}
// A spatial optical field, generated from seed, never a power or irradiance map.
// A one-entry cache avoids retaining an unbounded sequence of experimental seeds.
let cachedCloud
export function cloudField(seed) {
  if (cachedCloud?.seed === seed && cachedCloud) return cachedCloud.pixels.slice()
  const rng = random(seed ^ 0x6ec438)
  const pixels = new Uint8Array(SIZE * SIZE),
    raw = new Float32Array(pixels.length)
  for (const [n, w] of [
    [8, 0.5],
    [16, 0.28],
    [32, 0.14],
    [64, 0.08],
  ]) {
    const layer = Float32Array.from({ length: n * n }, rng)
    for (let i = 0; i < raw.length; i++)
      raw[i] += w * sample(layer, n, ((i % SIZE) * n) / SIZE, (Math.floor(i / SIZE) * n) / SIZE)
  }
  // Quantile transform gives approximately the requested areal cover.
  const order = Uint32Array.from(raw.keys()).sort((a, b) => raw[a] - raw[b])
  order.forEach((i, k) => (pixels[i] = Math.floor((256 * k) / order.length)))
  cachedCloud = {seed, pixels: pixels.slice()}
  return pixels
}
export function cloudAt(field, x, y, cover) {
  if (cover === 100) return 1
  const f = sample(field, SIZE, (x * SIZE) / TILE, (y * SIZE) / TILE) / 255
  const t = clamp((f + (cover / 100) * 1.12 - 1.12) / 0.12)
  return t * t * (3 - 2 * t)
}
// Solar ephemeris using Julian centuries, equation of time and solar declination.
export function sunAt(ms, c) {
  const jd = ms / 86400000 + 2440587.5,
    T = (jd - 2451545) / 36525
  const L = (280.46646 + T * (36000.76983 + 0.0003032 * T)) * D,
    M = (357.52911 + T * (35999.05029 - 0.0001537 * T)) * D
  const e = 0.016708634 - T * (0.000042037 + 0.0000001267 * T)
  const C =
    Math.sin(M) * (1.914602 - T * (0.004817 + 0.000014 * T)) +
    Math.sin(2 * M) * (0.019993 - 0.000101 * T) +
    0.000289 * Math.sin(3 * M)
  const omega = (125.04 - 1934.136 * T) * D,
    lambda = L + D * (C - 0.00569 - 0.00478 * Math.sin(omega))
  const eps = (23.439291 - 0.0130042 * T + 0.00256 * Math.cos(omega)) * D
  const dec = Math.asin(Math.sin(eps) * Math.sin(lambda)),
    y = Math.tan(eps / 2) ** 2
  const eq =
    (4 / D) *
    (y * Math.sin(2 * L) -
      2 * e * Math.sin(M) +
      4 * e * y * Math.sin(M) * Math.cos(2 * L) -
      0.5 * y * y * Math.sin(4 * L) -
      1.25 * e * e * Math.sin(2 * M))
  const ha = ((((ms / 60000) % 1440) + eq) / 4 + c.longitude - 180) * D,
    lat = c.latitude * D
  const up = Math.sin(lat) * Math.sin(dec) + Math.cos(lat) * Math.cos(dec) * Math.cos(ha)
  const east = -Math.cos(dec) * Math.sin(ha),
    north = Math.cos(lat) * Math.sin(dec) - Math.sin(lat) * Math.cos(dec) * Math.cos(ha)
  const elevation = Math.asin(clamp(up, -1, 1)) / D,
    azimuth = (Math.atan2(east, north) / D + 360) % 360
  const extra = (1366.1 * (1 + e * Math.cos(M + C * D)) ** 2) / (1 - e * e) ** 2
  let dni = 0,
    dhi = 0
  if (up > 0) {
    const m = 1 / (up + 0.50572 * (elevation + 6.07995) ** -1.6364),
      tl = c.turbidity
    const ghi = 0.868 * extra * up * Math.exp(-0.0387 * m * tl)
    dni = Math.min(
      0.827 * extra * Math.exp(-0.09 * m * (tl - 1)),
      (ghi * (1 - (0.1 - 0.2 * Math.exp(-tl)) / 0.982)) / up,
    )
    dhi = Math.max(0, ghi - dni * up)
  }
  return { east, north, up, elevation, azimuth, dni, dhi, extra }
}
export function ac(w, cap) {
  const z = w / cap
  return w <= 0
    ? 0
    : clamp(((w * 0.96) / 0.9637) * (-0.0162 * z - 0.0059 / z + 0.9858), 0, cap * 0.96)
}
export function layout(c) {
  const span = c.columns * (c.width + 0.02) - 0.02,
    depth = (c.rows - 1) * c.pitch,
    panels = [],
    route = []
  const z = 0.6 + (c.length * Math.sin(c.tilt * D)) / 2
  for (let r = 0; r < c.rows; r++) {
    for (let j = 0; j < c.columns; j++) {
      const id = 'r' + String(r).padStart(3, '0') + '_p' + String(j).padStart(3, '0')
      panels.push({ id, row: r, col: j, x: j * (c.width + 0.02) + c.width / 2, y: r * c.pitch, z })
    }
    if (r < c.rows - 1)
      for (let x of r % 2 ? [span + 2, -2] : [-2, span + 2]) route.push([x, (r + 0.5) * c.pitch])
  }
  const segments = []
  let distance = 0
  for (let i = 1; i < route.length; i++) {
    const [x, y] = route[i - 1],
      dx = route[i][0] - x,
      dy = route[i][1] - y,
      len = Math.hypot(dx, dy)
    segments.push({ x, y, dx, dy, len, start: distance })
    distance += len
  }
  const l={ panels, span, depth, route, segments, distance };ground(c,l);return l
}
export function robot(c, l, t) {
  const duration = (l.distance * c.passes) / c.speed,
    watts = c.drive + c.idle + c.payload
  const waiting = Math.min(t, c.startDelay),
    idle = c.idle + c.payload
  const remaining = Math.max(0, c.battery - (waiting * idle) / 3600)
  const driveTime = Math.min(
    Math.max(0, t - c.startDelay),
    duration,
    watts ? (remaining * 3600) / watts : Infinity,
  )
  const wh = Math.min(c.battery, (waiting * idle) / 3600 + (driveTime * watts) / 3600)
  const traveled = driveTime * c.speed,
    pass = Math.min(c.passes - 1, Math.floor(traveled / l.distance))
  const reverse = pass % 2,
    dist = clamp(
      reverse ? (pass + 1) * l.distance - traveled : traveled - pass * l.distance,
      0,
      l.distance,
    )
  const s = l.segments.find((a) => a.start + a.len > dist) ?? l.segments.at(-1)
  const f = (dist - s.start) / s.len,
    x = s.x + s.dx * f,
    y = s.y + s.dy * f
  const state =
    driveTime >= duration
      ? 'Complete'
      : wh >= c.battery - 1e-9
        ? 'Depleted'
        : t < c.startDelay
          ? 'Waiting'
          : 'Inspecting'
  const need = (duration * watts + c.startDelay * idle) / 3600
  return contact(c,l,{
    x,
    y,
    yaw: Math.atan2(s.dy, s.dx) + (reverse ? Math.PI : 0),
    corridor: s.dy || x < 0 || x > l.span ? -1 : Math.floor(y / c.pitch),
    traveled,
    wh,
    remaining: c.battery - wh,
    need,
    duration: duration + c.startDelay,
    state,
  })
}
export class Simulation {
  constructor(config = defaults) {
    config={...defaults,...config}
    validate(config)
    this.initial = { ...config }
    this.c = { ...config }
    this.layout = layout(config)
    this.start = Date.parse(config.date) + Math.round((config.hour - config.offset) * 3600) * 1000
    this.field = cloudField(config.seed)
    this.t = 0
    this.dx = 0
    this.dy = 0
    this.rain = 0
    this.grace = 0;this.wet=0;this.mud=Array(config.rows).fill(0)
    const rng = random(config.seed ^ 0x413bd2)
    this.factors = Array.from({ length: config.rows }, (_, r) => (r ? 0.75 + 0.5 * rng() : 0))
    this.loss = this.factors.map((f) => clamp((f * config.dust) / 100, 0, 0.3))
    this.kimber = kimberInit(this.loss)
    this.events = []
    this.wh = 0
    this.clearWh = 0
    this.cleanWh = 0
    this.rowsWh = this.loss.map(() => 0)
    this.current = this.read()
  }
  change(patch) {
    const next = { ...this.c, ...patch }
    validate(next)
    if (Object.keys(patch).some((k) => !weather.includes(k)))
      throw Error('Structural edits require a new run')
    this.c = next
    this.events.push({ t: this.t, patch: { ...patch } })
    this.current = this.read()
  }
  action(kind) {
    if (!['wash', 'dust'].includes(kind)) throw Error('Unknown intervention')
    if (!this.c.coupled && this.c.soiling === 'kimber') kimberAction(this, kind)
    else this.loss = this.loss.map((v, r) => (r && kind === 'dust' ? Math.min(0.3, v + 0.05) : 0))
    if(kind==="wash")this.mud.fill(0)
    this.events.push({ t: this.t, action: kind })
    this.current = this.read()
  }
  read(light = false) {
    const c = this.c,
      ms = this.start + this.t * 1000,
      sun = sunAt(ms, c),
      a = c.tilt * D
    const env=c.coupled?surface(this):null
    if(env)sun.dni*=Math.exp(-.25*env.airborne)
    const up = Math.max(0, sun.up),
      inc = Math.max(0, sun.up * Math.cos(a) - sun.north * Math.sin(a))
    const sky = (1 + Math.cos(a)) / 2,
      ground = 1 - sky
    const heat = Math.exp(-3.47 - 0.0594 * c.wind) + 0.003
    const clearPOA = sun.dni * inc + sun.dhi * sky + (sun.dni * up + sun.dhi) * c.albedo * ground
    const clearDC = ((c.rating * clearPOA) / 1000) * (1 - 0.0029 * (c.air + clearPOA * heat - 25))
    const nRows = this.loss.length,
      rows = new Array(nRows)
    for (let row = 0; row < nRows; row++) {
      rows[row] = {
        row,
        sr: 1 - this.loss[row] - (env?.mud[row]??0),
        clean: 0,
        dc: 0,
        poa: 0,
        cloud: 0,
        wh: this.rowsWh[row],
      }
    }
    const maxUp = Math.max(0.001, up),
      maxUpCloud = Math.max(0.04, up),
      layoutPanels = this.layout.panels,
      nPanels = layoutPanels.length,
      panels = light ? null : new Array(nPanels)
    for (let i = 0; i < nPanels; i++) {
      const p = layoutPanels[i],
        r = rows[p.row],
        distance = (HEIGHT - p.z) / maxUp
      const cloud = cloudAt(
        this.field,
        p.x + sun.east * distance - this.dx,
        p.y + sun.north * distance - this.dy,
        c.cover,
      )
      const trans = Math.exp((-cloud * c.tau) / maxUpCloud),
        dni = sun.dni * trans
      const dhi = sun.dhi * (0.5 + 0.5 * trans) + 0.32 * (sun.dni - dni) * up
      const ghi = dni * up + dhi,
        poa = dni * inc + dhi * sky + ghi * (env?.albedo??c.albedo) * ground
      const temp = c.air + poa * heat*(1-.23*(env?.wet??0))
      const clean = (env?.film??1)*((c.rating * poa) / 1000) * (1 - 0.0029 * (temp - 25)),
        dc = clean * r.sr
      r.clean += clean
      r.dc += dc
      r.poa += poa / c.columns
      r.cloud += cloud / c.columns
      if (!light) panels[i] = { id: p.id, row: p.row, cloud, trans, dni, dhi, poa, temp, sr: r.sr, clean, dc }
    }
    let dc = 0,
      power = 0,
      clearAC = 0,
      cleanAC = 0,
      poa = 0,
      cloud = 0
    const rowCap = c.columns * c.rating
    for (const r of rows) {
      r.ac = ac(r.dc, rowCap)
      r.cleanAC = ac(r.clean, rowCap)
      r.clearAC = ac(clearDC * r.sr * c.columns, rowCap)
      clearAC += r.clearAC
      dc += r.dc
      power += r.ac
      cleanAC += r.cleanAC
      poa += r.poa / c.rows
      cloud += r.cloud / c.rows
    }
    return {
      ms,
      t: this.t,
      sun,
      panels,
      rows,
      dc,
      ac: power,
      cleanAC,
      clearAC,
      clearWh: this.clearWh,
      poa,
      cloud,
      wh: this.wh,
      cleanWh: this.cleanWh,
      ...(env?{surface:env}:{}),
      rover: robot(c, this.layout, this.t),
    }
  }
  step({light = false} = {}) {
    const c = this.c,
      prev = this.current
    this.t++
    this.dx += c.wind * Math.sin(c.bearing * D)
    this.dy += c.wind * Math.cos(c.bearing * D)
    this.rain += c.rain / 3600
    if(c.coupled)advance(this,1)
    else if (c.soiling === 'kimber') kimberStep(this, 1)
    else if (this.rain > 6 + 1e-10) {
      this.loss.fill(0)
      this.grace = 14 * 86400
    } else if (this.grace > 0) this.grace--
    else {
      const inc = (c.rate / 100 / 86400) * c.soil * (0.5 + c.wind / 4) * (1 - c.moisture / 100)
      for (let i = 0; i < this.loss.length; i++)
        this.loss[i] = Math.min(0.3, this.loss[i] + inc * this.factors[i])
    }
    if ((this.start / 1000 + this.t + Math.round(c.offset * 3600)) % 86400 === 0) this.rain = 0
    const s = this.read(light)
    this.wh = s.wh = this.wh + (prev.ac + s.ac) / 7200
    this.clearWh = s.clearWh = this.clearWh + (prev.clearAC + s.clearAC) / 7200
    this.cleanWh = s.cleanWh = this.cleanWh + (prev.cleanAC + s.cleanAC) / 7200
    for (let i = 0; i < s.rows.length; i++) {
      s.rows[i].wh = this.rowsWh[i] += (prev.rows[i].ac + s.rows[i].ac) / 7200
    }
    return (this.current = s)
  }
}
