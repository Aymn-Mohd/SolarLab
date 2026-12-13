# Dubai viewer · dev 100

Open releases/dubai/SolarLab.html offline. Keep the frames folder beside the smaller external/SolarLab.html. The root Agrisolar simulator and releases/full/replay.html are preserved.

From the ZBOX project root, reuse the existing frozen seed 100 source snapshots, labels and hourly Parquet. The original v1 freeze includes the previous generator and renderer. Use commit 31d9f48 and the original artifacts to reproduce that historical study. Do not rewrite its hashes.

For a new isolated QA environment and sky cache, if needed:

```bash
export PATH="$HOME/.local/bin:$PATH"
uv venv --python 3.12 .local/viewqa
uv pip install --python .local/viewqa/bin/python numpy==2.5.5 OpenEXR==3.5.5 playwright==1.66.0
PLAYWRIGHT_BROWSERS_PATH="$PWD/.local/browsers" .local/viewqa/bin/playwright install chromium --only-shell
bash assets/fetch.sh
.local/viewqa/bin/python assets/sky.py
```

For a fresh render check the GPU is idle, then launch one detached worker. Preview mode uses data/dubai-preview, production uses data/dubai. A rerun replaces the working render in that directory. The packaged viewer is independent. Use a fresh job name for each launch.

```bash
nvidia-smi
bash v3/launch dubai-next bash tools/dubai.sh
tail -f runs/v3/dubai-next.log
```

After runs/v3/dubai-next.exit reads 0, build and test both formats with `bash tools/build_dubai.sh`. For HTML-only generation from the existing captures:

```bash
.cpu/bin/python tools/replay.py
.cpu/bin/python tools/replay.py --external-frames
```

Choose another destination with --output. The audit compares the default outputs to the immutable release. All simulator changes are presentation or sensitivity experiments. See notes/decisions.md for units, clipping, noise and limitations.
