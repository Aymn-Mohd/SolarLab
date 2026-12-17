// Real-time weather & solar geometry via Open-Meteo (CC-BY-4.0, no API key required).
// Supports all three SolarLab maps (Dubai Al Maktoum Desert, Europe Freiburg, Agrisolar Lake Constance).

export const SITES = {
 dubai:     {map:'sand',   name:'Al Maktoum Solar Park, Dubai UAE', lat:24.755, lon:55.365, tz:'Asia/Dubai',    utcOffsetSec:14400},
 sand:      {map:'sand',   name:'Al Maktoum Solar Park, Dubai UAE', lat:24.755, lon:55.365, tz:'Asia/Dubai',    utcOffsetSec:14400},
 europe:    {map:'europe', name:'Freiburg Solar Park, Germany',     lat:47.999, lon:7.842,  tz:'Europe/Berlin', utcOffsetSec:3600},
 agrisolar: {map:'agri',   name:'Lake Constance Agrisolar, Germany',lat:47.850, lon:9.180,  tz:'Europe/Berlin', utcOffsetSec:3600},
 agri:      {map:'agri',   name:'Lake Constance Agrisolar, Germany',lat:47.850, lon:9.180,  tz:'Europe/Berlin', utcOffsetSec:3600},
}

const RAD = Math.PI / 180
const DEG = 180 / Math.PI

/**
 * Analytical NOAA/Spencer solar position for a UTC Date at (lat, lon) in degrees.
 * Returns {elevation, azimuth, east, north, up, am} matching SolarLab sky.json conventions.
 */
export function solarPosition(dateUtc, latDeg, lonDeg){
 const d = dateUtc instanceof Date ? dateUtc : new Date(dateUtc)
 const startOfYear = Date.UTC(d.getUTCFullYear(), 0, 1)
 const doy = Math.floor((d.getTime() - startOfYear) / 86400000) + 1
 const utcHours = d.getUTCHours() + d.getUTCMinutes() / 60 + d.getUTCSeconds() / 3600
 // Fractional year gamma (radians)
 const gamma = (2 * Math.PI / 365) * (doy - 1 + (utcHours - 12) / 24)
 // Equation of time (minutes) & solar declination (radians)
 const eqtime = 229.18 * (0.000075 + 0.001868 * Math.cos(gamma) - 0.032077 * Math.sin(gamma)
  - 0.014615 * Math.cos(2 * gamma) - 0.040849 * Math.sin(2 * gamma))
 const decl = 0.006918 - 0.399912 * Math.cos(gamma) + 0.070257 * Math.sin(gamma)
  - 0.006758 * Math.cos(2 * gamma) + 0.000907 * Math.sin(2 * gamma)
  - 0.002697 * Math.cos(3 * gamma) + 0.00148 * Math.sin(3 * gamma)
 const tst = (utcHours * 60 + eqtime + 4 * lonDeg) % 1440
 const haDeg = (tst < 0 ? tst + 1440 : tst) / 4 - 180
 const ha = haDeg * RAD
 const lat = latDeg * RAD
 const sinEl = Math.sin(lat) * Math.sin(decl) + Math.cos(lat) * Math.cos(decl) * Math.cos(ha)
 const elRad = Math.asin(Math.max(-1, Math.min(1, sinEl)))
 const elDeg = elRad * DEG
 const cosEl = Math.max(1e-6, Math.cos(elRad))
 const cosAz = Math.max(-1, Math.min(1, (Math.sin(decl) - Math.sin(lat) * sinEl) / (Math.cos(lat) * cosEl)))
 let azDeg = Math.acos(cosAz) * DEG
 if (ha > 0) azDeg = 360 - azDeg
 const azRad = azDeg * RAD
 const up = Math.sin(elRad)
 const east = Math.cos(elRad) * Math.sin(azRad)
 const north = Math.cos(elRad) * Math.cos(azRad)
 // Kasten-Young (1989) airmass
 const am = elDeg > 0.5 ? 1 / (up + 0.50572 * Math.pow(elDeg + 6.07995, -1.6364)) : 38.0
 return {
  elevation: +elDeg.toFixed(4),
  azimuth: +azDeg.toFixed(4),
  east: +east.toFixed(6),
  north: +north.toFixed(6),
  up: +up.toFixed(6),
  am: +Math.min(38, am).toFixed(4),
 }
}

