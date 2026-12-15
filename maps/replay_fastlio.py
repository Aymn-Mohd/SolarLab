"""Live ROS 2 Humble FAST-LIO2 replay over recorded RTX LiDAR clouds.bin + 200 Hz IMU (CPU-only).

Supports:
  - B4 fix: paced IMU (5-sample sub-batches) + synchronized scan acknowledgement so FAST-LIO2
    processes ~100% of published scans without SensorDataQoS/depth-10 drops.
  - 5.2: independent repeats r = 0..4 and seeds (dev=100; sealed=0..4).
  - 5.3: LiDAR dust attenuation & backscatter via maps/lidar_dust.py at AOD in {0.05, 0.45, 1.00}.
"""
from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import time
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation as Rot

from maps.lidar_dust import DEFAULT_K_L, apply_lidar_dust_structured

VELO_DTYPE = np.dtype([
    ("x", "<f4"), ("y", "<f4"), ("z", "<f4"),
    ("intensity", "<f4"), ("time", "<f4"), ("ring", "<u2"), ("pad", "<u2"),
])
T0: int = 1802678400 * 10**9



def reconstruct_scan_steps(run_dir: Path, n_scans: int, dt_lidar: float, n_total_steps: int) -> np.ndarray:
    """Return exact integer step index for each scan in clouds.bin (zero silent fallback)."""
    steps_npy = run_dir / "clouds_steps.npy"
    if steps_npy.exists():
        steps = np.load(steps_npy).astype(int)
        if len(steps) != n_scans:
            raise RuntimeError(f"clouds_steps.npy length {len(steps)} != clouds.bin scans {n_scans}")
        return steps
    if n_scans == n_total_steps:
        return np.arange(n_scans, dtype=int)
    lio_p = run_dir / "fastlio.tum"
    if not lio_p.exists():
        raise RuntimeError(f"Cannot align {n_scans} scans to {n_total_steps} steps without clouds_steps.npy or fastlio.tum")
    lio_t = np.loadtxt(lio_p)[:, 0]
    offset = float(np.median(lio_t - np.floor(lio_t / dt_lidar) * dt_lidar))
    post_steps = np.rint((lio_t - offset) / dt_lidar).astype(int)
    n_init = int(post_steps[0])
    init_steps = np.arange(n_init, dtype=int)
    rem = n_scans - len(init_steps) - len(post_steps)
    if rem < 0 or rem > 10:
        raise RuntimeError(f"Unexpected scan alignment residual rem={rem} (n_scans={n_scans}, n_init={n_init}, n_lio={len(post_steps)})")
    tail_steps = np.arange(int(post_steps[-1]) + 1, int(post_steps[-1]) + 1 + rem, dtype=int)
    steps = np.concatenate([init_steps, post_steps, tail_steps])
    if len(steps) != n_scans or not np.all(np.diff(steps) > 0):
        raise RuntimeError(f"Non-monotonic reconstructed scan steps for {run_dir}")
    return steps


def load_clouds_bin(path: Path) -> list[np.ndarray]:
    scans: list[np.ndarray] = []
    with path.open("rb") as f:
        while True:
            hdr = f.read(4)
            if len(hdr) < 4:
                break
            n = int.from_bytes(hdr, "little")
            buf = f.read(n * VELO_DTYPE.itemsize)
            if len(buf) < n * VELO_DTYPE.itemsize:
                break
            scans.append(np.frombuffer(buf, dtype=VELO_DTYPE).copy())
    return scans


