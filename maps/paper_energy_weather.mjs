import fs from 'node:fs'
import path from 'node:path'
import { experiment, day } from './model.mjs'

const inputsPath = process.argv[2] || 'data/maps/rc1/inputs.json'
const outDir = process.argv[3] || 'runs/paper/energy'
fs.mkdirSync(outDir, { recursive: true })

const data = JSON.parse(fs.readFileSync(inputsPath, 'utf8'))
const ref = data.ref

const MAP_KEYS = [
  { key: 'sand', park: 'dubai-100-mature', label: 'Sand (Dubai)' },
  { key: 'europe', park: 'europe-100-mature', label: 'Europe (Freiburg)' },
  { key: 'agri', park: 'agrisolar-100-mature', label: 'Agrisolar (Lake Constance)' },
]

function makePlant(parkKey, cfg = {}) {
  const l = data.parks[parkKey]
  const refH12 = { ...ref, sun: l.sky[12] }
  return { l, m: experiment(l, refH12, { aod: 0.05, cloud: 0.0, wind: 0.18, ...cfg }) }
}

const results = {
  meta: {
    inputs: inputsPath,
    synthetic_disclaimer: 'All electrical, optical, and soiling outputs are synthetic and uncalibrated (dev seed 100).',
    generated_at: new Date().toISOString(),
  },
  maps: {},
  agrisolar_crop_stages: {},
}