/** Convert Open-Meteo local ISO timestamp ("YYYY-MM-DDTHH:MM") + utc_offset_seconds to a UTC Date. */
export function parseLocalIso(isoLocal, utcOffsetSec){
 const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(isoLocal || '')
 if (!m) return new Date()
 const ms = Date.UTC(+m[1], +m[2] - 1, +m[3], +m[4], +m[5]) - (utcOffsetSec || 0) * 1000
 return new Date(ms)
}

function clamp(v, lo, hi){ return Math.max(lo, Math.min(hi, v)) }

function buildEntry(timeIso, utcOffsetSec, lat, lon, raw, aodVal, dustVal, pm10Val){
 const dt = parseLocalIso(timeIso, utcOffsetSec)
 const sol = solarPosition(dt, lat, lon)
 const temp_c = Number(raw.temperature_2m ?? 25)
 const rh_pct = Number(raw.relative_humidity_2m ?? 40)
 const cloud_pct = clamp(Number(raw.cloud_cover ?? 0), 0, 100)
 const rain_mm_h = Math.max(0, Number(raw.rain ?? raw.precipitation ?? 0))
 const wind_mps = Math.max(0, Number(raw.wind_speed_10m ?? 1.5))
 const wind_dir_deg = Number(raw.wind_direction_10m ?? 270)
 // Meteorological wind direction = FROM angle (deg CW from N); drift vector points toward (dir + 180).
 // East component of drift velocity, gently scaled and clamped to [-1, 1] for dust parcel engine stability.
 const toRad = ((wind_dir_deg + 180) % 360) * RAD
 const wind_east_mps = +clamp(Math.sin(toRad) * Math.min(wind_mps, 8) / 8, -1, 1).toFixed(2)
 const ghi = Math.max(0, Number(raw.shortwave_radiation ?? 0))
 const dni = Math.max(0, Number(raw.direct_normal_irradiance ?? 0))
 const dhi = Math.max(0, Number(raw.diffuse_radiation ?? 0))
 const aod = +clamp(Number(aodVal ?? 0.10), 0, 1.5).toFixed(3)
 const dust_ug_m3 = +Math.max(0, Number(dustVal ?? 0)).toFixed(1)
 const pm10_ug_m3 = +Math.max(0, Number(pm10Val ?? 0)).toFixed(1)
 const hour = Number((/T(\d{2})/.exec(timeIso || '') || [, 12])[1])
 return {
  time: timeIso,
  hour,
  temp_c: +temp_c.toFixed(1),
  rh_pct: +rh_pct.toFixed(0),
  cloud_pct: +cloud_pct.toFixed(0),
  cloud: +(cloud_pct / 100).toFixed(3),
  rain_mm_h: +rain_mm_h.toFixed(2),
  wind_mps: +wind_mps.toFixed(2),
  wind_dir_deg: +wind_dir_deg.toFixed(0),
  wind_east_mps,
  ghi_w_m2: +ghi.toFixed(1),
  dni_w_m2: +dni.toFixed(1),
  dhi_w_m2: +dhi.toFixed(1),
  aod,
  dust_ug_m3,
  pm10_ug_m3,
  sun: {
   hour,
   ...sol,
   dni: +dni.toFixed(2),
   dhi: +dhi.toFixed(2),
   ghi: +ghi.toFixed(2),
   live_irradiance: true,
  },
 }
}

const _cache = new Map()
async function fetchWithRetry(url, fetchImpl, attempts = 3){
 let lastErr = null
 for (let i = 0; i < attempts; i++) {
  try {
   const res = await fetchImpl(url)
   if (res && res.ok) return res
   if (res && res.status !== 429 && res.status < 500) return res
   lastErr = new Error(`HTTP ${res ? res.status : 'network error'}`)
  } catch (e) {
   lastErr = e
  }
  if (i + 1 < attempts) await new Promise(r => setTimeout(r, 600 * (i + 1)))
 }
 throw lastErr || new Error('network error')
}

