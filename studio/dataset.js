import { strToU8, zipSync } from 'fflate'
import { VERSION, Simulation } from './engine.js'
import { law, rainWindow, inGrace, KIMBER } from './kimber.js'
function csv(x) {
  let out = ''
  for (let i = 0; i < x.length; i++) {
    const v = x[i]
    out += (i ? ',' : '') + (typeof v === 'number' ? Number(v.toFixed(9)) : v)
  }
  return out + '\n'
}
// Encode short blocks so long exports do not retain every numeric string.
function table(header) {
  let block = header
  const parts = []
  function flush() {
    if (block.length) parts.push(strToU8(block))
    block = ''
  }
  return {
    push(line) {
      block += line
      if (block.length >= 65536) flush()
    },
    finish() {
      flush()
      if (parts.length === 1) return parts.pop()
      const bytes = new Uint8Array(parts.reduce((sum, part) => sum + part.length, 0))
      let offset = 0
      for (const part of parts) {
        bytes.set(part, offset)
        offset += part.length
      }
      parts.length = 0
      return bytes
    },
  }
}
const digest = async (bytes) =>
  Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', bytes)), (x) =>
    x.toString(16).padStart(2, '0'),
  ).join('')
const json = (x) => strToU8(JSON.stringify(x, null, 2) + '\n')
export async function dataset(spec, progress = () => {}) {
  const { config, events = [], duration, interval } = spec
  const sim = new Simulation(config)
  if (
    !Number.isInteger(duration) ||
    duration < 1 ||
    duration > 86400 ||
    !Number.isInteger(interval) ||
    interval < 1 ||
    interval > duration
  )
    throw Error('Use integer seconds, 1 ≤ sample interval ≤ duration ≤ 86400.')
  const count = Math.ceil(duration / interval) + 1
  if (count * sim.layout.panels.length > 350000)
    throw Error('More than 350,000 panel records. Increase sample interval or reduce duration.')
  let cursor = 0
  for (const e of events) {
    if (
      !Number.isInteger(e.t) ||
      e.t < cursor ||
      e.t > duration ||
      Boolean(e.action) === Boolean(e.patch)
    )
      throw Error('Invalid event sequence')
    cursor = e.t
  }
  // Record the full resolved configuration so the soiling law is explicit in every archive.
  const protocol = { version: VERSION, config: sim.initial, events, duration, interval }
  const kimber = law(sim.initial) === 'pvlib-kimber-rolling-24h'
  const run = (await digest(json(protocol))).slice(0, 20)
  const farm = table(
    'run,t_s,utc,solar_elevation_deg,solar_azimuth_deg,clear_dni_wm2,clear_dhi_wm2,cloud_fraction,optical_depth,air_c,wind_mps,wind_to_deg,rain_mm_h,rain_today_mm,mean_poa_wm2,dc_w,ac_w,clean_ac_w,ac_wh,clean_ac_wh,soiling_loss_wh,clear_sky_ac_w,clear_sky_wh,cloud_delta_wh,rain_24h_mm,kimber_grace\n',
  )
  const rows = table(
    'run,t_s,row,sr,mean_cloud,mean_poa_wm2,clean_dc_w,dc_w,clean_ac_w,ac_w,ac_wh\n',
  )
  const panels = table(
    'run,t_s,row,panel_id,cloud,beam_transmittance,dni_wm2,dhi_wm2,poa_wm2,cell_c,sr,clean_dc_w,dc_w\n',
  )
  const extra=table('t_s,z_m,pitch_rad,roll_rad,terrain_wh,wet_fraction,airborne,film_transmission,wet_albedo,loose_by_row,mud_by_row,wheel_xyz_m\n')
  const mission = table('run,t_s,x_m,y_m,yaw_rad,corridor,path_m,used_wh,battery_wh,status\n')
  cursor = 0
  for (let t = 0; t <= duration; t++) {
    if (t) sim.step({light: t % interval !== 0 && t !== duration})
    while (events[cursor]?.t === t) {
      const e = events[cursor++]
      if (e.action) sim.action(e.action)
      else sim.change(e.patch)
    }
    if (t % 100 === 0) progress(t / duration)
    if (t % interval && t !== duration) continue
    const s = sim.current,
      c = sim.c,
      r = s.rover
    farm.push(
      csv([
        run,
        t,
        new Date(s.ms).toISOString(),
        s.sun.elevation,
        s.sun.azimuth,
        s.sun.dni,
        s.sun.dhi,
        c.cover / 100,
        c.tau,
        c.air,
        c.wind,
        c.bearing,
        c.rain,
        sim.rain,
        s.poa,
        s.dc,
        s.ac,
        s.cleanAC,
        s.wh,
        s.cleanWh,
        s.cleanWh - s.wh,
        s.clearAC,
        s.clearWh,
        s.clearWh - s.wh,
        kimber ? rainWindow(sim.kimber) : '',
        kimber ? +inGrace(sim.kimber) : '',
      ]),
    )
    if(config.coupled||sim.layout.terrain)extra.push(csv([t,r.z??0,r.pitch??0,r.roll??0,r.terrainWh??0,s.surface?.wet??0,s.surface?.airborne??0,s.surface?.film??1,s.surface?.albedo??c.albedo,sim.loss.join('|'),sim.mud.join('|'),r.wheels?.flat().join('|')??'flat']))
    mission.push(csv([run, t, r.x, r.y, r.yaw, r.corridor, r.traveled, r.wh, r.remaining, r.state]))
    for (const row of s.rows)
      rows.push(
        csv([
          run,
          t,
          row.row,
          row.sr,
          row.cloud,
          row.poa,
          row.clean,
          row.dc,
          row.cleanAC,
          row.ac,
          row.wh,
        ]),
      )
    for (const p of s.panels)
      panels.push(
        csv([
          run,
          t,
          p.row,
          p.id,
          p.cloud,
          p.trans,
          p.dni,
          p.dhi,
          p.poa,
          p.temp,
          p.sr,
          p.clean,
          p.dc,
        ]),
      )
  }
  progress(0.97)
  const files = {
    'experiment.json': json(protocol),
    'layout.json': json(sim.layout),
    'farm.csv': farm.finish(),
    'rows.csv': rows.finish(),
    'panels.csv': panels.finish(),
    'mission.csv': mission.finish(),
  }
  if(config.coupled||sim.layout.terrain)files['surface.csv']=extra.finish()
  const manifest = {
    terrain_sha256:await digest(json(sim.layout.terrain??'flat')),source:'analytic',
    run,
    version: VERSION,
    soiling_law: law(sim.initial),
    ...(kimber
      ? {
          soiling_reference:
            'pvlib.soiling.kimber semantics (pvlib 0.16.1): rolling 24 h rain sum > ' +
            KIMBER.threshold +
            ' mm cleans, ' +
            KIMBER.grace / 86400 +
            ' d grace, max loss ' +
            KIMBER.max +
            '. SR is the IEC 61724-1 soiling ratio. Synthetic, not field calibrated.',
        }
      : {}),
    layout_sha256: await digest(files['layout.json']),
    seed: config.seed,
    samples: count,
    panels: count * sim.layout.panels.length,
    rows: count * config.rows,
    ac_wh: sim.wh,
    clean_ac_wh: sim.cleanWh,
    clear_sky_wh: sim.clearWh,
    rover_wh: sim.current.rover.wh,
    integration: '1 s trapezoids, endpoints at t=0 and duration, events after integration at t. rain_24h_mm and kimber_grace are empty unless soiling_law is pvlib-kimber-rolling-24h.',
    keys: 'run + t_s, then row or panel_id. Local time = UTC + config.offset hours.',
    scope:
      'Synthetic, ideal additive modules, same-row SR, independent row inverters. Simulated truth only. No meter observations, field calibration, camera data or physical dynamics.',
    units:
      'SI except hours for energy, degrees for angles unless rad, SR and cloud are fractions. ENU layout. Yaw positive from east toward north. Corridor -1 outside panel span.',
    sha256: {},
  }
  for (const [name, data] of Object.entries(files)) manifest.sha256[name] = await digest(data)
  files['manifest.json'] = json(manifest)
  return { bytes: zipSync(files, { level: 5, mtime: new Date(2020, 0, 1) }), manifest }
}