def run_fastlio_replay(
    scene: str,
    run_dir: Path,
    imu_npz: Path,
    out_tum: Path,
    aod: float = 0.05,
    seed: int = 100,
    repeat: int = 0,
    k_l: float = DEFAULT_K_L,
    ros_domain: int = 106,
    acc_noise: float = 0.002,
    gyr_noise: float = 0.001,
    save_odom_tum: Path | None = None,
) -> dict[str, float]:
    import rclpy
    from builtin_interfaces.msg import Time
    from nav_msgs.msg import Odometry
    from sensor_msgs.msg import Imu, PointCloud2, PointField
    from std_msgs.msg import Header

    scans = load_clouds_bin(run_dir / "clouds.bin")
    if not scans:
        raise RuntimeError(f"No LiDAR scans in {run_dir / 'clouds.bin'}")
    kin = np.load(imu_npz)
    acc_clean = kin["acc"]
    gyr_clean = kin["gyr"]
    ds_clean = kin["ds"]
    dt_lidar = float(kin["dt_lidar"])
    scan_steps = reconstruct_scan_steps(run_dir, len(scans), dt_lidar, len(ds_clean))
    step_to_scan = {int(s): idx for idx, s in enumerate(scan_steps) if int(s) < len(ds_clean)}
    n_steps = len(ds_clean)

    def ros_stamp(ns: int) -> Time:
        return Time(sec=int(ns // 10**9), nanosec=int(ns % 10**9))

    os.environ["ROS_DOMAIN_ID"] = str(ros_domain)
    os.environ["ROS_LOCALHOST_ONLY"] = "1"
    os.environ["RMW_IMPLEMENTATION"] = "rmw_fastrtps_cpp"

    root = Path.cwd()
    d_v6 = root / ".local/v6"
    lio_work = out_tum.parent / f"lio_tmp_{scene}_s{seed}_r{repeat}_aod{aod:.2f}"
    (lio_work / "PCD").mkdir(parents=True, exist_ok=True)
    lio_env = os.environ.copy()
    lio_env["LD_LIBRARY_PATH"] = f"{d_v6 / 'minstall/lib'}:{d_v6 / 'fb'}:{lio_env.get('LD_LIBRARY_PATH', '')}"
    lio_log = lio_work / "fastlio.log"
    lio_proc = subprocess.Popen(
        [str(d_v6 / "fb/fastlio_mapping"), "--ros-args", "--params-file", str(root / "maps/lio.yaml")],
        cwd=str(lio_work),
        env=lio_env,
        stdout=lio_log.open("w"),
        stderr=subprocess.STDOUT,
    )

    rclpy.init()
    node = rclpy.create_node(f"solarlab_replay_{scene}_s{seed}_r{repeat}")
    fastlio_poses: list[list[float]] = []

    def on_odom(msg: Odometry) -> None:
        t = msg.header.stamp
        pos = msg.pose.pose.position
        q = msg.pose.pose.orientation
        fastlio_poses.append([t.sec - T0 // 10**9 + t.nanosec * 1e-9, pos.x, pos.y, pos.z, q.x, q.y, q.z, q.w])

    node.create_subscription(Odometry, "/Odometry", on_odom, 200)
    pub_lidar = node.create_publisher(PointCloud2, "/velodyne_points", 50)
    pub_imu = node.create_publisher(Imu, "/imu/data", 200)
    fields = [
        PointField(name=k, offset=i * 4, datatype=PointField.UINT16 if k == "ring" else PointField.FLOAT32, count=1)
        for i, k in enumerate(("x", "y", "z", "intensity", "time", "ring"))
    ]

    t_wall0 = time.monotonic()
    try:
        t_wait = time.monotonic()
        while not (pub_lidar.get_subscription_count() and pub_imu.get_subscription_count()):
            if time.monotonic() - t_wait > 15.0:
                raise RuntimeError("fastlio_mapping did not subscribe within 15s")
            rclpy.spin_once(node, timeout_sec=0.05)
        time.sleep(0.2)

        rng_imu = np.random.default_rng([seed, repeat, 11, sum(ord(c) for c in scene)])
        rng_dust = np.random.default_rng([seed, repeat, 23, int(round(aod * 1000)), sum(ord(c) for c in scene)])

        pos_o = np.zeros(3)
        R_o = np.eye(3)
        odom_rows: list[list[float]] = []
        n_published = 0
        total_dropped = 0.0
        total_in = 0.0
        total_bs = 0.0

        for step_i in range(n_steps):
            t_cur = step_i * dt_lidar
            ns = T0 + int(round(t_cur * 1e9))

            # Publish 200 Hz IMU in paced 5-message sub-batches (B4 fix)
            acc_n = acc_clean[step_i] + rng_imu.normal(0.0, acc_noise, (20, 3))
            gyr_n = gyr_clean[step_i] + rng_imu.normal(0.0, gyr_noise, (20, 3))
            for k in range(20):
                tk = max(0.0, t_cur - dt_lidar + (k + 1) * 0.005)
                im = Imu(header=Header(stamp=ros_stamp(T0 + int(round(tk * 1e9))), frame_id="imu_link"))
                im.linear_acceleration.x, im.linear_acceleration.y, im.linear_acceleration.z = map(float, acc_n[k])
                im.angular_velocity.x, im.angular_velocity.y, im.angular_velocity.z = map(float, gyr_n[k])
                pub_imu.publish(im)
                if k % 5 == 4:
                    time.sleep(0.002)
                    rclpy.spin_once(node, timeout_sec=0.0)
                R_o = R_o @ Rot.from_rotvec(gyr_n[k] * 0.005).as_matrix()
                if k == 19:
                    ds = float(ds_clean[step_i]) * (1.0 + float(rng_imu.normal(0.0, 0.005)))
                    pos_o = pos_o + R_o[:, 0] * ds
                    q_o = Rot.from_matrix(R_o).as_quat()
                    odom_rows.append([t_cur, *pos_o.tolist(), *q_o.tolist()])

            scan_idx = step_to_scan.get(step_i)
            if scan_idx is None:
                continue
            pts, st = apply_lidar_dust_structured(scans[scan_idx], aod=aod, rng=rng_dust, k_l=k_l)
            total_in += st["n_in"]
            total_dropped += st["n_dropped"]
            total_bs += st["n_backscatter"]

            if len(pts):
                prev_n = len(fastlio_poses)
                pc = PointCloud2(
                    header=Header(stamp=ros_stamp(ns), frame_id="lidar_link"),
                    height=1,
                    width=len(pts),
                    fields=fields,
                    point_step=24,
                    row_step=pts.nbytes,
                    is_dense=True,
                    data=pts.tobytes(),
                )
                pub_lidar.publish(pc)
                n_published += 1
                # Synchronized wait for FAST-LIO2 pose emission (B4 fix)
                t_s0 = time.monotonic()
                wait_lim = 0.20 if step_i >= 10 else 0.03
                while len(fastlio_poses) == prev_n and (time.monotonic() - t_s0) < wait_lim:
                    rclpy.spin_once(node, timeout_sec=0.002)

        for _ in range(100):
            rclpy.spin_once(node, timeout_sec=0.005)

        if not fastlio_poses:
            raise RuntimeError(f"FAST-LIO2 produced 0 poses for {scene} aod={aod} seed={seed} r={repeat}")

        out_tum.parent.mkdir(parents=True, exist_ok=True)
        np.savetxt(out_tum, np.asarray(fastlio_poses))
        if save_odom_tum is not None:
            save_odom_tum.parent.mkdir(parents=True, exist_ok=True)
            np.savetxt(save_odom_tum, np.asarray(odom_rows))

        wall_s = round(time.monotonic() - t_wall0, 2)
        proc_pct = round(100.0 * len(fastlio_poses) / max(1, n_published), 2)
        meta = dict(
            scene=scene,
            aod=aod,
            seed=seed,
            repeat=repeat,
            n_published=n_published,
            n_processed=len(fastlio_poses),
            processed_pct=proc_pct,
            dropout_pct=round(100.0 * total_dropped / max(1.0, total_in), 2),
            backscatter_pts=int(total_bs),
            wall_s=wall_s,
        )
        print(
            f"REPLAY_FASTLIO_OK {scene} aod={aod:.2f} s={seed} r={repeat}: "
            f"processed={len(fastlio_poses)}/{n_published} ({proc_pct:.2f}%) "
            f"drop={meta['dropout_pct']:.1f}% wall={wall_s}s",
            flush=True,
        )
        return meta
    finally:
        try:
            node.destroy_node()
            rclpy.shutdown()
        except Exception:
            pass
        if lio_proc.poll() is None:
            lio_proc.send_signal(signal.SIGINT)
            try:
                lio_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                lio_proc.kill()
                lio_proc.wait()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scene", required=True, choices=["sand", "agri", "europe"])
    ap.add_argument("--run-dir", required=True, type=Path)
    ap.add_argument("--imu-npz", required=True, type=Path)
    ap.add_argument("--out-tum", required=True, type=Path)
    ap.add_argument("--out-meta", type=Path, default=None)
    ap.add_argument("--out-odom", type=Path, default=None)
    ap.add_argument("--aod", type=float, default=0.05)
    ap.add_argument("--seed", type=int, default=100)
    ap.add_argument("--repeat", type=int, default=0)
    ap.add_argument("--k-l", type=float, default=DEFAULT_K_L)
    ap.add_argument("--ros-domain", type=int, default=106)
    args = ap.parse_args()
    meta = run_fastlio_replay(
        scene=args.scene,
        run_dir=args.run_dir,
        imu_npz=args.imu_npz,
        out_tum=args.out_tum,
        aod=args.aod,
        seed=args.seed,
        repeat=args.repeat,
        k_l=args.k_l,
        ros_domain=args.ros_domain,
        save_odom_tum=args.out_odom,
    )
    if args.out_meta is not None:
        args.out_meta.parent.mkdir(parents=True, exist_ok=True)
        args.out_meta.write_text(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
