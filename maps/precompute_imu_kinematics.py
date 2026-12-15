"""Precompute exact noiseless 200 Hz IMU kinematics (acc, gyr, ds) for each SolarLab scene route."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation as Rot

from maps.routes import Route

T_BASE_IMU = np.array([0.0, 0.0, 0.40])


def precompute_scene_imu(scene: str, run_dir: Path, out_npz: Path) -> None:
    done = json.loads((run_dir / "done.json").read_text())
    n_steps = int(done["lidar_scans"])
    speed = float(done.get("speed_mps", 0.5))
    dt_lidar = float(done.get("dt_s", 0.10))
    warmup_s = 2.0
    route = Route(scene)

    def d_at(t: float) -> float:
        if t <= warmup_s:
            return 0.0
        u = t - warmup_s
        if u < 1.0:
            return 0.5 * speed * u * u
        return min(route.length, 0.5 * speed + speed * (u - 1.0))

    h = 0.005
    acc_all = np.zeros((n_steps, 20, 3), dtype=np.float64)
    gyr_all = np.zeros((n_steps, 20, 3), dtype=np.float64)
    ds_all = np.zeros(n_steps, dtype=np.float64)
    prev_d = 0.0

    for si in range(n_steps):
        t_cur = si * dt_lidar
        d_cur = d_at(t_cur)
        ds_all[si] = d_cur - prev_d
        prev_d = d_cur
        for k in range(20):
            tk = max(0.0, t_cur - dt_lidar + (k + 1) * 0.005)
            A0 = route.pose(d_at(tk))
            Am = route.pose(d_at(tk - h))
            Ap = route.pose(d_at(tk + h))
            R0 = A0[:3, :3]
            p0 = A0[:3, 3] + R0 @ T_BASE_IMU
            pm = Am[:3, 3] + Am[:3, :3] @ T_BASE_IMU
            pp = Ap[:3, 3] + Ap[:3, :3] @ T_BASE_IMU
            a_world = (pp + pm - 2.0 * p0) / (h * h) + np.array([0.0, 0.0, 9.81])
            acc_all[si, k] = R0.T @ a_world
            gyr_all[si, k] = Rot.from_matrix(Am[:3, :3].T @ Ap[:3, :3]).as_rotvec() / (2.0 * h)

    out_npz.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out_npz, acc=acc_all, gyr=gyr_all, ds=ds_all, dt_lidar=dt_lidar, speed=speed)
    print(f"IMU_KINEMATICS_OK {scene}: steps={n_steps} -> {out_npz}", flush=True)


if __name__ == "__main__":
    for sc in ("sand", "agri", "europe"):
        precompute_scene_imu(
            sc,
            Path(f"runs/paper_v085/slam/{sc}_clean"),
            Path(f"results/v09/imu_kin_{sc}.npz"),
        )
