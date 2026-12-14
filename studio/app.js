import { VERSION, defaults, limits, Simulation } from './engine.js'
import { upgrade, rainWindow, inGrace, KIMBER } from './kimber.js'
import { View } from './scene.js'
const $ = (id) => document.getElementById(id),
  all = (s) => [...document.querySelectorAll(s)]
const set = (id, v) => ($(id).textContent = v),
  note = (v) => set('notice', v),
  fmt = (v, d = 1) => v.toFixed(d)
let sim,
  view,
  selected = 13,
  playing = false,
  speed = 5,
  carry = 0,
  history = [],
  last = performance.now()
const fields = {
  geometry: {
    seed: 'Seed',
    date: 'Local date',
    hour: 'Hour · decimal',
    latitude: 'Latitude °',
    longitude: 'Longitude °',
    offset: 'UTC offset h',
    rows: 'Rows',
    columns: 'Panels / row',
    pitch: 'Pitch m',
    tilt: 'Tilt °',
    width: 'Width m',
    length: 'Length m',
    rating: 'Panel W',
    dust: 'Initial loss %',
    soiling: 'Soiling law',
    coupled:'Surface physics · 0 off / 1 on',
    grade:'East grade %',cross:'North grade %',rollHeight:'Rolling amplitude m',rough:'Roughness m',rut:'Rut depth m',terrainSeed:'Terrain seed',
  },
  missionFields: {
    speed: 'Speed m/s',
    battery: 'Battery Wh',
    drive: 'Drive W',
    idle: 'Idle W',
    payload: 'Payload W',
    startDelay: 'Delay s',
    passes: 'Passes',
  },
  skyControls: {
    cover: 'Cloud cover · %',
    tau: 'Optical depth',
    wind: 'Wind · m/s',
    bearing: 'Wind toward · °',
    turbidity: 'Linke turbidity',
    air: 'Air temperature · °C',
    rain: 'Rain · mm/h',
  },
  dustControls: {
    soil: 'Soil availability',
    albedo: 'Ground reflectance',
    moisture: 'Soil moisture · %',
    rate: 'Deposition · pp/day',
  },
}
const field = (k) => $('f-' + k)
for (const [group, list] of Object.entries(fields)) {
  const live = group.endsWith('Controls')
  for (const [k, name] of Object.entries(list)) {
    const label = document.createElement('label')
    label.className = 'field'
    const [min, max, step] = limits[k] ?? []
    const input =
      k === 'soiling'
        ? '<select id="f-soiling"><option value="kimber">pvlib Kimber · rolling 24 h (default)</option><option value="legacy">Legacy v0.6 · calendar day</option></select>'
        : k === 'soil'
        ? '<select id="f-soil"><option value=".35">Gravel</option><option value="1">Sand</option><option value="1.6">Silt</option></select>'
        : '<input id="f-' +
          k +
          '" type="' +
          (k === 'date' ? 'date' : live ? 'range' : 'number') +
          '" min="' +
          min +
          '" max="' +
          max +
          '" step="' +
          step +
          '">'
    label.innerHTML =
      name + (live && k !== 'soil' ? '<output id="v-' + k + '"></output>' : '') + input
    $(group).append(label)
    if (live) field(k).oninput = () => change({ [k]: +field(k).value })
  }
}
function sync() {
  for (const [k, v] of Object.entries(sim.c)) {
    field(k).value = k === 'soil' && v === 0.35 ? '.35' : v
    if ($('v-' + k)) set('v-' + k, v)
  }
}
function change(patch) {
  sim.change(patch)
  for (const [k, v] of Object.entries(patch))
    if ($('v-' + k)) {
      set('v-' + k, v)
      field(k).value = v
    }
  record()
  refresh()
}
function playingState(on) {
  playing = on
  last = performance.now()
  carry = 0
  set('run', on ? 'Ⅱ Pause' : '▶ Run')
}
function record() {
  const s = sim.current
  if (history.at(-1)?.t === s.t) history.pop()
  history.push({ t: s.t, ac: s.ac, clean: s.cleanAC, clear: s.clearAC })
  if (history.length > 301) history.shift()
}
function advance(n) {
  for (let i = 0; i < n; i++) {
    if (sim.t >= 86400) {
      playingState(false)
      note('24-hour run complete. Export or restart.')
      break
    }
    sim.step()
    record()
  }
}
function camera(mode) {
  if (!view) return
  view.setMode(mode)
  all('[data-mode]').forEach((b) => b.classList.toggle('sel', b.dataset.mode === mode))
  set(
    'help',
    {
      orbit: 'Drag to orbit · Right-drag to pan · Scroll to zoom · Click a panel to inspect',
      fly: 'Drag to look · W / S forward and back · A / D strafe · E / Q up and down · Orbit resets the view',
      rover: 'North-facing inspection view · Camera height 0.6 m · Pitch 20°',
      follow: 'Chase camera · Kinematic inspection route',
    }[mode],
  )
}
function reset(next) {
  playingState(false)
  sim = next
  history = []
  record()
  note('')
  sync()
  selected = Math.min(sim.c.columns + 1, sim.layout.panels.length - 1)
  $('panel').replaceChildren(...sim.layout.panels.map((p, i) => new Option(p.id, i)))
  if (view) {
    try {
      view.build(sim)
      camera('orbit')
    } catch (e) {
      console.error(e)
      view = null
      set('fallback', '3D unavailable. Electrical simulation remains active.')
    }
  }
  const c = sim.c,
    r = sim.current.rover
  set(
    'site',
    (c.latitude === 25.2 && c.longitude === 55.3 ? 'Dubai' : 'Custom site') +
      ' · ' +
      c.rows +
      ' × ' +
      c.columns +
      ' farm',
  )
  set(
    'layout',
    sim.layout.panels.length +
      ' modules · ' +
      fmt((c.rating * sim.layout.panels.length) / 1000, 2) +
      ' kWp · ' +
      c.tilt +
      '° south · Seed ' +
      c.seed,
  )
  set(
    'budget',
    fmt(sim.layout.distance * c.passes, 2) +
      ' m · ' +
      fmt(r.duration, 2) +
      ' s · ' +
      fmt(r.need, 3) +
      ' Wh required. ' +
      (r.need > c.battery ? 'Insufficient capacity.' : 'Within battery capacity.'),
  )
  if (r.need > c.battery) note('Battery cannot finish the route. The rover will stop at depletion.')
  refresh()
}
function chart() {
  const max = Math.max(1, (sim.c.rating * sim.layout.panels.length) / 1000),
    start = Math.max(0, sim.t - 300),
    span = Math.min(300, Math.max(30, sim.t))
  const x = (t) => 52 + (630 * (t - start)) / span,
    y = (w) => 110 - (96 * w) / (max * 1000)
  let h = [0, 0.5, 1]
    .map(
      (f) =>
        '<path d="M52 ' +
        y(f * max * 1000) +
        'h630" stroke="#dce6e5"/><text x="0" y="' +
        (4 + y(f * max * 1000)) +
        '">' +
        fmt(f * max, 1) +
        '</text>',
    )
    .join('')
  for (const [key, color] of [
    ['clear', '#6682c2'],
    ['clean', '#cc8019'],
    ['ac', '#008979'],
  ]) {
    h +=
      '<polyline fill="none" stroke="' +
      color +
      '" stroke-width="2.5" points="' +
      history.map((v) => fmt(x(v.t)) + ',' + fmt(y(v[key]))).join(' ') +
      '"/><circle cx="' +
      x(sim.t) +
      '" cy="' +
      y(history.at(-1)[key]) +
      '" r="4" fill="' +
      color +
      '"/>'
  }
  $('chart').innerHTML =
    '<g fill="#557078" font-size="12">' +
    h +
    '<text x="52" y="131">' +
    start +
    ' s</text><text x="682" text-anchor="end" y="131">' +
    (start + span) +
    ' s</text></g>'
}
function size() {
  const duration = Math.max(sim.t, +$('duration').value, 1),
    interval = +$('interval').value
  const samples = Math.ceil(duration / interval) + 1
  set(
    'size',
    duration +
      ' s from start · ' +
      samples +
      ' samples · ' +
      (samples * sim.layout.panels.length).toLocaleString() +
      ' panel records. Includes ' +
      sim.events.length +
      ' changes.',
  )
}
function refresh() {
  const c = sim.c,
    s = sim.current,
    p = s.panels[selected],
    r = s.rover
  const local = new Date(s.ms + c.offset * 3600000).toISOString()
  set('clock', local.slice(0, 10) + '  ' + local.slice(11, 19))
  set('ac', fmt(s.ac / 1000, 2) + ' kW')
  set('dc', fmt(s.dc / 1000, 2) + ' kW DC')
  set('energy', fmt(s.wh / 1000, 4) + ' kWh')
  set('loss', fmt(s.cleanWh - s.wh, 2) + ' Wh lost to dust')
  set('poa', fmt(s.poa, 0) + ' W/m²')
  set('shadow', fmt(s.cloud * 100, 0) + '% local cloud weight')
  set('battery', fmt(r.remaining, 2) + ' Wh')
  set('use', fmt(r.wh, 3) + ' Wh used')
  set(
    'cloudInfo',
    'Clouds change AC by ' +
      fmt((s.ac - s.clearAC) / 1000, 2) +
      ' kW now and ' +
      fmt((s.wh - s.clearWh) / 1000, 4) +
      ' kWh since start.',
  )
  set('clearCompare', 'Clear sky at current SR · ' + fmt(s.clearAC / 1000, 2) + ' kW')
  set(
    'cloudDelta',
    'Cloud effect · ' +
      fmt((s.ac - s.clearAC) / 1000, 2) +
      ' kW · ' +
      fmt(s.wh - s.clearWh, 2) +
      ' Wh',
  )
  set(
    'mission',
    r.state +
      ' · ' +
      fmt(r.traveled, 1) +
      ' m · ' +
      (r.corridor < 0 ? 'Headland' : 'Corridor ' + r.corridor),
  )
  set('elapsed', 'Elapsed ' + sim.t + ' s · 1 s integration')
  set(
    'solar',
    'Sun ' +
      fmt(s.sun.elevation) +
      '° · Az ' +
      fmt(s.sun.azimuth) +
      '° · ' +
      fmt(c.wind) +
      ' m/s wind · ' +
      fmt(c.air) +
      ' °C',
  )
  set('surfaceLaw',c.coupled?'Synthetic partial wash · wet glass '+fmt(100*sim.wet,1)+'% · airborne index '+fmt(s.surface.airborne,2)+' · mud loss on row 1 '+fmt(100*sim.mud[1],2)+' pp':c.soiling==='kimber'?'pvlib Kimber · over '+KIMBER.threshold+' mm in any rolling 24 h or a wash clears dust · '+KIMBER.grace/86400+' days without deposition after rain · SR per IEC 61724-1.':'Legacy v0.6 model · cleaning or over 6 mm of rain in a calendar day clears dust.')
  set(
    'rainState',
    (!c.coupled && c.soiling === 'kimber'
      ? fmt(rainWindow(sim.kimber), 3) +
        ' mm in last 24 h · ' +
        (inGrace(sim.kimber)
          ? 'Grace ' + fmt((KIMBER.grace - (sim.kimber.t - sim.kimber.event)) / 86400, 2) + ' d left'
          : 'Depositing')
      : fmt(sim.rain, 3) +
        ' mm today · ' +
        (c.coupled ? 'Partial wash' : sim.grace ? 'Rain reset active' : 'No rain reset')) +
      ' · ' +
      sim.events.length +
      ' logged changes',
  )
  $('panel').value = selected
  $('metrics').innerHTML = [
    ['Module DC', fmt(p.dc) + ' W'],
    ['Clean DC', fmt(p.clean) + ' W'],
    ['Soiling ratio', fmt(p.sr * 100, 2) + '%'],
    ['Direct transmission', fmt(p.trans * 100) + '%'],
    ['Cell temperature', fmt(p.temp) + ' °C'],
    ['Panel irradiance', fmt(p.poa) + ' W/m²'],
  ]
    .map(([k, v]) => '<div><small>' + k + '</small><b>' + v + '</b></div>')
    .join('')
  set(
    'explain',
    s.sun.up <= 0
      ? 'The sun is below the horizon. PV generation is zero.'
      : 'At 25 °C this light would give ' +
          fmt((c.rating * p.poa) / 1000) +
          ' W. Temperature changes that by ' +
          fmt(p.clean - (c.rating * p.poa) / 1000) +
          ' W, then dust removes ' +
          fmt(p.clean - p.dc) +
          ' W.',
  )
  $('rows').innerHTML = s.rows
    .map(
      (v) =>
        '<tr data-row="' +
        v.row +
        '" class="' +
        (v.row === p.row ? 'chosen' : '') +
        '">' +
        [v.row, fmt(v.sr * 100) + '%', fmt(v.poa), fmt(v.dc), fmt(v.ac), fmt(v.wh, 2)]
          .map((x) => '<td>' + x + '</td>')
          .join('') +
        '</tr>',
    )
    .join('')
  chart()
  size()
  view?.update(selected)
}
const select = (i) => {
  selected = i
  refresh()
}
$('panel').onchange = (e) => select(+e.target.value)
$('rows').onclick = (e) => {
  const tr = e.target.closest('tr')
  if (tr) select(+tr.dataset.row * sim.c.columns)
}
function tab(name) {
  all('[data-tab]').forEach((b) => b.classList.toggle('sel', b.dataset.tab === name))
  all('.pane').forEach((p) => (p.hidden = p.id !== name))
}
all('[data-tab]').forEach((b) => (b.onclick = () => tab(b.dataset.tab)))
all('[data-mode]').forEach((b) => (b.onclick = () => camera(b.dataset.mode)))
all('.apply').forEach(
  (b) =>
    (b.onclick = () => {
      try {
        const c = Object.fromEntries(
          Object.keys(defaults).map((k) => [k, k === 'date' || k === 'soiling' ? field(k).value : +field(k).value]),
        )
        reset(new Simulation(c))
      } catch (e) {
        note(e.message)
      }
    }),
)
$('dunes').onclick=()=>{
  reset(new Simulation({...defaults,seed:100,coupled:1,grade:3,cross:1.5,rollHeight:.14,rough:.014,rut:.026,terrainSeed:103,wind:8,rain:3,dust:16,cover:30}))
  camera('follow')
}
$('restart').onclick = () => reset(new Simulation(sim.initial))
$('run').onclick = () => playingState(!playing)
$('step').onclick = () => {
  playingState(false)
  advance(1)
  refresh()
}
$('speed').onchange = (e) => (speed = parseInt(e.target.value))
$('clear').onclick = () => change({ cover: 0 })
$('broken').onclick = () => change({ cover: 65, tau: 1.5 })
$('grey').onclick = () => change({ cover: 100, tau: 4 })
for (const k of ['wash', 'dust'])
  $(k).onclick = () => {
    sim.action(k)
    record()
    refresh()
  }
