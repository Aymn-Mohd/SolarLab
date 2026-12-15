"""Generate publication-ready 300 DPI PNG + vector PDF figures for the SolarLab benchmark paper.

Figures:
  fig01_scene_sweeps            (MarsLab Fig. 5 & 6: Illumination & Dust/Haze sweeps on all 3 maps)
  fig02_gt_trajectories         (MarsLab Fig. 10: Shared multi-corridor GT trajectories)
  fig03_slam_trajectories       (MarsLab Fig. 8: 3 maps x 6 SLAM/dust columns, estimated vs GT over LiDAR map)
  fig04_3d_maps_visual_vs_lidar (MarsLab Fig. 9: Reconstructed 3D maps, Visual RGB-D vs Live FAST-LIO2)
  fig05_vpr_benchmark           (MarsLab Table VI + Fig. 11: Recall@1 & WRR charts + qualitative pairs)
  fig06_weather_dust_diurnal    (Optical-to-electrical AOD/cloud, settling/rain wash, 24h & 24-row Europe, Agrisolar crops)
  fig07_bypass_mismatch_roi     (Cell-resolved CEC P-V curves, mismatch multiplier, 7-day wash gain, seasonal ROI)

Usage:
  PYTHONPATH=. .local/v8/bin/python maps/paper_figures.py runs/paper docs/paper/figures
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec
from matplotlib.patches import Rectangle
import numpy as np
from PIL import Image

# Clean IEEE-ready matplotlib styling
plt.rcParams.update({
    'font.family': 'DejaVu Sans',
    'font.size': 8.5,
    'axes.titlesize': 9.5,
    'axes.titleweight': 'bold',
    'axes.labelsize': 8.5,
    'xtick.labelsize': 7.5,
    'ytick.labelsize': 7.5,
    'legend.fontsize': 7.5,
    'axes.spines.top': False,
    'axes.spines.right': False,
    'axes.grid': True,
    'grid.alpha': 0.25,
    'grid.linewidth': 0.5,
    'figure.dpi': 150,
    'savefig.dpi': 300,
    'pdf.fonttype': 42,
    'ps.fonttype': 42,
})

MAP_ORDER = ['sand', 'agri', 'europe']
MAP_TITLES = {
    'sand': 'Sand (Dubai)',
    'agri': 'Agrisolar (Lake Constance)',
    'europe': 'Europe (Freiburg)',
}
MAP_TITLES_2L = {
    'sand': 'Sand\n(Dubai)',
    'agri': 'Agrisolar\n(Lake Constance)',
    'europe': 'Europe\n(Freiburg)',
}
MAP_COLORS = {
    'sand': '#D55E00',
    'agri': '#009E73',
    'europe': '#0072B2',
}
METHOD_COLORS = {
    'netvlad': '#0072B2',
    'mixvpr': '#009E73',
    'boq': '#D55E00',
    'thumb': '#7F7F7F',
}
METHOD_LABELS = {
    'netvlad': 'NetVLAD',
    'mixvpr': 'MixVPR',
    'boq': 'BoQ',
    'thumb': 'Thumbnail',
}


def save_fig(fig, out_dir: Path, stem: str):
    out_dir.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_dir / f'{stem}.png', dpi=300, bbox_inches='tight', facecolor='white')
    fig.savefig(out_dir / f'{stem}.pdf', bbox_inches='tight', facecolor='white')
    plt.close(fig)
    print(f'SAVED {stem}.png + .pdf', flush=True)


def fig01_scene_sweeps(paper_dir: Path, fig_dir: Path):
    sweeps_root = paper_dir / 'sweeps'
    if not all((sweeps_root / m / 'sweeps.json').exists() for m in MAP_ORDER):
        print('SKIP fig01_scene_sweeps (missing sweep outputs)')
        return
    fig = plt.figure(figsize=(14.5, 4.8))
    gs = gridspec.GridSpec(3, 9, width_ratios=[1, 1, 1, 1, 1, 0.16, 1, 1, 1], wspace=0.04, hspace=0.08)
    illum_cols = [(7, '07:00'), (10, '10:00'), (12, '12:00'), (15, '15:00'), (17, '17:00')]
    dust_cols = [('clean_0.05', 'Clean\n(AOD 0.05)'), ('moderate_0.45', 'Moderate\n(AOD 0.45)'), ('heavy_1.00', 'Heavy\n(AOD 1.00)')]

    for r, m in enumerate(MAP_ORDER):
        d = sweeps_root / m
        for c, (hr, lbl) in enumerate(illum_cols):
            ax = fig.add_subplot(gs[r, c])
            img = np.asarray(Image.open(d / f'illum_h{hr:02d}.png'))
            ax.imshow(img)
            ax.set_xticks([]); ax.set_yticks([])
            for sp in ax.spines.values():
                sp.set_visible(True); sp.set_linewidth(0.5); sp.set_color('#CCCCCC')
            if r == 0:
                ax.set_title(lbl, fontsize=8.5, pad=4)
            if c == 0:
                ax.set_ylabel(MAP_TITLES_2L[m], fontsize=8.5, fontweight='bold', labelpad=6)
        for j, (tag, lbl) in enumerate(dust_cols):
            ax = fig.add_subplot(gs[r, 6 + j])
            img = np.asarray(Image.open(d / f'dust_{tag}.png'))
            ax.imshow(img)
            ax.set_xticks([]); ax.set_yticks([])
            for sp in ax.spines.values():
                sp.set_visible(True); sp.set_linewidth(0.5); sp.set_color('#CCCCCC')
            if r == 0:
                ax.set_title(lbl, fontsize=8.5, pad=4)

    fig.text(0.32, 0.99, '(a) Controlled Solar Illumination Sweep (AOD = 0.05, Clean)', ha='center', va='bottom', fontsize=10, fontweight='bold')
    fig.text(0.79, 0.99, '(b) Dust & Aerial Haze Sweep (12:00 Local)', ha='center', va='bottom', fontsize=10, fontweight='bold')
    save_fig(fig, fig_dir, 'fig01_scene_sweeps')


def fig02_gt_trajectories(paper_dir: Path, fig_dir: Path):
    res_dir = paper_dir / 'results'
    if not all((res_dir / f'{m}_trajs.npz').exists() for m in MAP_ORDER):
        print('SKIP fig02_gt_trajectories (missing trajs)')
        return
    bench = json.loads((res_dir / 'slam_benchmark.json').read_text())
    fig, axes = plt.subplots(1, 3, figsize=(12.2, 3.8))
    palette = ['#0072B2', '#D55E00', '#009E73', '#CC79A7', '#E69F00']
    for ax, m in zip(axes, MAP_ORDER):
        tr = np.load(res_dir / f'{m}_trajs.npz')
        xy = tr['gt_world_xy']
        corr = tr['corridors']
        # Plot full path lightly
        ax.plot(xy[:, 0], xy[:, 1], color='#BBBBBB', lw=1.2, ls='--', label='Headland', zorder=1)
        for cid in sorted(set(int(c) for c in corr if c >= 0)):
            mask = corr == cid
            # Break non-contiguous segments
            idx = np.flatnonzero(mask)
            splits = np.where(np.diff(idx) > 2)[0] + 1
            for k, seg in enumerate(np.split(idx, splits)):
                ax.plot(xy[seg, 0], xy[seg, 1], color=palette[cid % len(palette)], lw=2.2,
                        label=f'Corridor {cid}' if k == 0 else None, zorder=2)
        ax.scatter(xy[0, 0], xy[0, 1], s=75, marker='*', color='#111111', zorder=4, label='Start')
        ax.scatter(xy[-1, 0], xy[-1, 1], s=40, marker='s', color='#D55E00', edgecolor='k', zorder=4, label='End')
        L = bench['maps'][m]['route_length_m']
        n_c = len([c for c in set(int(c) for c in corr) if c >= 0])
        ax.set_title(f"{MAP_TITLES[m]}\nLength = {L:.1f} m  |  {n_c} corridors")
        ax.set_xlabel('East X (m)')
        ax.set_ylabel('North Y (m)')
        ax.set_aspect('equal', adjustable='datalim')
        ax.legend(loc='best', fontsize=6.5, framealpha=0.88, ncol=2)
    fig.tight_layout()
    save_fig(fig, fig_dir, 'fig02_gt_trajectories')


def fig03_slam_trajectories(paper_dir: Path, fig_dir: Path):
    res_dir = paper_dir / 'results'
    slam_root = paper_dir / 'slam'
    if not (res_dir / 'slam_benchmark.json').exists():
        print('SKIP fig03_slam_trajectories')
        return
    bench = json.loads((res_dir / 'slam_benchmark.json').read_text())
    cols = [
        ('orb_mono_clean', 'ORB-SLAM3 Mono\n(AOD 0.05)'),
        ('orb_mono_dust', 'ORB-SLAM3 Mono\n(AOD 1.00)'),
        ('orb_rgbd_clean', 'ORB-SLAM3 RGB-D\n(AOD 0.05)'),
        ('orb_rgbd_dust', 'ORB-SLAM3 RGB-D\n(AOD 1.00)'),
        ('kiss_icp', 'KISS-ICP\n(3D LiDAR)'),
        ('fast_lio2', 'FAST-LIO2\n(Live ROS 2)'),
    ]
    fig, axes = plt.subplots(3, 6, figsize=(15.5, 7.6))
    for r, m in enumerate(MAP_ORDER):
        tr = np.load(res_dir / f'{m}_trajs.npz')
        ref_xyz = tr['ref_xyz']
        lio_map = tr['lio_map_xyz']
        # Subsample background map for crisp fast rendering
        bg = lio_map[::max(1, len(lio_map) // 18000)] if len(lio_map) else np.empty((0, 3))
        m_info = bench['maps'][m]

        for c, (key, title) in enumerate(cols):
            ax = axes[r, c]
            entry = m_info.get(key)
            if r == 0:
                ax.set_title(title, fontsize=8.5, pad=5)
            if c == 0:
                ax.set_ylabel(f"{MAP_TITLES[m]}\n({m_info['route_length_m']:.0f} m)", fontsize=8.5, fontweight='bold')

            lost = (entry is None) or (entry.get('status') not in ('ok', 'partial')) or (entry.get('ate_rmse_m') is None)
            if lost:
                ax.set_facecolor('#E8E8EC')
                ax.text(0.5, 0.52, '✗', ha='center', va='center', fontsize=24, color='#B22222', transform=ax.transAxes)
                tr_pct = entry.get('tracked_pct', 0.0) if entry else 0.0
                ax.text(0.5, 0.30, f'Tracking Lost\n({tr_pct:.1f}% tracked)', ha='center', va='center', fontsize=7.5, color='#333333', transform=ax.transAxes)
                ax.set_xticks([]); ax.set_yticks([])
                for sp in ax.spines.values():
                    sp.set_visible(True); sp.set_color('#BBBBBB')
                continue

            if key in ('kiss_icp', 'fast_lio2'):
                gt_xy = ref_xyz[:, :2]
                est_xy = tr['kiss_xyz'][:, :2] if key == 'kiss_icp' else tr['lio_xyz'][:, :2]
                pad = 10.0 if m != 'europe' else 14.0
                xmin, xmax = min(gt_xy[:, 0].min(), est_xy[:, 0].min()) - pad, max(gt_xy[:, 0].max(), est_xy[:, 0].max()) + pad
                ymin, ymax = min(gt_xy[:, 1].min(), est_xy[:, 1].min()) - pad, max(gt_xy[:, 1].max(), est_xy[:, 1].max()) + pad
                if len(bg):
                    in_box = (bg[:, 0] >= xmin) & (bg[:, 0] <= xmax) & (bg[:, 1] >= ymin) & (bg[:, 1] <= ymax)
                    bg_c = bg[in_box]
                    if len(bg_c):
                        ax.scatter(bg_c[:, 0], bg_c[:, 1], c=bg_c[:, 2], cmap='viridis', s=0.45, alpha=0.35, rasterized=True)
                ax.set_xlim(xmin, xmax); ax.set_ylim(ymin, ymax)
            else:
                sub = 'clean' if key.endswith('clean') else 'dust'
                mode = 'mono' if 'mono' in key else 'rgbd'
                al = np.load(slam_root / f'{m}_{sub}' / 'nav' / f'orb_{mode}' / 'aligned.npz')
                gt_xy = al['gt_xyz'][:, :2]
                est_xy = al['aligned_xyz'][:, :2]
                # Light background grid
                ax.set_facecolor('#FAFAFA')

            ax.plot(gt_xy[:, 0], gt_xy[:, 1], color='#111111', lw=1.4, label='GT', zorder=2)
            ax.plot(est_xy[:, 0], est_xy[:, 1], color='#D62728', lw=1.1, alpha=0.9, label='Est.', zorder=3)
            ax.set_aspect('equal', adjustable='datalim')
            ax.set_xticks([]); ax.set_yticks([])
            for sp in ax.spines.values():
                sp.set_visible(True); sp.set_color('#CCCCCC')

            ate = entry['ate_rmse_m']
            extra = f"\n{entry['tracked_pct']:.0f}% trk" if 'tracked_pct' in entry else f"\n{entry['drift_pct']:.2f}% drift"
            badge_bg = '#E8F5E9' if ate < 0.5 else ('#FFF8E1' if ate < 2.0 else '#FFEBEE')
            ax.text(0.04, 0.96, f'ATE: {ate:.2f} m{extra}', transform=ax.transAxes,
                    va='top', ha='left', fontsize=6.8, fontweight='bold',
                    bbox=dict(boxstyle='round,pad=0.22', facecolor=badge_bg, edgecolor='#999999', lw=0.5, alpha=0.92))

    # Shared legend at bottom
    handles = [
        plt.Line2D([0], [0], color='#111111', lw=1.8, label='Ground Truth (TUM)'),
        plt.Line2D([0], [0], color='#D62728', lw=1.6, label='Estimated Trajectory (Umeyama aligned)'),
    ]
    fig.legend(handles=handles, loc='lower center', ncol=2, frameon=True, bbox_to_anchor=(0.5, -0.01), fontsize=8.5)
    fig.tight_layout(rect=[0, 0.03, 1, 1])
    save_fig(fig, fig_dir, 'fig03_slam_trajectories')


def fig04_3d_maps_visual_vs_lidar(paper_dir: Path, fig_dir: Path):
    res_dir = paper_dir / 'results'
    if not all((res_dir / f'{m}_trajs.npz').exists() for m in MAP_ORDER):
        print('SKIP fig04_3d_maps_visual_vs_lidar')
        return
    fig = plt.figure(figsize=(13.5, 7.2))
    for c, m in enumerate(MAP_ORDER):
        tr = np.load(res_dir / f'{m}_trajs.npz')
        lio_pts = tr['lio_map_xyz']
        rgbd_path = res_dir / f'{m}_rgbd_map.npz'
        vis_pts = np.load(rgbd_path)['xyz'] if rgbd_path.exists() else np.empty((0, 3))

        for r, (pts, row_lbl) in enumerate([
            (vis_pts, 'Visual SLAM\n(ORB-SLAM3 RGB-D)'),
            (lio_pts, 'LiDAR SLAM\n(Live FAST-LIO2)'),
        ]):
            ax = fig.add_subplot(2, 3, r * 3 + c + 1, projection='3d')
            if len(pts) > 0:
                if r == 1:
                    # Crop LiDAR map tightly around the solar park trajectory so rows & posts are crisp
                    ref_xyz = tr['ref_xyz']
                    pad = 14.0 if m != 'europe' else 22.0
                    keep = (
                        (pts[:, 0] >= ref_xyz[:, 0].min() - pad) & (pts[:, 0] <= ref_xyz[:, 0].max() + pad) &
                        (pts[:, 1] >= ref_xyz[:, 1].min() - pad) & (pts[:, 1] <= ref_xyz[:, 1].max() + pad)
                    )
                    pts_show = pts[keep] if keep.sum() > 1000 else pts
                else:
                    pts_show = pts
                sub = pts_show[::max(1, len(pts_show) // 40000)]
                zmin, zmax = np.percentile(sub[:, 2], [2, 98])
                ax.scatter(sub[:, 0], sub[:, 1], sub[:, 2], c=np.clip(sub[:, 2], zmin, zmax),
                           cmap='turbo', s=0.55, alpha=0.80, rasterized=True)
                ax.set_zlim(zmin - 0.4, max(zmax + 1.2, zmin + 5.0))
                ax.text2D(0.03, 0.93, f'{len(pts):,} pts', transform=ax.transAxes, fontsize=7.5,
                          bbox=dict(boxstyle='round,pad=0.2', facecolor='white', alpha=0.88, edgecolor='#CCCCCC'))
            else:
                ax.text2D(0.5, 0.5, 'No reconstructed map\n(Tracking Lost)', transform=ax.transAxes,
                          ha='center', va='center', fontsize=8.5, color='#B22222')
            ax.view_init(elev=36, azim=-58)
            ax.set_xticks([]); ax.set_yticks([]); ax.set_zticks([])
            ax.xaxis.pane.fill = False; ax.yaxis.pane.fill = False; ax.zaxis.pane.fill = False
            if r == 0:
                ax.set_title(MAP_TITLES[m], fontsize=10, pad=2)
            if c == 0:
                ax.text2D(-0.14, 0.5, row_lbl, transform=ax.transAxes, rotation=90,
                          ha='center', va='center', fontsize=9, fontweight='bold')
    fig.tight_layout()
    save_fig(fig, fig_dir, 'fig04_3d_maps_visual_vs_lidar')


def fig05_vpr_benchmark(paper_dir: Path, fig_dir: Path):
    vpr_path = paper_dir / 'results' / 'vpr_benchmark.json'
    if not vpr_path.exists():
        print('SKIP fig05_vpr_benchmark')
        return
    vpr = json.loads(vpr_path.read_text())
    methods = ['netvlad', 'mixvpr', 'boq', 'thumb']

    # Part A: Quantitative Recall@1 and WRR bar chart (saved as fig05a_vpr_metrics)
    fig, axes = plt.subplots(2, 2, figsize=(12.2, 6.4), sharex=True)
    protos = [('day_lowsun', 'Protocol 1: Day (12h) → Low-Sun (17h)'),
              ('clean_dust', 'Protocol 2: Clean (AOD 0.05) → Dusty (AOD 1.00)')]
    x = np.arange(len(MAP_ORDER))
    w = 0.19

    for col, (pk, ptitle) in enumerate(protos):
        ax_r = axes[0, col]
        ax_w = axes[1, col]
        for i, meth in enumerate(methods):
            r1s = [vpr['results'][m][pk][meth]['recall_at_1'] for m in MAP_ORDER]
            wrrs = [vpr['results'][m][pk][meth]['wrr_pct'] for m in MAP_ORDER]
            off = (i - 1.5) * w
            b1 = ax_r.bar(x + off, r1s, width=w * 0.92, color=METHOD_COLORS[meth], label=METHOD_LABELS[meth])
            b2 = ax_w.bar(x + off, wrrs, width=w * 0.92, color=METHOD_COLORS[meth], label=METHOD_LABELS[meth])
            for rect, val in zip(b1, r1s):
                ax_r.text(rect.get_x() + rect.get_width() / 2, val + 1.5, f'{val:.0f}', ha='center', va='bottom', fontsize=6.5)
            for rect, val in zip(b2, wrrs):
                ax_w.text(rect.get_x() + rect.get_width() / 2, val + 1.2, f'{val:.0f}', ha='center', va='bottom', fontsize=6.5)

        # Plot uniform corridor chance WRR baseline per map
        for xi, m in enumerate(MAP_ORDER):
            ch = vpr['results'][m][pk]['netvlad']['wrr_chance_uniform_pct']
            ax_w.plot([xi - 0.40, xi + 0.40], [ch, ch], color='#222222', ls='--', lw=1.2,
                      label='Uniform Corridor Chance' if (xi == 0 and col == 0) else None)

        ax_r.set_title(ptitle)
        ax_r.set_ylim(0, 118)
        ax_w.set_ylim(0, 102)
        ax_w.set_xticks(x)
        ax_w.set_xticklabels([MAP_TITLES[m] for m in MAP_ORDER])
        if col == 0:
            ax_r.set_ylabel('Recall@1 (2 m radius, %)')
            ax_w.set_ylabel('Wrong-Row Rate (WRR, % ↓)')

    handles_m = [Rectangle((0, 0), 1, 1, facecolor=METHOD_COLORS[meth], label=METHOD_LABELS[meth]) for meth in methods]
    handles_m.append(plt.Line2D([0], [0], color='#222222', ls='--', lw=1.4, label='Uniform Corridor Chance WRR'))
    fig.legend(handles=handles_m, loc='upper center', ncol=5, frameon=True, bbox_to_anchor=(0.5, 1.03), fontsize=8.5)
    fig.tight_layout(rect=[0, 0, 1, 0.96])
    save_fig(fig, fig_dir, 'fig05_vpr_metrics')

    # Part B: Qualitative Query vs Top-1 Retrieved strip (MarsLab Fig. 11) for Clean -> Dusty
    fig2, axes2 = plt.subplots(3, 5, figsize=(13.5, 6.2))
    col_titles = ['Query (Clean, 12:00)', 'NetVLAD Top-1', 'MixVPR Top-1', 'BoQ Top-1', 'Thumbnail Top-1']
    for r, m in enumerate(MAP_ORDER):
        pairs = vpr['qualitative_pairs'][m]['clean_dust']
        pair = pairs[0]
        ax0 = axes2[r, 0]
        ax0.imshow(np.asarray(Image.open(pair['query_path'])))
        ax0.set_xticks([]); ax0.set_yticks([])
        ax0.set_ylabel(f"{MAP_TITLES[m]}\nCorridor {pair['query_corridor']}", fontsize=8.5, fontweight='bold')
        if r == 0:
            ax0.set_title(col_titles[0], fontsize=8.8)
        for sp in ax0.spines.values():
            sp.set_visible(True); sp.set_color('#333333'); sp.set_linewidth(1.5)

        for c, meth in enumerate(methods):
            ax = axes2[r, c + 1]
            rec = pair['retrieved'][meth]
            ax.imshow(np.asarray(Image.open(rec['db_path'])))
            ax.set_xticks([]); ax.set_yticks([])
            if r == 0:
                ax.set_title(col_titles[c + 1], fontsize=8.8)
            ok = rec['correct_2m']
            color = '#1B8A5A' if ok else '#C62828'
            for sp in ax.spines.values():
                sp.set_visible(True); sp.set_color(color); sp.set_linewidth(2.5)
            tag = f"{'✓' if ok else '✗'} {rec['err_m']:.1f}m | C{rec['db_corridor']}"
            ax.text(0.03, 0.05, tag, transform=ax.transAxes, fontsize=7.2, fontweight='bold', color='white',
                    bbox=dict(boxstyle='round,pad=0.18', facecolor=color, alpha=0.88, edgecolor='none'))
    fig2.tight_layout()
    save_fig(fig2, fig_dir, 'fig06_vpr_qualitative')


def fig07_weather_dust_diurnal(paper_dir: Path, fig_dir: Path):
    wpath = paper_dir / 'energy' / 'weather_soiling.json'
    if not wpath.exists():
        print('SKIP fig07_weather_dust_diurnal')
        return
    w = json.loads(wpath.read_text())

    fig = plt.figure(figsize=(13.6, 11.4))
    gs = gridspec.GridSpec(3, 2, wspace=0.25, hspace=0.36)

    # (a) AOD & Cloud sweeps (normalized DC %)
    ax = fig.add_subplot(gs[0, 0])
    for m in MAP_ORDER:
        aods = [r['aod'] for r in w['maps'][m]['aod_sweep']]
        rel_a = [r['rel_pct'] for r in w['maps'][m]['aod_sweep']]
        clouds = [r['cloud_pct'] / 100.0 for r in w['maps'][m]['cloud_sweep']]
        rel_c = [r['rel_pct'] for r in w['maps'][m]['cloud_sweep']]
        ax.plot(aods, rel_a, '-o', ms=3.5, lw=1.8, color=MAP_COLORS[m], label=f"{MAP_TITLES[m]} (AOD)")
        ax.plot(clouds, rel_c, '--s', ms=3.0, lw=1.3, color=MAP_COLORS[m], alpha=0.75, label=f"{MAP_TITLES[m]} (Cloud)")
    ax.set_title('(a) Atmospheric Optical Depth & Cloud Attenuation')
    ax.set_xlabel('Aerosol Optical Depth (AOD)  /  Cloud Fraction (0–1)')
    ax.set_ylabel('Relative Noon DC Output (% of Clear Sky)')
    ax.set_ylim(0, 108)
    ax.legend(fontsize=6.8, ncol=2, loc='lower left', framealpha=0.92)

    # (b) Dust settling kinetics (4096 parcels emitted 0-6 s, full settling through 30 s)
    ax = fig.add_subplot(gs[0, 1])
    kin = w['maps']['sand']['dust_kinetics']
    t_s = [k['seconds'] for k in kin]
    ax.plot(t_s, [k['air_g'] for k in kin], color='#E69F00', lw=2.0, label='Airborne dust (g)')
    ax.plot(t_s, [k['retained_g'] for k in kin], color='#D55E00', lw=2.2, label='Retained on panels (g)')
    ax.plot(t_s, [k['ground_g'] for k in kin], color='#8B4513', lw=1.6, ls='--', label='Ground fallout (g)')
    ax.set_title('(b) Dust Pulse & Settling Kinetics (4,096 Parcels, Sand)')
    ax.set_xlabel('Elapsed Time (s)')
    ax.set_ylabel('Cumulative / Airborne Dust Mass (g)')
    ax.legend(loc='center right', fontsize=7.5, framealpha=0.92)

    # (c) Rainfall wash recovery curves (5, 15, 30 mm/h)
    ax = fig.add_subplot(gs[1, 0])
    rain_colors = {'5': '#56B4E9', '15': '#0072B2', '30': '#003F5C'}
    for r_str, col in rain_colors.items():
        rw = w['maps']['sand']['rain_wash'][r_str]
        ax.plot([p['minutes'] for p in rw], [p['recovered_pct'] for p in rw], '-o', ms=3.0, lw=2.0, color=col,
                label=f'Rain {r_str} mm/h (Sand)')
    ax.axhline(100.0, color='#009E73', ls='--', lw=1.4, label='Mechanical Wash (100.0% recovery)')
    ax.set_title('(c) Rainfall Wash Recovery vs. Mechanical Cleaning')
    ax.set_xlabel('Continuous Rainfall Duration (min)')
    ax.set_ylabel('DC Power Loss Recovered (%)')
    ax.set_ylim(0, 110)
    ax.legend(loc='lower right', fontsize=7.4, framealpha=0.92)

    # (d) 24-hour diurnal normalized specific DC power across all 3 maps
    ax = fig.add_subplot(gs[1, 1])
    for m in MAP_ORDER:
        kwp = w['maps'][m]['installed_kwp']
        hrs = [d['hour'] for d in w['maps'][m]['diurnal']]
        spec = [d['dc_kw'] / kwp for d in w['maps'][m]['diurnal']]
        ax.plot(hrs, spec, '-o', ms=3.2, lw=2.0, color=MAP_COLORS[m],
                label=f"{MAP_TITLES[m]} ({w['maps'][m]['daily_clean_dc_kwh']/kwp:.2f} kWh/kWp)")
    ax.set_title('(d) 24-Hour Diurnal Specific DC Generation (Clean)')
    ax.set_xlabel('Local Solar Hour')
    ax.set_ylabel('Specific DC Power (kW / kWp)')
    ax.set_xticks(range(0, 25, 3))
    ax.set_ylim(0, 1.08)
    ax.legend(loc='upper left', fontsize=7.4, framealpha=0.92)

    # (e) All 24 Europe rows daily DC energy
    ax = fig.add_subplot(gs[2, 0])
    eu_rows = w['maps']['europe']['per_row']
    rnums = [r['row_number'] for r in eu_rows]
    rdc = [r['daily_dc_kwh'] for r in eu_rows]
    ax.bar(rnums, rdc, color='#0072B2', width=0.76, alpha=0.9, label='Daily Row DC Energy (kWh)')
    ax.set_title('(e) Europe 24-Row Daily DC Energy (10,824 Modules, 2.44 MWp)')
    ax.set_xlabel('Physical Row Number (1–24)')
    ax.set_ylabel('Daily Clean DC Energy (kWh/row)')
    ax.set_xticks(range(1, 25, 2))
    ax.set_ylim(0, max(rdc) * 1.18)
    ax.legend(loc='upper left', fontsize=7.4, framealpha=0.92)

    # (f) Agrisolar 4 crop stages & crop-plane daily light transmission (adapts dynamically to crop keys)
    ax = fig.add_subplot(gs[2, 1])
    stages = ['seedling', 'mid', 'mature', 'harvested']
    sample_crops = w['agrisolar_crop_stages']['mature']['crops']
    crop_palette = {
        'bean': ('Beans (under PV)', '#009E73'),
        'lettuce': ('Lettuce (under PV)', '#009E73'),
        'maize': ('Maize (south gap)', '#E69F00'),
        'wheat': ('Wheat / Veg (gap)', '#CC79A7'),
        'vine': ('Vine (north gap)', '#CC79A7'),
    }
    crops = [(ck, *crop_palette.get(ck, (ck.capitalize(), '#0072B2'))) for ck in sample_crops.keys()]
    open_kwh = next(iter(sample_crops.values()))['open_wh_m2'] / 1000.0
    x = np.arange(len(stages))
    bw = 0.24
    for i, (ck, clbl, ccol) in enumerate(crops):
        vals = [100.0 * w['agrisolar_crop_stages'][st]['crops'][ck]['mean_fraction'] for st in stages]
        bars = ax.bar(x + (i - (len(crops) - 1) / 2.0) * bw, vals, width=bw * 0.9, color=ccol, label=clbl)
        for rect, v in zip(bars, vals):
            ax.text(rect.get_x() + rect.get_width() / 2, v + 1.4, f'{v:.1f}%', ha='center', va='bottom', fontsize=6.6)
    ax.axhline(100.0, color='#444444', ls='--', lw=1.0, label=f'Open Sky ({open_kwh:.2f} kWh/m²/day)')
    ax.set_title('(f) Agrisolar v2 Crop-Plane Daily Light Across 4 Phenology Stages')
    ax.set_xticks(x)
    ax.set_xticklabels([s.capitalize() for s in stages])
    ax.set_ylabel('Mean Daily Ground Light (% of Open Sky)')
    ax.set_ylim(0, 130)
    ax.legend(loc='upper right', fontsize=7.0, ncol=2, framealpha=0.92)

    save_fig(fig, fig_dir, 'fig07_weather_dust_diurnal')


def fig08_bypass_mismatch_roi(paper_dir: Path, fig_dir: Path):
    epath = paper_dir / 'energy' / 'electrical_bypass_study.json'
    if not epath.exists():
        print('SKIP fig08_bypass_mismatch_roi')
        return
    e = json.loads(epath.read_text())

    fig = plt.figure(figsize=(13.2, 8.6))
    gs = gridspec.GridSpec(2, 2, wspace=0.25, hspace=0.34)

    # (a) Noon String P-V curves (Dubai, SR=0.75, full72 vs half144)
    ax = fig.add_subplot(gs[0, 0])
    pat_styles = [
        ('clean', 'Clean (SR 1.00)', '#111111'),
        ('uniform_dust', 'Uniform (SR 0.75)', '#0072B2'),
        ('substring_patch', '1-Substring (SR 0.75)', '#E69F00'),
        ('edge_deposit', 'Lower-Edge (SR 0.75)', '#D55E00'),
    ]
    for pat, lbl, col in pat_styles:
        k72 = 'sand_full72_clean' if pat == 'clean' else f'sand_full72_{pat}_sr75'
        k144 = 'sand_half144_clean' if pat == 'clean' else f'sand_half144_{pat}_sr75'
        c72 = e['iv_curves'][k72]
        c144 = e['iv_curves'][k144]
        ax.plot(c72['V'], np.array(c72['P']) / 1000.0, '-', lw=1.9, color=col, label=f'{lbl} (full72)')
        if pat == 'edge_deposit':
            ax.plot(c144['V'], np.array(c144['P']) / 1000.0, '--', lw=2.0, color='#009E73', label='Lower-Edge (half144)')
    ax.set_title('(a) Cell-Resolved String P–V Curves (Dubai Noon, 12 Modules)')
    ax.set_xlabel('String Voltage V (V)')
    ax.set_ylabel('String DC Power (kW)')
    ax.set_xlim(0, 560)
    ax.legend(loc='upper left', fontsize=6.8, framealpha=0.92)

    # (b) Optical-vs-Electrical Mismatch Multiplier (Dubai SR=0.90 & 0.75, full72 vs half144)
    ax = fig.add_subplot(gs[0, 1])
    rows_sand = [r for r in e['noon_mismatch'] if r['site'] == 'sand' and r['pattern'] != 'clean']
    pats = ['uniform_dust', 'substring_patch', 'edge_deposit']
    pat_lbls = ['Uniform\nDust', 'One-Substring\nPatch', 'Lower-Edge\nDeposit']
    configs = [
        ('full72', 0.90, 'full72 (SR 0.90)', '#56B4E9'),
        ('full72', 0.75, 'full72 (SR 0.75)', '#D55E00'),
        ('half144', 0.90, 'half144 (SR 0.90)', '#009E73'),
        ('half144', 0.75, 'half144 (SR 0.75)', '#0072B2'),
    ]
    x = np.arange(len(pats))
    bw = 0.19
    for i, (topo, sr, lbl, col) in enumerate(configs):
        vals = [next(r['mismatch_multiplier'] for r in rows_sand if r['topology'] == topo and r['optical_sr'] == sr and r['pattern'] == p) for p in pats]
        bars = ax.bar(x + (i - 1.5) * bw, vals, width=bw * 0.9, color=col, label=lbl)
        for rect, v in zip(bars, vals):
            ax.text(rect.get_x() + rect.get_width() / 2, v + 0.04, f'{v:.2f}×', ha='center', va='bottom', fontsize=6.5, fontweight='bold')
    ax.axhline(1.0, color='#333333', ls='--', lw=1.0, label='1.0× Linear Optical Assumption')
    ax.set_title('(b) Electrical-to-Optical Loss Mismatch Multiplier')
    ax.set_xticks(x); ax.set_xticklabels(pat_lbls)
    ax.set_ylabel('Mismatch Multiplier (DC Loss / Optical Loss)')
    ax.set_ylim(0, 6.2)
    ax.legend(loc='upper left', fontsize=6.8, ncol=2, framealpha=0.92)

    # (c) 7-day Wash Energy Gain (kWh/string) at SR=0.75 across all 3 sites
    ax = fig.add_subplot(gs[1, 0])
    w7 = [r for r in e['wash_gain_7d'] if r['optical_sr'] == 0.75]
    x = np.arange(len(MAP_ORDER))
    bar_specs = [
        ('full72', 'uniform_dust', 'Uniform (full72)', '#0072B2'),
        ('full72', 'substring_patch', '1-Substring (full72)', '#E69F00'),
        ('full72', 'edge_deposit', 'Lower-Edge (full72)', '#D55E00'),
        ('half144', 'edge_deposit', 'Lower-Edge (half144)', '#009E73'),
    ]
    for i, (topo, pat, lbl, col) in enumerate(bar_specs):
        vals = [next(r['gain_7d_ac_kwh'] for r in w7 if r['site'] == m and r['topology'] == topo and r['pattern'] == pat) for m in MAP_ORDER]
        bars = ax.bar(x + (i - 1.5) * bw, vals, width=bw * 0.9, color=col, label=lbl)
        for rect, v in zip(bars, vals):
            ax.text(rect.get_x() + rect.get_width() / 2, v + 1.5, f'{v:.0f}', ha='center', va='bottom', fontsize=6.5)
    ax.set_title('(c) 7-Day AC Energy Recovered per String Wash (SR = 0.75)')
    ax.set_xticks(x); ax.set_xticklabels([MAP_TITLES[m] for m in MAP_ORDER])
    ax.set_ylabel('7-Day AC Gain (kWh / string)\n[Wash cost = 0.060 kWh]')
    ax.set_ylim(0, 165)
    ax.legend(loc='upper left', fontsize=6.8, ncol=2, framealpha=0.92)

    # (d) Annual Net Energy Recovery by Season (Biweekly vs 30-day Uncleaned, full72 Lower-Edge vs Uniform)
    ax = fig.add_subplot(gs[1, 1])
    seasons = ['winter', 'spring', 'summer', 'autumn']
    s_colors = {'winter': '#56B4E9', 'spring': '#009E73', 'summer': '#E69F00', 'autumn': '#D55E00'}
    groups = []
    for m in MAP_ORDER:
        for pat, plbl in [('uniform_dust', 'Unif.'), ('edge_deposit', 'Edge')]:
            rec = next(r for r in e['seasonal_roi'] if r['site'] == m and r['topology'] == 'full72' and r['pattern'] == pat)
            groups.append((f"{m.capitalize()}\n{plbl}", rec))
    gx = np.arange(len(groups))
    bottoms = np.zeros(len(groups))
    for sn in seasons:
        vals = np.array([g[1]['seasons'][sn]['net_kwh'] for g in groups])
        ax.bar(gx, vals, bottom=bottoms, width=0.58, color=s_colors[sn], label=sn.capitalize())
        bottoms += vals
    for xi, (lbl, rec) in enumerate(groups):
        ax.text(xi, bottoms[xi] + 8, f"{rec['annual_net_kwh']:.0f} kWh\n({rec['annual_roi_ratio']:.0f}×)",
                ha='center', va='bottom', fontsize=6.5, fontweight='bold')
    ax.set_title('(d) Clear-Sky Seasonal Net AC Recovery (Solstice/Equinox, full72)')
    ax.set_xticks(gx); ax.set_xticklabels([g[0] for g in groups])
    ax.set_ylabel('Annualized Clear-Sky Net AC (kWh / string / yr)')
    ax.set_ylim(0, max(bottoms) * 1.32)
    ax.legend(loc='upper left', ncol=2, fontsize=7.0, framealpha=0.92)

    save_fig(fig, fig_dir, 'fig08_bypass_mismatch_roi')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('paper_dir', type=Path)
    ap.add_argument('fig_dir', type=Path)
    ap.add_argument('--only', nargs='*', default=None)
    args = ap.parse_args()

    fns = {
        'fig01': fig01_scene_sweeps,
        'fig02': fig02_gt_trajectories,
        'fig03': fig03_slam_trajectories,
        'fig04': fig04_3d_maps_visual_vs_lidar,
        'fig05': fig05_vpr_benchmark,
        'fig07': fig07_weather_dust_diurnal,
        'fig08': fig08_bypass_mismatch_roi,
    }
    todo = args.only or list(fns.keys())
    for k in todo:
        fns[k](args.paper_dir, args.fig_dir)


if __name__ == '__main__':
    main()