for (const { key, park, label } of MAP_KEYS) {
  const l = data.parks[park]
  const panels = l.catalogue.filter(p => p.kind === 'panel')
  const ratingW = l.farm ? 225 : 550
  const nRows = new Set(panels.map(p => p.row)).size

  // 1. AOD sweep (0.0 -> 1.0) at noon, cloud=0, clean
  const aodSweep = []
  let cleanAod0 = null
  for (const aod of [0.0, 0.05, 0.1, 0.2, 0.35, 0.5, 0.7, 0.85, 1.0]) {
    const { m } = makePlant(park, { aod, cloud: 0.0 })
    const r = m.read()
    if (cleanAod0 === null) cleanAod0 = r.watts
    aodSweep.push({
      aod,
      dc_kw: r.watts / 1000,
      ac_kw: r.ac / 1000,
      direct_w_m2: r.direct,
      diffuse_w_m2: r.diffuse,
      rel_pct: cleanAod0 > 0 ? (100 * r.watts) / cleanAod0 : 0,
    })
  }

  // 2. Cloud sweep (0% -> 100%) at noon, aod=0.05, clean
  const cloudSweep = []
  let cleanCloud0 = null
  for (let pct = 0; pct <= 100; pct += 10) {
    const cloud = pct / 100
    const { m } = makePlant(park, { aod: 0.05, cloud })
    const r = m.read()
    if (cleanCloud0 === null) cleanCloud0 = r.watts
    cloudSweep.push({
      cloud_pct: pct,
      dc_kw: r.watts / 1000,
      ac_kw: r.ac / 1000,
      direct_w_m2: r.direct,
      diffuse_w_m2: r.diffuse,
      rel_pct: cleanCloud0 > 0 ? (100 * r.watts) / cleanCloud0 : 0,
    })
  }

  // 3. Dust pulse & settling kinetics (default wind, 4096 parcels emitted over ticks 0..179, settled through tick 900 = 30 s @ 30 Hz)
  const { m: mDust } = makePlant(park, { aod: 0.05, cloud: 0.0, wind: 0.18 })
  const rClean = mDust.read()
  const kinetics = []
  let maxMassErr = 0
  for (let t = 0; t <= 900; t++) {
    if (t > 0) mDust.tick(true, 0)
    if (t % 15 === 0) {
      const r = mDust.read()
      maxMassErr = Math.max(maxMassErr, Math.abs(r.error))
      const touched = Object.values(r.panels).filter(p => p.kg > 0)
      const meanTargetSr = touched.length ? touched.reduce((a, b) => a + (b.sr ?? 1), 0) / touched.length : 1.0
      const minPanelSr = touched.length ? Math.min(...touched.map(p => p.sr ?? 1)) : 1.0
      kinetics.push({
        tick: t,
        seconds: r.seconds,
        emitted_g: r.emitted * 1000,
        air_g: r.air * 1000,
        retained_g: r.retained * 1000,
        ground_g: r.ground * 1000,
        outflow_g: r.outflow * 1000,
        mass_error_kg: r.error,
        dc_kw: r.watts / 1000,
        dc_loss_w: rClean.watts - r.watts,
        touched_panels: touched.length,
        mean_touched_sr: meanTargetSr,
        min_panel_sr: minPanelSr,
      })
    }
  }
  const rSettled = mDust.read()

  // 4. Rainfall wash kinetics at 5, 15, 30 mm/h from identical settled dusty state
  const rainWash = {}
  for (const rainMmH of [5, 15, 30]) {
    const { m: mRain } = makePlant(park, { aod: 0.05, cloud: 0.0, wind: 0.18 })
    for (let t = 1; t <= 900; t++) mRain.tick(true, 0)
    const before = mRain.read()
    const curve = [{
      minutes: 0,
      retained_g: before.retained * 1000,
      washed_g: before.washed * 1000,
      dc_loss_w: rClean.watts - before.watts,
      recovered_pct: 0,
    }]
    // Model applies wash(-expm1(-rain/3600/5)) every 30 ticks (= 1 s of engine tick);
    // simulate 3600 wash intervals (= 60 min of continuous rain) in steps of 60 intervals (1 min).
    const baseLoss = Math.max(1e-9, rClean.watts - before.watts)
    for (let min = 1; min <= 60; min++) {
      for (let s = 0; s < 60; s++) {
        mRain.wash(-Math.expm1(-rainMmH / 3600 / 5))
      }
      if (min === 1 || min === 2 || min === 5 || min % 5 === 0) {
        const cur = mRain.read()
        curve.push({
          minutes: min,
          retained_g: cur.retained * 1000,
          washed_g: cur.washed * 1000,
          dc_loss_w: rClean.watts - cur.watts,
          recovered_pct: 100 * (1 - (rClean.watts - cur.watts) / baseLoss),
        })
      }
    }
    rainWash[String(rainMmH)] = curve
  }

  // Full mechanical wash recovery check
  mDust.wash(1.0)
  const rWashed = mDust.read()
  const washRecoveryErrW = Math.abs(rWashed.watts - rClean.watts)

  // 5. 24-hour diurnal & per-row energy profiles (clean)
  const { m: mDay } = makePlant(park, { aod: 0.05, cloud: 0.0, wind: 0.18 })
  const dayFiles = day(l, mDay)
  const parseCsv = txt => {
    const lines = txt.trim().split('\n')
    const hdr = lines[0].split(',')
    return lines.slice(1).map(ln => {
      const vals = ln.split(',')
      const o = {}
      hdr.forEach((h, i) => {
        const v = vals[i]
        o[h] = v === '' || v === 'null' ? null : (isNaN(Number(v)) ? v : Number(v))
      })
      return o
    })
  }
  const rowRows = parseCsv(dayFiles['rows.csv'])
  const rowEnergy = parseCsv(dayFiles['row-energy.csv'])

  // Aggregate hourly totals across the whole farm
  const diurnal = []
  for (let h = 0; h < 24; h++) {
    const hrRows = rowRows.filter(x => x.hour === h)
    const dcKw = hrRows.reduce((a, b) => a + b.dc_w, 0) / 1000
    const acKw = hrRows.reduce((a, b) => a + b.ac_w, 0) / 1000
    diurnal.push({
      hour: h,
      elevation_deg: l.sky[h].elevation,
      azimuth_deg: l.sky[h].azimuth,
      dni_w_m2: l.sky[h].dni,
      dhi_w_m2: l.sky[h].dhi,
      dc_kw: dcKw,
      ac_kw: acKw,
    })
  }

  // Per-row summary (clean daily kWh, modules, peak noon DC kW)
  const perRow = rowEnergy.map(re => {
    const noonRow = rowRows.find(x => x.hour === 12 && x.row === re.row)
    return {
      row: re.row,
      row_number: re.row_number,
      modules: noonRow ? noonRow.modules : 0,
      noon_dc_kw: noonRow ? noonRow.dc_w / 1000 : 0,
      daily_dc_kwh: re.dc_kwh,
      daily_ac_kwh: re.ac_kwh,
      specific_yield_kwh_kwp: noonRow && noonRow.modules > 0 ? re.dc_kwh / (noonRow.modules * ratingW / 1000) : 0,
    }
  })

  results.maps[key] = {
    label,
    park,
    seed: l.seed,
    layout_hash: l.hash,
    panels: panels.length,
    rows: nRows,
    rating_w: ratingW,
    installed_kwp: (panels.length * ratingW) / 1000,
    noon_clean_dc_kw: rClean.watts / 1000,
    noon_clean_ac_kw: rClean.ac / 1000,
    daily_clean_dc_kwh: diurnal.reduce((a, b) => a + b.dc_kw, 0),
    daily_clean_ac_kwh: diurnal.reduce((a, b) => a + b.ac_kw, 0),
    dust_pulse_summary: {
      emitted_g: rSettled.emitted * 1000,
      retained_g: rSettled.retained * 1000,
      ground_g: rSettled.ground * 1000,
      outflow_g: rSettled.outflow * 1000,
      air_g: rSettled.air * 1000,
      max_mass_conservation_error_kg: maxMassErr,
      dc_loss_w: rClean.watts - rSettled.watts,
      wash_recovery_error_w: washRecoveryErrW,
      full_wash_restored: washRecoveryErrW < 1e-6,
    },
    aod_sweep: aodSweep,
    cloud_sweep: cloudSweep,
    dust_kinetics: kinetics,
    rain_wash: rainWash,
    diurnal,
    per_row: perRow,
  }
}

