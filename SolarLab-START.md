# SolarLab | Mac to Zotac2

Download SolarLab-Final.zip into Downloads on your Mac. Keep the ZIP intact. Run the following in the Mac terminal. The destination is a fresh directory to protect any earlier project.

```bash
cd ~/Downloads
scp SolarLab-Final.zip user@your-zbox:~/
ssh user@your-zbox 'set -e; mkdir -p ~/Desktop; mkdir ~/Desktop/SolarLab-72h; cd ~/Desktop/SolarLab-72h; python3 -m zipfile -e ~/SolarLab-Final.zip .; cd SolarLab; bash preflight.sh'
ssh user@your-zbox 'node -v && npm -v && npx -v'
```

If SolarLab-72h already exists, select a new directory name or reopen the existing project. If the last command fails, fix Node on the ZBOX first. For a fresh installation use the following inside an interactive SSH session on Ubuntu. These commands add the NodeSource repository and install system packages. Skip Node installation when a compatible Node version is already on the non-interactive PATH.

```bash
sudo apt update
sudo apt install -y curl ca-certificates tmux
curl -fsSL https://deb.nodesource.com/setup_24.x -o nodesource_setup.sh
sudo bash nodesource_setup.sh
sudo apt install -y nodejs
```

Repeat the last SSH check from the Mac. Select Zotac2 in T3 Code and open this remote folder.

```text
/home/aymnmohd/Desktop/SolarLab-72h/SolarLab
```

## Paste into T3 Code

```text
Work on Zotac2 over SSH. Verify hostname, whoami and pwd. Read README.md in full and execute it as the primary implementation brief. Read the thesis and both papers in references/. Preserve the CPU benchmark. Start with bash preflight.sh. Implement and run the headless Isaac Sim pilot, pair the first rover frame and panel mask with measured PV power and mission Wh, then generate the dataset, train a baseline and run the evaluation loop. Use persistent tmux jobs, resumable checkpoints and logs on the ZBOX. Keep test seeds 0–4 sealed. Report measured results and actual blockers. Deadline 15 December 2026 at 23:00 Asia/Dubai. Begin now.
```

The ZIP includes the working CPU baseline and offline SolarLab.html replay. Isaac rendering and real model training are tasks for the remote run. The references folder contains your thesis proposal and both supplied papers. Keep this package private.

To inspect jobs from your Mac use the following command.

```bash
ssh user@your-zbox 'tmux ls'
```
