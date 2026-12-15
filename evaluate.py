from sim import *
import subprocess, sys, tempfile, copy


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def reproduce():
    with tempfile.TemporaryDirectory() as temp:
        hashes = []
        for i in range(2):
            folder = Path(temp) / str(i)
            subprocess.run(
                [sys.executable, "sim.py", "--out", str(folder)],
                check=True,
                stdout=subprocess.DEVNULL,
            )
            p = folder / "100"
            hashes.append(
                [sha(p / x) for x in ["daily.parquet", "hourly.parquet"]]
                + [json.loads((p / "run_card.json").read_text())["layout_hash"]]
            )
        return dict(passed=hashes[0] == hashes[1], hashes=hashes)


def main():
    g = np.linspace(1, 1200, 1200)
    t = np.linspace(10, 80, len(g))
    ref = pv.pvsystem.pvwatts_dc(g, t, 570, -0.0029)
    a = float(abs(dc(g, t, 1, 570, -0.0029) - ref).max())
    b = float(abs(dc(g, t, 0.8, 570, -0.0029) / ref - 0.8).max())
    gates = {
        "G-A1": dict(passed=max(a, b) <= 1e-9, clean_w=a, ratio_error=b),
        "G-A2": reproduce(),
    }
    path = Path("results")
    path.mkdir(exist_ok=True)

    def batch(c, seeds, save=False):
        return np.concatenate(
            [
                run(c, i, Path("data/energy") / str(i) if save else None)[1]
                for i in seeds
            ]
        )

    train = batch(DEFAULT, range(200, 220), True)
    band = float(np.quantile(abs(train), 0.95, method="higher"))
    for tag, seeds in [("dev", range(100, 105)), ("validation", range(300, 304))]:
        gates[tag] = metrics(batch(DEFAULT, seeds, True), band)
    cases = []
    for n in (6, 40, 100):
        c = copy.deepcopy(DEFAULT)
        c["farm"]["rows"] = n
        res, e = run(c, 100, band=band)
        cases.append(res)
        gates[str(n) + " rows"] = dict(
            res["metrics"],
            mission_ok=res["mission"]["fit"]
            and res["mission"]["battery_frac_used"] <= 1,
        )
    c = copy.deepcopy(DEFAULT)
    c["soiling"]["farm_dust_events"] = [dict(day=45, rows=[1, 2, 4], add_loss=0.08)]
    gates["dust validation"] = metrics(batch(c, range(300, 304)), band)
    cases.append(run(c, 100, band=band)[0])
    report = dict(
        gates=gates,
        band_pp=100 * band,
        train_samples=len(train),
        test="reserved",
        gpu="pending",
    )
    print(json.dumps(report, indent=2))
    (path / "checks.json").write_text(json.dumps(report, indent=2))
    with (path / "history.jsonl").open("a") as fp:
        fp.write(json.dumps(dict(report, engine=sha(Path("sim.py")))) + "\n")
    (path / "cases.json").write_text(json.dumps(cases))
    (path / "MANIFEST.txt").write_text(
        "\n".join(
            sha(f) + "  " + str(f)
            for f in sorted(Path("data/energy").glob("*/*.parquet"))
        )
    )
    if not all(g["passed"] and g.get("mission_ok", True) for g in gates.values()):
        sys.exit(1)


if __name__ == "__main__":
    main()
