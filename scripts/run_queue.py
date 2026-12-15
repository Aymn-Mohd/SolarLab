"""Resumable job queue runner for SolarLab v0.9 (docs/RESEARCH_PLAYBOOK.md section 7).

Reads configs/queue/NN_*.yaml in sorted name order, executes each job sequentially,
writes results/queue_state.json, results/logs/queue.log, and results/window_skips.csv.
Exit codes: 0 = done, 75 = paused at window/usage-hold, other = failed (continue non-dependent jobs).
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import yaml


def now_iso() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def log_msg(log_path: Path, msg: str) -> None:
    line = f"[{now_iso()}] {msg}"
    print(line, flush=True)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a") as f:
        f.write(line + "\n")


def load_state(path: Path) -> dict[str, Any]:
    if path.exists():
        return json.loads(path.read_text())
    return {"jobs": {}}


def save_state(path: Path, state: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2))
    tmp.replace(path)


def record_skip(skip_csv: Path, job_name: str, reason: str) -> None:
    skip_csv.parent.mkdir(parents=True, exist_ok=True)
    write_hdr = not skip_csv.exists()
    with skip_csv.open("a", newline="") as f:
        w = csv.writer(f)
        if write_hdr:
            w.writerow(["timestamp", "job", "reason"])
        w.writerow([now_iso(), job_name, reason])


def parse_hhmm(hhmm: str) -> dt.datetime:
    h, m = map(int, hhmm.split(":"))
    now = dt.datetime.now().astimezone()
    target = now.replace(hour=h, minute=m, second=0, microsecond=0)
    if target < now - dt.timedelta(hours=12):
        target += dt.timedelta(days=1)
    return target


def run_queue(
    queue_dir: Path,
    state_path: Path,
    log_path: Path,
    skip_csv: Path,
    window_end: dt.datetime | None,
    cutoff_hhmm: str | None,
) -> int:
    state = load_state(state_path)
    cutoff_dt = parse_hhmm(cutoff_hhmm) if cutoff_hhmm else None
    log_msg(log_path, f"QUEUE_START dir={queue_dir} window_end={window_end} cutoff={cutoff_hhmm}")

    while True:
        if Path("runs/usage-hold/PAUSED").exists():
            log_msg(log_path, "QUEUE_PAUSED runs/usage-hold/PAUSED detected (rc=75)")
            return 75

        files = sorted(queue_dir.glob("*.yaml"))
        next_job: dict[str, Any] | None = None
        for jf in files:
            spec = yaml.safe_load(jf.read_text())
            name = str(spec["name"])
            st = state["jobs"].get(name, {}).get("status")
            if st in ("done", "failed"):
                continue
            deps = spec.get("depends_on", []) or []
            if any(state["jobs"].get(d, {}).get("status") == "failed" for d in deps):
                state["jobs"][name] = {"status": "failed", "rc": -1, "reason": "dependency_failed", "ended": now_iso()}
                save_state(state_path, state)
                log_msg(log_path, f"SKIP_DEP_FAILED {name}")
                continue
            if any(state["jobs"].get(d, {}).get("status") != "done" for d in deps):
                continue
            next_job = spec
            break

        if next_job is None:
            log_msg(log_path, "QUEUE_IDLE all eligible jobs complete")
            return 0

        name = str(next_job["name"])
        kind = str(next_job.get("kind", "cpu"))
        est_h = float(next_job.get("est_hours", 0.1))
        cmd = str(next_job["cmd"])
        now = dt.datetime.now().astimezone()

        if window_end is not None and now >= window_end:
            record_skip(skip_csv, name, f"past_window_end_{window_end.isoformat()}")
            log_msg(log_path, f"WINDOW_END reached before {name} (rc=75)")
            return 75
        if cutoff_dt is not None and kind in ("train", "eval") and now >= cutoff_dt:
            record_skip(skip_csv, name, f"past_cutoff_{cutoff_hhmm}")
            log_msg(log_path, f"CUTOFF {cutoff_hhmm} reached before {kind} job {name} (rc=75)")
            return 75

        t0 = time.monotonic()
        state["jobs"][name] = {"status": "running", "kind": kind, "est_hours": est_h, "started": now_iso()}
        save_state(state_path, state)
        log_msg(log_path, f"JOB_START {name} kind={kind} est_h={est_h:.2f}")

        job_log = log_path.parent / f"{name}.log"
        with job_log.open("a") as jf_out:
            proc = subprocess.run(["bash", "-lc", cmd], stdout=jf_out, stderr=subprocess.STDOUT)
        wall_h = round((time.monotonic() - t0) / 3600.0, 4)
        rc = int(proc.returncode)

        if rc == 0:
            state["jobs"][name].update({"status": "done", "rc": 0, "ended": now_iso(), "wall_hours": wall_h})
            log_msg(log_path, f"JOB_DONE {name} rc=0 wall_h={wall_h:.4f}")
        elif rc == 75:
            state["jobs"][name].update({"status": "paused", "rc": 75, "ended": now_iso(), "wall_hours": wall_h})
            save_state(state_path, state)
            log_msg(log_path, f"JOB_PAUSED {name} rc=75 wall_h={wall_h:.4f}")
            return 75
        else:
            state["jobs"][name].update({"status": "failed", "rc": rc, "ended": now_iso(), "wall_hours": wall_h})
            log_msg(log_path, f"JOB_FAILED {name} rc={rc} wall_h={wall_h:.4f} (see {job_log})")
        save_state(state_path, state)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--queue-dir", type=Path, default=Path("configs/queue"))
    ap.add_argument("--state", type=Path, default=Path("results/queue_state.json"))
    ap.add_argument("--log", type=Path, default=Path("results/logs/queue.log"))
    ap.add_argument("--skips", type=Path, default=Path("results/window_skips.csv"))
    ap.add_argument("--window-end", type=str, default=os.environ.get("SOLARLAB_WINDOW_END"))
    ap.add_argument("--cutoff", type=str, default=None, help="HH:MM local cutoff for train/eval jobs (OVERNIGHT mode)")
    args = ap.parse_args()
    win = dt.datetime.fromisoformat(args.window_end) if args.window_end else None
    rc = run_queue(args.queue_dir, args.state, args.log, args.skips, win, args.cutoff)
    sys.exit(rc)


if __name__ == "__main__":
    main()
