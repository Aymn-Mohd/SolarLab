#!/usr/bin/env python3
"""Summarise every physical row of one maps/days.mjs export. Standard library only.

Usage:
    python3 docs/github/examples/rows_example.py DAY_DIR [--hour 12]

DAY_DIR is a folder written by `node maps/days.mjs INPUTS OUT`, for example
OUT/europe. The folder must contain rows.csv, row-energy.csv and panels-HH.csv.

Conventions (see ../maps-and-studio.md):
  row_number  physical row, 1-based (Europe: 1..24)
  row         zero-based key used by the data, row = row_number - 1
  panel_id    module ID r{row:03}_p{index:04}, e.g. r000_p0000 is physical row 1

The script checks every row for 24 hourly records, a row key that matches
row_number, and a module count equal to the panels-HH.csv count, then prints
one line per physical row. It writes nothing.
"""
import argparse
import csv
import sys
from collections import defaultdict
from pathlib import Path


def read(path):
    with open(path, newline="", encoding="utf8") as f:
        return list(csv.DictReader(f))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("day", type=Path, help="folder written by maps/days.mjs")
    ap.add_argument("--hour", type=int, default=12, choices=range(24), help="local hour to sample")
    a = ap.parse_args()

    rows = read(a.day / "rows.csv")
    energy = {int(r["row_number"]): r for r in read(a.day / "row-energy.csv")}
    panels = read(a.day / f"panels-{a.hour:02d}.csv")

    hourly = defaultdict(dict)  # row_number -> hour -> rows.csv record
    for r in rows:
        hourly[int(r["row_number"])][int(r["hour"])] = r
    for n, by_hour in hourly.items():
        assert len(by_hour) == 24, f"row {n}: {len(by_hour)} hourly records, expected 24"
        assert all(int(r["row"]) == n - 1 for r in by_hour.values()), f"row {n}: key is not row_number - 1"

    modules = defaultdict(int)
    first = {}
    for p in panels:  # panels-HH.csv holds every module at this hour, in catalogue order
        n = int(p["row_number"])
        assert int(p["row"]) == n - 1, f"{p['panel_id']}: key is not row_number - 1"
        modules[n] += 1
        first.setdefault(n, p)

    print(f"{a.day} hour={a.hour:02d} physical_rows={len(hourly)} modules={sum(modules.values())}")
    print(f"{'row':>3} {'key':>3} {'modules':>7} {'first_panel':>12} {'row_dc_w':>10} {'sr':>7} {'row_ac_w':>10} {'dc_kwh':>9} {'ac_kwh':>9}")
    for n in sorted(hourly):
        r = hourly[n][a.hour]
        assert modules[n] == int(r["modules"]), f"row {n}: {modules[n]} panels in file, {r['modules']} in rows.csv"
        e = energy[n]
        sr = f"{float(r['sr']):.4f}" if r["sr"] else "-"  # blank at zero clean power (night)
        print(
            f"{n:>3} {n - 1:>3} {int(r['modules']):>7} {first[n]['panel_id']:>12} "
            f"{float(r['dc_w']):>10.1f} {sr:>7} {float(r['ac_w']):>10.1f} "
            f"{float(e['dc_kwh']):>9.3f} {float(e['ac_kwh']):>9.3f}"
        )
    print("PASS: 24 hourly records per row, keys match row_number - 1, module counts match")
    return 0


if __name__ == "__main__":
    sys.exit(main())
