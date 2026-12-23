# Contributing to SolarLab

Thank you for your interest in contributing to **SolarLab**. Contributions that improve simulator accuracy, reproducibility, ROS 2 tooling, WebGL Studio usability, or documentation are welcome.

By participating in this project, you agree to abide by our [Code of Conduct](CODE_OF_CONDUCT.md).

## Before You Start

- Read the [README](README.md) and the [Researcher Guides](docs/github/README.md) (also available at [solarlab.aymnmohd.me/docs](https://solarlab.aymnmohd.me/docs)).
- Check [Status & Limits](docs/github/status-and-limits.md) to see what is implemented, experimental, or requires local Isaac Sim / ROS 2 assets.
- For larger changes, open an issue first to discuss the design and scope.

## Development Setup

### CPU Energy Simulator (macOS / Linux, Python 3.12)

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest -q test_sim.py
```

### Standalone Studio (Node 20–24)

```bash
cd studio
npm ci
npm test
npm run build
```

### Isaac Sim 5.1 & ROS 2 Humble (Linux RTX GPU)

Keep the CPU Python 3.12 environment, Isaac Sim's bundled Python, and `/opt/ros/humble` isolated. See [docs/github/setup.md](docs/github/setup.md) for workstation prerequisites and lock-file guards (`.local/gpu.lock`).

## Guidelines & Conventions

1. **Preserve determinism & reproducibility:**
   - Default simulator runs use deterministic seeds (`seed 100` in examples). Seeds `0–4` are reserved/held-out and rejected by the Studio engine.
   - Scripts writing output folders should continue to refuse overwriting existing directories (`exist_ok=False` / `wx`).
2. **Do not commit private assets or large binaries:**
   - Heavy USD stages, 4K PBR textures, generated datasets (`data/`, `runs/`, `results/`), model weights, and `.local/` environments belong outside Git and remain ignored by `.gitignore`.
3. **Keep synthetic claims honest:**
   - All simulator outputs are synthetic and uncalibrated. Clearly state simulation assumptions, seeds, and commands when adding benchmarks or figures.
4. **Licensing:**
   - Core SolarLab contributions are accepted under the [MIT License](LICENSE).
   - Changes to `v6/orb.cc` (the ORB-SLAM3 adapter) remain under [GPL-3.0-or-later](v6/COPYING).
   - If you reference or add third-party models, textures, or libraries, document their author and licence in [maps/CREDITS.md](maps/CREDITS.md) and [docs/licences.md](docs/licences.md).

## Pull Request Process

1. Fork the repository and create a focused branch from `main`.
2. Run the relevant test suites (`pytest -q test_sim.py`, `cd studio && npm test`, and `node --check` for modified `.mjs` files).
3. Update documentation in `docs/github/` or `README.md` if CLI flags, schemas, or ROS 2 topics change.
4. Fill out the pull request template with what changed, how it was tested, and whether any GPU/Isaac Sim steps were skipped.
