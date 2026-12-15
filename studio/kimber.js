// Streaming equivalent of pvlib.soiling.kimber (pvlib 0.16.1) for the Studio engine and twin clock.
// pvlib semantics reproduced:
//  * rain_accum = rainfall.rolling('24h', closed='right').sum(): rain falling in (t - 24 h, t].
//  * rain event at t when rain_accum > cleaning_threshold (strict).
//  * grace window active while an event lies in (t - 14 d, t]; loss is 0 throughout.
//  * outside grace, loss grows by soiling_loss_rate × step/1 d from 0 at the last grace stamp
//    (or from initial_soiling at t = 0); the output is clipped to max_soiling, the state is not.
//  * a manual wash zeroes loss at its stamp with no grace.
// SR = 1 − loss is the IEC 61724-1 soiling ratio. Rain is integrated exactly from piecewise-constant
// mm/h segments, which equals pvlib's rolling sum whenever step boundaries fall on t − 24 h (any
// uniform step dividing 24 h, including the 1 s Studio step).
export const SOILING = ['kimber', 'legacy']
export const KIMBER = { threshold: 6, grace: 14 * 86400, max: 0.3, window: 86400, tol: 1e-9 }
export const LAW = {
  kimber: 'pvlib-kimber-rolling-24h',
  legacy: 'legacy-calendar-day-reset',
  surface: 'surface-extension',
}
export const law = (c) => (c.coupled ? LAW.surface : LAW[c.soiling])
export function kimberInit(loss) {
  return { u: [...loss], seg: [], event: null, t: 0 }
}
// Rain in (t − window, t] in mm from segments [start_s, end_s, mm_per_h].
export function rainWindow(k, t = k.t, window = KIMBER.window) {
  let mm = 0
  const lo = t - window
  for (const [a, b, r] of k.seg) {
    const x = Math.max(a, lo),
      y = Math.min(b, t)
    if (y > x) mm += (r * (y - x)) / 3600
  }
  return mm
}
export const inGrace = (k, t = k.t) => k.event !== null && t - k.event < KIMBER.grace
// Per-row soiling_loss_rate as a fraction per day. Seeded row multipliers keep row 0 as the clean
// reference; soil availability, wind and moisture scale the site rate exactly as in v0.6.
export const kimberRates = (c, factors) =>
  factors.map((f) => (c.rate / 100) * f * c.soil * (0.5 + c.wind / 4) * (1 - c.moisture / 100))
// Advance dt seconds with rain c.rain mm/h during the step; writes clipped loss back to a.loss.
export function kimberStep(a, dt) {
  const k = a.kimber,
    c = a.c,
    t0 = k.t,
    t = (k.t = t0 + dt)
  if (c.rain > 0) {
    const last = k.seg.at(-1)
    if (last && last[1] === t0 && last[2] === c.rain) last[1] = t
    else k.seg.push([t0, t, c.rain])
  }
  while (k.seg.length && k.seg[0][1] <= t - KIMBER.window) k.seg.shift()
  if (rainWindow(k, t) > KIMBER.threshold + KIMBER.tol) k.event = t
  if (inGrace(k, t)) k.u.fill(0)
  else {
    const rates = kimberRates(c, a.factors)
    for (let i = 0; i < k.u.length; i++) k.u[i] += (rates[i] * dt) / 86400
  }
  for (let i = 0; i < k.u.length; i++) a.loss[i] = Math.min(KIMBER.max, k.u[i])
}
// Manual wash: pvlib manual_wash_dates semantics. Dust pulse: SolarLab extension outside pvlib,
// equivalent to restarting pvlib with initial_soiling raised by 0.05 (erased if inside grace).
export function kimberAction(a, kind) {
  const k = a.kimber
  for (let i = 0; i < k.u.length; i++)
    k.u[i] = i && kind === 'dust' ? Math.min(KIMBER.max, k.u[i]) + 0.05 : 0
  for (let i = 0; i < k.u.length; i++) a.loss[i] = Math.min(KIMBER.max, k.u[i])
}
// Named compatibility for saved experiments: a v0.6 spec without a soiling field ran the legacy law.
export function upgrade(spec) {
  if (spec.version === '0.6-dev' && spec.config && spec.config.soiling === undefined)
    return { ...spec, config: { ...spec.config, soiling: 'legacy' } }
  return spec
}
