# SolarLab v1 on the ZBOX

From the Mac use the full tmux path. SSH does not add ~/.local/bin to PATH.

```bash
ssh user@your-zbox '~/.local/bin/tmux ls'
ssh user@your-zbox 'cd ~/Desktop/SolarLab-72h/SolarLab && tail -n 5 runs/v1/{images,learn,finish,expand}.log'
ssh user@your-zbox 'cd ~/Desktop/SolarLab-72h/SolarLab && bash resume.sh'
```

Jobs return logs and integer exit files under runs/v1. A live tmux worker takes precedence over an old exit file. Reconnect with ssh -t and ~/.local/bin/tmux attach -t solar-resume. Detach with Ctrl-B then D. Keep AC connected. The GNOME suspend inhibitor expires at the sprint deadline and will be lost on logout or reboot. No coding agent is assumed to persist.

## Fresh copy

On this host extract the original ZIP into an empty directory, enter SolarLab and overlay the tracked files from the sprint repository with git archive. Keep the demo outputs separate. Use the same host-local dependencies. These commands assume the original project and ~/.local/bin/{uv,tmux} remain installed.

```bash
old=$HOME/Desktop/SolarLab-72h/SolarLab
fresh=$(mktemp -d "$HOME/Desktop/SolarLab-fresh.XXXXXX")
python3 -m zipfile -e "$HOME/SolarLab-Final.zip" "$fresh"
cd "$fresh/SolarLab"
git -C "$old" archive HEAD | tar xf -
git init -q
git add .
git -c user.name=SolarLab -c user.email=solarlab@localhost commit -qm Fresh
mkdir -p .local runs/v1
ln -s "$old/.local/nv" .local/nv
ln -s "$old/.local/match" .local/match
bash preflight.sh >runs/v1/preflight.log 2>&1
bash resume.sh
```

The system GPU stack was mixed at startup. For kernel 580.178.04 with user libraries 580.196.07 only, runtime.sh downloads and extracts the matching vendor archive without installation. To reconstruct the versioned dependency directory after extraction use the following in the same checkout.

```bash
mkdir -p .local/match
for f in "$PWD"/.local/nv/*so.580.178.04; do ln -sf "$f" .local/match; done
bash gpucheck.sh
bash private.sh nvidia-smi
```

If the system libraries match after maintenance, use the host runtime directly after checking versions. Do not run concurrent GPU workloads. The private launcher uses read-only mounts only inside a temporary process namespace. Ubuntu system Python and drivers were left unchanged.

## Individual commands

Run from the project root. Use bash job.sh NAME ABSOLUTE_EXECUTABLE ARGS for long stages. No web server is required. Open runs/v1/replay.html directly on the ZBOX.

```bash
export PYTHONPATH=$PWD
.cpu/bin/python tools/eval_loop.py --stage dev
.cpu/bin/python tools/eval_loop.py --stage validation
.train/bin/python tools/train.py fit
.train/bin/python tools/train.py validation
.train/bin/python tools/infer.py .99 .99 .98 .98 .97 .97 .96
.train/bin/python tools/cnn.py fit
.train/bin/python tools/cnn.py validation
.train/bin/python tools/cnn.py predict runs/v1/first/crops/0008-r001_p001.png
.cpu/bin/python tools/replay.py
node tools/check_replay.js
bash job.sh expand "$PWD/.cpu/bin/python" "$PWD/tools/expand.py"
sha256sum -c runs/v1/demo.tar.gz.sha256
```

The fit commands resume atomic epoch checkpoints. Use a fresh copy to train from scratch. Expansion is a separate post-freeze stress set using all eight dates at three times for each MVP image seed. Resume it with the same expand command after inspecting tmux. Completed folders are skipped. Its files are outside the frozen pilot manifest.
