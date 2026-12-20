// Pure helpers for the 3D view (no DOM, testable in node).

// Wheel radius of the PhysX rover default (maps/physx_rover.py RoverDynamicsParams); the mesh uses it too, so
// spin = distance / radius rolls without visible slip.
export const WHEEL_R = 0.135
// Odometry ghost: the `stressed` profile of configs/robots/ugv_ratel_x.yaml (4 % / 8 % slip, 0.002 rad/s gyro
// bias), integrated from the true pose increments the way WheelGyroOdometry does. Uncalibrated placeholders.
export const ODOM = { longSlip: 0.04, latSlip: 0.08, gyroBias: 0.002, halfTrack: 0.31 }

/** Advance a dead-reckoned pose by the true planar motion (ds m, dyaw rad, dt s) with the ODOM error model. */
export function odomStep(o, ds, dyaw, dt, m = ODOM) {
  const yaw = o.yaw + dyaw + m.gyroBias * dt
  const d = ds / (1 - m.longSlip)
  const lat = m.latSlip * (dt > 0 ? dyaw / dt : 0) * m.halfTrack * dt // unseen outward slide -> inward offset
  return {
    x: o.x + d * Math.cos(yaw) - lat * Math.sin(yaw),
    y: o.y + d * Math.sin(yaw) + lat * Math.cos(yaw),
    yaw,
  }
}

/** Rolling angle increment (rad) of a wheel at lateral offset `side` (m, +left) for body motion (ds, dyaw). */
export const wheelSpin = (ds, dyaw, side, r = WHEEL_R) => (ds - dyaw * side) / r
