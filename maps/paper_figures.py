"""Generate publication-ready vector PDF + 300 DPI PNG figures strictly from results/v09/ (Section 6).

Follows docs/WRITING_PLAYBOOK.md section 8 and Section 5.6:
  - Vector PDF + PNG, serif font 7 to 8 pt, colorblind-safe Okabe-Ito palette.
  - Paper labels (not code names), no em/en dashes in titles, no "adapted from MarsLab" captions.
  - Energy ROI figure explicitly labelled "energy-only bound, excludes water, labour and capital" with no ratios > 100x.
  - Agrisolar crop-plane light panel explicitly labelled DESCRIPTIVE.
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

plt.rcParams.update({
    "font.family": "DejaVu Serif",
    "font.size": 8.0,
    "axes.titlesize": 8.5,
    "axes.labelsize": 8.0,
    "xtick.labelsize": 7.5,
    "ytick.labelsize": 7.5,
    "legend.fontsize": 7.0,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "grid.alpha": 0.25,
    "grid.linewidth": 0.5,
    "savefig.dpi": 300,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})

MAP_ORDER = ("europe", "sand", "agri")
MAP_LABELS = {"europe": "Europe (Freiburg)", "sand": "Sand (Dubai)", "agri": "Agrisolar (Lake Constance)"}
COLORS = {"europe": "#0072B2", "sand": "#D55E00", "agri": "#009E73"}
METH_COLORS = {"netvlad": "#0072B2", "mixvpr": "#009E73", "boq": "#D55E00", "thumb": "#7F7F7F"}
METH_LABELS = {"netvlad": "NetVLAD", "mixvpr": "MixVPR", "boq": "BoQ", "thumb": "Thumbnail"}


def save_fig(fig: plt.Figure, out_dir: Path, stem: str) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_dir / f"{stem}.pdf", bbox_inches="tight", facecolor="white")
    fig.savefig(out_dir / f"{stem}.png", dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"SAVED_FIG {stem}.pdf + .png", flush=True)


def fig_slam_repeats(v09_dir: Path, fig_dir: Path, seeds: set[int] | None) -> None:
    rows = [r for r in csv.DictReader((v09_dir / "slam_runs.csv").open()) if (seeds is None or int(r["seed"]) in seeds)]
    fig, axes = plt.subplots(1, 3, figsize=(11.0, 3.4), sharey=False)
    methods = [
        ("fast_lio2", "0.05", "FAST-LIO2\nAOD 0.05", "#0072B2"),
        ("fast_lio2", "0.45", "FAST-LIO2\nAOD 0.45", "#56B4E9"),
        ("fast_lio2", "1.00", "FAST-LIO2\nAOD 1.00", "#009E73"),
        ("kiss_icp", "0.05", "KISS-ICP\nAOD 0.05", "#E69F00"),
        ("kiss_icp", "1.00", "KISS-ICP\nAOD 1.00", "#D55E00"),
        ("orb_rgbd", "0.05", "ORB RGB-D\nAOD 0.05", "#CC79A7"),
        ("orb_rgbd", "1.00", "ORB RGB-D\nAOD 1.00", "#882255"),
        ("wheel_gyro", "0.05", "Wheel+Gyro\n200 Hz", "#666666"),
    ]
    for ax, sc in zip(axes, MAP_ORDER):
        xs, meds, los, his, cols, lbls = [], [], [], [], [], []
        for idx, (m, aod, lbl, col) in enumerate(methods):
            vals = [float(r["ate_m"]) for r in rows if r["scene"] == sc and r["method"] == m and f"{float(r['aod']):.2f}" == aod and r["ate_m"] not in ("", "None", None)]
            if not vals:
                continue
            arr = np.asarray(vals)
            med = float(np.median(arr))
            xs.append(idx)
            meds.append(med)
            los.append(med - float(arr.min()))
            his.append(float(arr.max()) - med)
            cols.append(col)
            lbls.append(lbl)
        ax.bar(xs, meds, color=cols, alpha=0.85, width=0.68)
        ax.errorbar(xs, meds, yerr=[los, his], fmt="none", ecolor="#111111", elinewidth=1.0, capsize=2.5)
        ax.set_yscale("log")
        ax.set_xticks(xs)
        ax.set_xticklabels(lbls, rotation=40, ha="right", fontsize=6.5)
        ax.set_title(MAP_LABELS[sc])
        if sc == MAP_ORDER[0]:
            ax.set_ylabel("Umeyama ATE RMSE (m, log scale)")
    fig.suptitle("SLAM Median ATE and Repeat Range Across Methods and Dust Levels (MAIN)", fontsize=9.0)
    fig.tight_layout()
    save_fig(fig, fig_dir, "fig01_slam_ate_repeats")


def fig_vpr_protocols(v09_dir: Path, fig_dir: Path, seeds: set[int] | None) -> None:
    rows = [r for r in csv.DictReader((v09_dir / "vpr_runs.csv").open()) if (seeds is None or int(r["seed"]) in seeds)]
    protos = [
        ("day_lowsun", "Protocol 1: Day to Low-Sun"),
        ("clean_dust", "Protocol 2: Clean to Dust"),
        ("rev_lat05", "Protocol 3: Reverse + 0.5 m Offset"),
    ]
    fig, axes = plt.subplots(2, 3, figsize=(11.5, 5.4), sharex=True)
    x = np.arange(len(MAP_ORDER))
    bw = 0.19
    for col, (pk, ptitle) in enumerate(protos):
        ax_r = axes[0, col]
        ax_w = axes[1, col]
        for i, meth in enumerate(("netvlad", "mixvpr", "boq", "thumb")):
            r1s, wrrs = [], []
            for sc in MAP_ORDER:
                grp = [r for r in rows if r["scene"] == sc and r["protocol"] == pk and r["method"] == meth]
                r1s.append(float(np.median([float(g["r1"]) for g in grp])) if grp else 0.0)
                wrrs.append(float(np.median([float(g["wrr_pct"]) for g in grp])) if grp else 0.0)
            off = (i - 1.5) * bw
            ax_r.bar(x + off, r1s, width=bw * 0.9, color=METH_COLORS[meth], label=METH_LABELS[meth])
            ax_w.bar(x + off, wrrs, width=bw * 0.9, color=METH_COLORS[meth], label=METH_LABELS[meth])
        for xi, sc in enumerate(MAP_ORDER):
            grp = [r for r in rows if r["scene"] == sc and r["protocol"] == pk]
            if grp:
                ch = float(grp[0]["wrr_chance_emp_pct"])
                ax_w.plot([xi - 0.4, xi + 0.4], [ch, ch], color="#111111", ls="--", lw=1.1, label="Empirical chance" if (xi == 0 and col == 0) else None)
        ax_r.set_title(ptitle)
        ax_r.set_ylim(0, 112)
        ax_w.set_ylim(0, 102)
        ax_w.set_xticks(x)
        ax_w.set_xticklabels([MAP_LABELS[m].split(" ")[0] for m in MAP_ORDER])
        if col == 0:
            ax_r.set_ylabel("Recall@1 at 2 m (%)")
            ax_w.set_ylabel("Wrong-Row Rate (%)")
    handles, labels = axes[1, 0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=5, bbox_to_anchor=(0.5, 1.03), frameon=True)
    fig.tight_layout(rect=[0, 0, 1, 0.96])
    save_fig(fig, fig_dir, "fig02_vpr_protocols")


def fig_energy_tmy_and_bypass(v09_dir: Path, fig_dir: Path) -> None:
    el = json.loads((v09_dir / "energy" / "electrical_bypass_study.json").read_text())
    ann = list(csv.DictReader((v09_dir / "energy_annual.csv").open()))
    wx = json.loads((v09_dir / "energy" / "weather_soiling.json").read_text())

    fig, axes = plt.subplots(2, 2, figsize=(10.8, 7.0))

    # (a) Noon P-V curves on Sand (SR 0.75)
    ax = axes[0, 0]
    for key, lbl, col, ls in [
        ("sand_full72_clean", "Clean (full72)", "#111111", "-"),
        ("sand_full72_uniform_dust_sr75", "Uniform SR 0.75 (full72)", "#0072B2", "-"),
        ("sand_full72_edge_deposit_sr75", "Lower-edge SR 0.75 (full72)", "#D55E00", "-"),
        ("sand_half144_edge_deposit_sr75", "Lower-edge SR 0.75 (half144)", "#009E73", "--"),
    ]:
        c = el["iv_curves"][key]
        ax.plot(c["V"], np.array(c["P"]) / 1000.0, ls=ls, lw=1.7, color=col, label=lbl)
    ax.set_title("(a) String P-V Curves (Dubai Equinox Noon, 12 Modules)")
    ax.set_xlabel("String Voltage (V)")
    ax.set_ylabel("String DC Power (kW)")
    ax.legend(loc="upper left")

    # (b) H5 SR=0.90 DC loss across sites: full72 uniform vs full72 edge vs half144 edge
    ax = axes[0, 1]
    x = np.arange(len(MAP_ORDER))
    bw = 0.24
    specs = [
        ("full72", "uniform_dust", "Uniform (full72)", "#0072B2"),
        ("full72", "edge_deposit", "Lower-edge (full72)", "#D55E00"),
        ("half144", "edge_deposit", "Lower-edge (half144)", "#009E73"),
    ]
    for i, (topo, pat, lbl, col) in enumerate(specs):
        vals = [
            next(r["dc_loss_pct"] for r in el["noon_mismatch"] if r["site"] == sc and r["topology"] == topo and r["pattern"] == pat and abs(float(r["optical_sr"]) - 0.90) < 1e-6)
            for sc in MAP_ORDER
        ]
        bars = ax.bar(x + (i - 1) * bw, vals, width=bw * 0.9, color=col, label=lbl)
        for rect, v in zip(bars, vals):
            ax.text(rect.get_x() + rect.get_width() / 2, v + 1.0, f"{v:.1f}%", ha="center", va="bottom", fontsize=6.5)
    ax.set_title("(b) Noon DC Loss at SR 0.90 (MAIN, H5)")
    ax.set_xticks(x)
    ax.set_xticklabels([MAP_LABELS[m].split(" ")[0] for m in MAP_ORDER])
    ax.set_ylabel("DC Power Loss (%)")
    ax.set_ylim(0, 66)
    ax.legend(loc="upper right")

    # (c) Annual PVGIS TMY recoverable AC energy (monotone in soiling rate; energy-only bound)
    ax = axes[1, 0]
    for i, (topo, pat, lbl, col) in enumerate(specs):
        vals = [
            next(float(r["annual_recovered_ac_kwh"]) for r in ann if r["site"] == sc and r["topology"] == topo and r["pattern"] == pat)
            for sc in MAP_ORDER
        ]
        ax.bar(x + (i - 1) * bw, vals, width=bw * 0.9, color=col, label=lbl)
    ax.set_title("(c) Annual PVGIS TMY Recovered AC (Energy-Only Bound)")
    ax.set_xticks(x)
    ax.set_xticklabels(["Europe\n(0.18 %/d)", "Sand\n(0.45 %/d)", "Agrisolar\n(0.22 %/d)"])
    ax.set_ylabel("Recovered AC Energy (kWh/string/yr)")
    ax.legend(loc="upper left")

    # (d) Unified equinox diurnal specific DC yield (B1 verified)
    ax = axes[1, 1]
    for sc in MAP_ORDER:
        wm = wx["maps"][sc]
        hrs = [d["hour"] for d in wm["diurnal"]]
        spec = [d["dc_kw"] / wm["installed_kwp"] for d in wm["diurnal"]]
        ax.plot(hrs, spec, "-o", ms=2.8, lw=1.6, color=COLORS[sc], label=f"{MAP_LABELS[sc]} ({wm['specific_yield_kwh_kwp']:.2f} kWh/kWp)")
    ax.set_title("(d) Equinox 2027-03-20 Diurnal Specific DC Yield (B1 Fixed)")
    ax.set_xlabel("Local Solar Hour")
    ax.set_ylabel("Specific DC Power (kW/kWp)")
    ax.set_xticks(range(0, 25, 3))
    ax.legend(loc="upper left")

    fig.tight_layout()
    save_fig(fig, fig_dir, "fig03_energy_tmy_bypass")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--v09-dir", type=Path, default=Path("results/v09"))
    ap.add_argument("--fig-dir", type=Path, default=Path("results/bundle/figures"))
    ap.add_argument("--seeds", nargs="*", type=int, default=None)
    args = ap.parse_args()
    seed_set = set(args.seeds) if args.seeds else None
    fig_slam_repeats(args.v09_dir, args.fig_dir, seed_set)
    fig_vpr_protocols(args.v09_dir, args.fig_dir, seed_set)
    fig_energy_tmy_and_bypass(args.v09_dir, args.fig_dir)


if __name__ == "__main__":
    main()