// 6. Agrisolar 4 crop stages + crop-plane light
for (const stage of ['seedling', 'mid', 'mature', 'harvested']) {
  const parkKey = `agrisolar-100-${stage}`
  const l = data.parks[parkKey]
  const { m } = makePlant(parkKey, { aod: 0.05, cloud: 0.0, wind: 0.18 })
  const rNoon = m.read()
  const beds = l.meta?.beds || []
  const lightDaily = l.meta?.crop_light_daily || {}

  // Group crop light by crop type and position
  const byCrop = {}
  for (const b of beds) {
    const prefix = `cr${String(b.bed).padStart(2, '0')}_`
    const entries = Object.entries(lightDaily).filter(([k]) => k.startsWith(prefix)).map(([, v]) => v)
    if (!entries.length) continue
    const bucket = (byCrop[b.crop] ??= { position: b.position, n_samples: 0, sum_frac: 0, sum_ground: 0, open_wh_m2: entries[0].open_wh_m2, min_frac: 1, max_frac: 0 })
    for (const e of entries) {
      bucket.n_samples++
      bucket.sum_frac += e.fraction
      bucket.sum_ground += e.ground_wh_m2
      bucket.min_frac = Math.min(bucket.min_frac, e.fraction)
      bucket.max_frac = Math.max(bucket.max_frac, e.fraction)
    }
  }
  const cropSummary = {}
  for (const [crop, b] of Object.entries(byCrop)) {
    cropSummary[crop] = {
      position: b.position,
      samples: b.n_samples,
      mean_fraction: b.sum_frac / b.n_samples,
      min_fraction: b.min_frac,
      max_fraction: b.max_frac,
      mean_ground_wh_m2: b.sum_ground / b.n_samples,
      open_wh_m2: b.open_wh_m2,
    }
  }
  results.agrisolar_crop_stages[stage] = {
    stage,
    crop_objects: l.meta?.counts?.crop ?? 0,
    noon_dc_kw: rNoon.watts / 1000,
    noon_ac_kw: rNoon.ac / 1000,
    daily_dc_kwh: l.meta?.daily_dc_kwh ?? null,
    daily_ac_kwh: l.meta?.daily_ac_kwh ?? null,
    crops: cropSummary,
  }
}

const outPath = path.join(outDir, 'weather_soiling.json')
fs.writeFileSync(outPath, JSON.stringify(results, null, 2))
console.log('WEATHER_SOILING_OK', outPath)
for (const [k, v] of Object.entries(results.maps)) {
  console.log(
    k,
    `panels=${v.panels}`,
    `rows=${v.rows}`,
    `kWp=${v.installed_kwp.toFixed(1)}`,
    `noonDC=${v.noon_clean_dc_kw.toFixed(2)}kW`,
    `dayDC=${v.daily_clean_dc_kwh.toFixed(1)}kWh`,
    `retained=${v.dust_pulse_summary.retained_g.toFixed(2)}g`,
    `loss=${v.dust_pulse_summary.dc_loss_w.toFixed(2)}W`,
    `massErr=${v.dust_pulse_summary.max_mass_conservation_error_kg.toExponential(2)}`,
    `washOK=${v.dust_pulse_summary.full_wash_restored}`
  )
}