$('until').onclick = () => {
  playingState(false)
  if (!sim.t) {
    note('Run at least one simulated second first.')
    return
  }
  $('duration').value = sim.t
  $('interval').value = Math.min(sim.t, Math.max(1, +$('interval').value))
  size()
}
for (const k of ['duration', 'interval']) $(k).oninput = size
function spec() {
  return {
    version: VERSION,
    config: sim.initial,
    events: sim.events,
    elapsed: sim.t,
    duration: Math.max(sim.t, +$('duration').value, 1),
    interval: +$('interval').value,
  }
}
function download(bytes, name, type) {
  const a = document.createElement('a')
  a.href = URL.createObjectURL(new Blob([bytes], { type }))
  a.download = name
  document.body.append(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(a.href), 60000)
}
$('save').onclick = () =>
  download(JSON.stringify(spec(), null, 2), 'solarlab-' + sim.c.seed + '.json', 'application/json')
$('load').onchange = async (e) => {
  playingState(false)
  try {
    const obj = upgrade(JSON.parse(await e.target.files[0].text())),
      target = obj.elapsed ?? obj.duration
    if (
      (obj.version !== VERSION && obj.version !== '0.6-dev') ||
      !Number.isInteger(target) ||
      target < 0 ||
      target > 86400 ||
      !Array.isArray(obj.events)
    )
      throw Error('Invalid experiment format or version.')
    const next = new Simulation(obj.config)
    for (const event of obj.events) {
      if (!Number.isInteger(event.t) || event.t < next.t || event.t > target)
        throw Error('Invalid event time')
      while (next.t < event.t) next.step()
      if (event.patch) next.change(event.patch)
      else next.action(event.action)
    }
    while (next.t < target) next.step()
    $('duration').value = obj.duration
    $('interval').value = obj.interval
    reset(next)
    note('Loaded state at ' + target + ' s. History chart starts at this point.')
  } catch (e) {
    note(e.message)
  } finally {
    $('load').value = ''
  }
}
function generate() {
  playingState(false)
  tab('data')
  const obj = spec()
  const url = URL.createObjectURL(new Blob([WORKER_SOURCE], { type: 'text/javascript' }))
  const worker = new Worker(url)
  $('zip').disabled = $('export').disabled = true
  note('Generating the captured experiment through ' + obj.duration + ' s…')
  function finish(msg) {
    worker.terminate()
    URL.revokeObjectURL(url)
    $('zip').disabled = $('export').disabled = false
    set('result', msg)
    note(msg)
  }
  worker.onerror = (e) => finish(e.message || 'Dataset worker unavailable')
  worker.onmessage = (e) => {
    const { progress, error, bytes, manifest } = e.data
    if (error) return finish(error)
    if (progress !== undefined) {
      set('result', 'Generating… ' + Math.round(progress * 100) + '%')
      return
    }
    download(bytes, 'SolarLab-' + manifest.run + '.zip', 'application/zip')
    finish(
      'Exported ' +
        manifest.panels.toLocaleString() +
        ' panel records · ' +
        fmt(manifest.ac_wh / 1000, 4) +
        ' kWh AC · ' +
        manifest.run,
    )
  }
  worker.postMessage(obj)
}
$('zip').onclick = $('export').onclick = generate
try {
  view = new View($('scene'), select)
} catch (e) {
  console.warn(e)
  set(
    'fallback',
    'WebGL 2 is unavailable. Enable graphics acceleration for the 3D viewport. All electrical controls still work.',
  )
}
reset(new Simulation())
function frame(now) {
  const dt = Math.min(0.25, Math.max(0, (now - last) / 1000))
  last = now
  if (playing) {
    carry += dt * speed
    if (carry >= 1) {
      const n = Math.floor(carry)
      carry -= n
      advance(n)
      refresh()
    }
  }
  view?.draw(dt)
  requestAnimationFrame(frame)
}
document.addEventListener('visibilitychange', () => {
  if (document.hidden) playingState(false)
})
requestAnimationFrame(frame)

if(window.SolarGround){
 const el=document.createElement('button')
 el.id='groundMode'
 el.textContent='Ground · plain'
 $('layout').after(el)
 el.onclick=()=>{
   if(!view)return
   view.pbr=!view.pbr
   el.textContent=view.pbr?'Ground · textured':'Ground · plain'
   view.build(sim);camera('orbit')
 }
}