/**
 * Fetch live weather + solar irradiance + CAMS aerosol optical depth & dust from Open-Meteo.
 * Returns normalized snapshot with `current` and 24-hour `hourly` entries for today.
 */
export async function fetchLiveWeather(presetKey, fetchImpl = globalThis.fetch, {force = false} = {}){
 const site = SITES[presetKey] || SITES.dubai
 const cached = _cache.get(site.map)
 if (!force && cached && (Date.now() - cached.ts) < 60000) return cached.data
 const wxUrl = `https://api.open-meteo.com/v1/forecast?latitude=${site.lat}&longitude=${site.lon}`
  + `&current=temperature_2m,relative_humidity_2m,precipitation,rain,cloud_cover,wind_speed_10m,wind_direction_10m,shortwave_radiation,direct_normal_irradiance,diffuse_radiation`
  + `&hourly=temperature_2m,relative_humidity_2m,precipitation,rain,cloud_cover,wind_speed_10m,wind_direction_10m,shortwave_radiation,direct_normal_irradiance,diffuse_radiation`
  + `&wind_speed_unit=ms&forecast_days=1&timezone=${encodeURIComponent(site.tz)}`
 const aqUrl = `https://air-quality-api.open-meteo.com/v1/air-quality?latitude=${site.lat}&longitude=${site.lon}`
  + `&current=aerosol_optical_depth,dust,pm10,pm2_5`
  + `&hourly=aerosol_optical_depth,dust,pm10&forecast_days=1&timezone=${encodeURIComponent(site.tz)}`

 const [wxRes, aqRes] = await Promise.all([
  fetchWithRetry(wxUrl, fetchImpl, 3),
  fetchWithRetry(aqUrl, fetchImpl, 2).catch(() => null),
 ])
 if (!wxRes || !wxRes.ok) throw new Error(`Open-Meteo weather HTTP ${wxRes ? wxRes.status : 'network error'}`)
 const wx = await wxRes.json()
 const aq = aqRes && aqRes.ok ? await aqRes.json() : null
 const off = wx.utc_offset_seconds ?? site.utcOffsetSec
 const tzName = wx.timezone || site.tz
 const tzAbbr = wx.timezone_abbreviation || ''

 const curRaw = wx.current || {}
 const aqCur = aq?.current || {}
 const current = buildEntry(
  curRaw.time, off, site.lat, site.lon, curRaw,
  aqCur.aerosol_optical_depth, aqCur.dust, aqCur.pm10,
 )

 const hWx = wx.hourly || {}
 const hAq = aq?.hourly || {}
 const times = hWx.time || []
 const hourly = []
 for (let i = 0; i < Math.min(24, times.length); i++) {
  const row = {
   temperature_2m: hWx.temperature_2m?.[i],
   relative_humidity_2m: hWx.relative_humidity_2m?.[i],
   precipitation: hWx.precipitation?.[i],
   rain: hWx.rain?.[i],
   cloud_cover: hWx.cloud_cover?.[i],
   wind_speed_10m: hWx.wind_speed_10m?.[i],
   wind_direction_10m: hWx.wind_direction_10m?.[i],
   shortwave_radiation: hWx.shortwave_radiation?.[i],
   direct_normal_irradiance: hWx.direct_normal_irradiance?.[i],
   diffuse_radiation: hWx.diffuse_radiation?.[i],
  }
  hourly.push(buildEntry(
   times[i], off, site.lat, site.lon, row,
   hAq.aerosol_optical_depth?.[i] ?? aqCur.aerosol_optical_depth,
   hAq.dust?.[i] ?? aqCur.dust,
   hAq.pm10?.[i] ?? aqCur.pm10,
  ))
 }

 const result = {
  source: aq ? 'Open-Meteo + CAMS Air Quality (live)' : 'Open-Meteo Weather (live)',
  license: 'CC-BY-4.0 (open-meteo.com)',
  preset: presetKey,
  site_name: site.name,
  lat: site.lat,
  lon: site.lon,
  timezone: tzName,
  tz_abbr: tzAbbr,
  utc_offset_seconds: off,
  fetched_utc: new Date().toISOString(),
  observed_time: current.time,
  current,
  hourly,
 }
 _cache.set(site.map, {ts: Date.now(), data: result})
 return result
}
