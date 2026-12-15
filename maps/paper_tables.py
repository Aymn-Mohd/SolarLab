"""Generate ready-to-paste IEEE LaTeX tables (docs/paper/tables.tex) and summary CSVs from benchmark JSONs."""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

MAP_ORDER = ['sand', 'agri', 'europe']
MAP_NAMES = {
    'sand': 'Sand (Dubai)',
    'agri': 'Agrisolar (Lake Constance)',
    'europe': 'Europe (Freiburg)',
}
MAP_ROLES = {
    'sand': 'Flat desert serpentine across 4 corridors; low-contrast sand ground and uniform south-facing racks.',
    'agri': 'Elevated 4.2\\,m agrivoltaic park (5 rows, 200 modules) across 4 corridors with 3D USDZ crops and farm landmarks.',
    'europe': '3-corridor loop + southern gate return across sloped 10,824-module scan-converted utility farm.',
}


def fmt(val, digits=2, suffix=''):
    if val is None:
        return '\\texttimes'
    return f'{val:.{digits}f}{suffix}'


def generate(paper_dir: Path, out_dir: Path):
    out_dir.mkdir(parents=True, exist_ok=True)
    slam = json.loads((paper_dir / 'results' / 'slam_benchmark.json').read_text())
    vpr = json.loads((paper_dir / 'results' / 'vpr_benchmark.json').read_text())
    wx = json.loads((paper_dir / 'energy' / 'weather_soiling.json').read_text())
    el = json.loads((paper_dir / 'energy' / 'electrical_bypass_study.json').read_text())

    tex = []
    tex.append('% Auto-generated IEEEtran-compatible tables from SolarLab benchmark JSON outputs.')
    tex.append('% Requires \\usepackage{booktabs,multirow,amssymb}')
    tex.append('% All results are synthetic (Isaac Sim 5.1, dev seed 100; sealed test seeds 0-4 untouched).\n')

    # ---------------- TABLE I: Scenes & GT Trajectories (MarsLab Table V) ----------------
    tex.append(r"""\begin{table*}[t]
\centering
\caption{SolarLab Benchmark Scenes and Shared Ground-Truth Trajectories (Adapted from MarsLab Table~V).}
\label{tab:scenes}
\begin{tabular}{lrrrrrrp{6.0cm}}
\toprule
Scene & Modules & Rows & Capacity (kWp) & GT Length (m) & RGB-D Frames & LiDAR Scans & Trajectory Role \\
\midrule""")
    for m in MAP_ORDER:
        wm = wx['maps'][m]
        sm = slam['maps'][m]
        tex.append(
            f"{MAP_NAMES[m]} & {wm['panels']:,} & {wm['rows']} & {wm['installed_kwp']:.1f} & "
            f"{sm['route_length_m']:.1f} & {sm['rgb_frames']:,} & {sm['lidar_scans']:,} & {MAP_ROLES[m]} \\\\"
        )
    tex.append(r"""\bottomrule
\end{tabular}
\end{table*}
""")

    # ---------------- TABLE II: Multi-Scene SLAM Benchmark (MarsLab Table IV) ----------------
    tex.append(r"""\begin{table*}[t]
\centering
\caption{Multi-Scene SLAM Benchmark: Umeyama ATE RMSE (m), Translational RPE (m), Drift (\% of distance), and Tracking Rate (\%) Across Low Dust ($\mathrm{AOD}=0.05$) and High Dust ($\mathrm{AOD}=1.00$). Sim(3) alignment for monocular ORB-SLAM3; SE(3) for all metric methods. \texttimes{} denotes tracking loss ($<20\%$ tracked).}
\label{tab:slam}
\begin{tabular}{llccccccc}
\toprule
Scene & Method & Modality & Dust (AOD) & ATE RMSE (m) & RPE (m) & Drift (\%) & Tracked (\%) & Maps / Resets \\
\midrule""")
    slam_csv_rows = []
    for idx_m, m in enumerate(MAP_ORDER):
        sm = slam['maps'][m]
        rows_def = [
            ('ORB-SLAM3 Mono', 'RGB (Sim3)', '0.05', sm['orb_mono_clean']),
            ('ORB-SLAM3 Mono', 'RGB (Sim3)', '1.00', sm['orb_mono_dust']),
            ('ORB-SLAM3 RGB-D', 'RGB-D (SE3)', '0.05', sm['orb_rgbd_clean']),
            ('ORB-SLAM3 RGB-D', 'RGB-D (SE3)', '1.00', sm['orb_rgbd_dust']),
            ('Wheel + Gyro Odom', 'Enc.+IMU', 'N/A', sm['odom']),
            ('KISS-ICP', '3D LiDAR', 'N/A', sm['kiss_icp']),
            ('FAST-LIO2 (Live ROS 2)', 'LiDAR+IMU', 'N/A', sm['fast_lio2']),
        ]
        for j, (meth, mod, aod, r) in enumerate(rows_def):
            if r is None:
                continue
            scene_cell = f"\\multirow{{{len(rows_def)}}}{{*}}{{{MAP_NAMES[m]}}}" if j == 0 else ""
            trk = f"{r['tracked_pct']:.1f}\\%" if 'tracked_pct' in r else "100.0\\%"
            mr = f"{r['maps']} / {r['resets']}" if 'maps' in r else "--"
            ate_s = fmt(r.get('ate_rmse_m'), 3)
            rpe_s = fmt(r.get('rpe_trans_m'), 3)
            dr_s = fmt(r.get('drift_pct'), 2, '\\%')
            if meth.startswith('FAST-LIO2') and r.get('ate_rmse_m') is not None:
                ate_s = f"\\textbf{{{ate_s}}}"
            tex.append(f"{scene_cell} & {meth} & {mod} & {aod} & {ate_s} & {rpe_s} & {dr_s} & {trk} & {mr} \\\\")
            slam_csv_rows.append(dict(
                scene=m, method=meth, modality=mod, aod=aod,
                ate_rmse_m=r.get('ate_rmse_m'), ate_max_m=r.get('ate_max_m'),
                rpe_trans_m=r.get('rpe_trans_m'), drift_pct=r.get('drift_pct'),
                tracked_pct=r.get('tracked_pct', 100.0), maps=r.get('maps'), resets=r.get('resets'),
            ))
        if idx_m < len(MAP_ORDER) - 1:
            tex.append(r"\midrule")
    tex.append(r"""\bottomrule
\end{tabular}
\end{table*}
""")

    # ---------------- TABLE III: VPR Benchmark (MarsLab Table VI + SolarLab WRR) ----------------
    tex.append(r"""\begin{table*}[t]
\centering
\caption{Visual Place Recognition Benchmark Across All Three Maps (2\,m Radius Recall@$N$ and SolarLab Wrong-Row Rate WRR\,\% on Corridor Queries vs.\ Uniform Corridor Chance).}
\label{tab:vpr}
\begin{tabular}{llcccccccc}
\toprule
\multirow{2}{*}{Scene (Chance WRR)} & \multirow{2}{*}{Method} & \multicolumn{4}{c}{Protocol 1: Day (12h) $\rightarrow$ Low-Sun (17h)} & \multicolumn{4}{c}{Protocol 2: Clean (AOD 0.05) $\rightarrow$ Dusty (1.00)} \\
\cmidrule(lr){3-6} \cmidrule(lr){7-10}
 & & R@1 (\%) & R@5 (\%) & R@10 (\%) & WRR (\%) $\downarrow$ & R@1 (\%) & R@5 (\%) & R@10 (\%) & WRR (\%) $\downarrow$ \\
\midrule""")
    vpr_csv_rows = []
    for idx_m, m in enumerate(MAP_ORDER):
        ch = vpr['results'][m]['day_lowsun']['netvlad']['wrr_chance_uniform_pct']
        for j, (mk, mlbl) in enumerate([('netvlad', 'NetVLAD'), ('mixvpr', 'MixVPR'), ('boq', 'BoQ'), ('thumb', 'Thumbnail')]):
            p1 = vpr['results'][m]['day_lowsun'][mk]
            p2 = vpr['results'][m]['clean_dust'][mk]
            sc_cell = f"\\multirow{{4}}{{*}}{{{MAP_NAMES[m]} ({ch:.0f}\\%)}}" if j == 0 else ""
            tex.append(
                f"{sc_cell} & {mlbl} & {p1['recall_at_1']:.1f} & {p1['recall_at_5']:.1f} & {p1['recall_at_10']:.1f} & {p1['wrr_pct']:.1f} & "
                f"{p2['recall_at_1']:.1f} & {p2['recall_at_5']:.1f} & {p2['recall_at_10']:.1f} & {p2['wrr_pct']:.1f} \\\\"
            )
            vpr_csv_rows.append(dict(
                scene=m, method=mlbl, chance_wrr_pct=ch,
                p1_r1=p1['recall_at_1'], p1_r5=p1['recall_at_5'], p1_r10=p1['recall_at_10'], p1_wrr=p1['wrr_pct'],
                p2_r1=p2['recall_at_1'], p2_r5=p2['recall_at_5'], p2_r10=p2['recall_at_10'], p2_wrr=p2['wrr_pct'],
            ))
        if idx_m < len(MAP_ORDER) - 1:
            tex.append(r"\midrule")
    tex.append(r"""\bottomrule
\end{tabular}
\end{table*}
""")

    # ---------------- TABLE IV: Weather, Dust Settling & Diurnal PV Summary ----------------
    tex.append(r"""\begin{table*}[t]
\centering
\caption{Optical-to-Electrical Weather Attenuation, Dust Pulse Deposition, Mass Conservation, and 24-Hour Clean Yield Across All Three SolarLab Maps.}
\label{tab:weather}
\begin{tabular}{lrrrrrrrr}
\toprule
Scene & Installed (kWp) & Noon DC (kW) & AOD 1.0 (\% DC) & Cloud 100\% (\% DC) & Daily DC (kWh) & Spec.\ Yield (kWh/kWp) & Retained Dust (g) & Wash Recov. \\
\midrule""")
    for m in MAP_ORDER:
        wm = wx['maps'][m]
        a1 = next(x for x in wm['aod_sweep'] if x['aod'] == 1.0)['rel_pct']
        c1 = next(x for x in wm['cloud_sweep'] if x['cloud_pct'] == 100)['rel_pct']
        sy = wm['daily_clean_dc_kwh'] / wm['installed_kwp']
        dp = wm['dust_pulse_summary']
        wash_s = '100.0\\%' if dp['full_wash_restored'] else 'Partial'
        tex.append(
            f"{MAP_NAMES[m]} & {wm['installed_kwp']:.1f} & {wm['noon_clean_dc_kw']:.2f} & "
            f"{a1:.1f}\\% & {c1:.1f}\\% & {wm['daily_clean_dc_kwh']:.1f} & {sy:.2f} & "
            f"{dp['retained_g']:.2f} & {wash_s} \\\\"
        )
    tex.append(r"""\bottomrule
\end{tabular}
\end{table*}
""")

    # ---------------- TABLE V: Cell-Resolved Bypass-Diode Mismatch & 7-Day Wash ROI ----------------
    tex.append(r"""\begin{table*}[t]
\centering
\caption{Cell-Resolved CEC Single-Diode + Bypass-Diode String Physics (12 Modules, 4.8\,kWp STC) at Matched Area-Mean Optical Transmission ($\mathrm{SR} \in \{0.90, 0.75\}$): Electrical DC Loss, Mismatch Multiplier, Active Bypass Diodes (of 36), and 7-Day Wash AC Gain (Meter-Side Rover Wash Cost $= 0.060$\,kWh/string).}
\label{tab:bypass}
\begin{tabular}{lllcccccc}
\toprule
Site & Topology & Dust Pattern & Optical SR & DC Loss (\%) & Mismatch Mult. & Bypass Active & 7-Day AC Gain (kWh) & Payback (days) \\
\midrule""")
    bypass_csv_rows = []
    pat_lbl = {'uniform_dust': 'Uniform', 'substring_patch': 'One-Substring', 'edge_deposit': 'Lower-Edge'}
    for idx_s, site in enumerate(MAP_ORDER):
        w7_map = {(r['site'], r['topology'], r['pattern'], r['optical_sr']): r for r in el['wash_gain_7d']}
        rows_s = [r for r in el['noon_mismatch'] if r['site'] == site and r['pattern'] != 'clean' and r['optical_sr'] == 0.75]
        for j, r in enumerate(rows_s):
            w7 = w7_map[(r['site'], r['topology'], r['pattern'], r['optical_sr'])]
            s_cell = f"\\multirow{{{len(rows_s)}}}{{*}}{{{MAP_NAMES[site]}}}" if j == 0 else ""
            tex.append(
                f"{s_cell} & \\texttt{{{r['topology']}}} & {pat_lbl[r['pattern']]} & {r['optical_sr']:.2f} & "
                f"{r['dc_loss_pct']:.1f}\\% & {r['mismatch_multiplier']:.2f}$\\times$ & "
                f"{r['bypass_active']}/{r['bypass_total']} & {w7['gain_7d_ac_kwh']:.1f} & {w7['payback_days']:.3f} \\\\"
            )
            bypass_csv_rows.append(dict(
                site=site, topology=r['topology'], pattern=r['pattern'], optical_sr=r['optical_sr'],
                dc_loss_pct=r['dc_loss_pct'], mismatch_multiplier=r['mismatch_multiplier'],
                bypass_active=r['bypass_active'], gain_7d_ac_kwh=w7['gain_7d_ac_kwh'], payback_days=w7['payback_days'],
            ))
        if idx_s < len(MAP_ORDER) - 1:
            tex.append(r"\midrule")
    tex.append(r"""\bottomrule
\end{tabular}
\end{table*}
""")

    tex_path = out_dir / 'tables.tex'
    tex_path.write_text('\n'.join(tex))

    # Also export clean summary CSVs
    csv_dir = out_dir / 'csv'
    csv_dir.mkdir(exist_ok=True)
    for fname, rows in [
        ('slam_benchmark.csv', slam_csv_rows),
        ('vpr_benchmark.csv', vpr_csv_rows),
        ('bypass_mismatch_sr75.csv', bypass_csv_rows),
        ('bypass_mismatch_all.csv', el['noon_mismatch']),
        ('seasonal_roi.csv', [{k: v for k, v in r.items() if k != 'seasons'} for r in el['seasonal_roi']]),
        ('europe_24_rows.csv', wx['maps']['europe']['per_row']),
    ]:
        if not rows:
            continue
        with (csv_dir / fname).open('w', newline='') as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)

    print('TABLES_GENERATED', tex_path, flush=True)


if __name__ == '__main__':
    generate(Path(sys.argv[1]), Path(sys.argv[2]))
