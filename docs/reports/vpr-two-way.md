# VPR with a two-way reference database (simulated, uncalibrated)

> Synthetic Isaac Sim 5.1 captures on 15 independent dev layouts (`sand_L100–L104`, `agri_L100–L104`, `europe_L100–L104`, seeds 100–104). No ground truth is used at retrieval time. Sealed seeds 0–4 were not used.

## Why one-way recall collapses

The benchmark's VPR protocol (`runs/paper/slam`) records each corridor in one direction only. Its queries and database are both forward passes, so a robot that drives the same row the other way sees a view the database never stored. For example, it sees the opposite face of each panel row and a different horizon. With a one-way database, reverse-direction queries score 0–1% Recall@1 for every method. The wrong-row rate (WRR) for the three learned descriptors is 90–98%, which is worse than the 75% chance level; the thumbnail baseline scores 67–83%.

I could not find the "3.1% Recall@1" figure from the brief in the repo, in `runs/paper`, or in `runs/solarlab_next`. The closest measured values are the one-way reverse-query Recall@1 numbers below (0.2–1.1%).

## What changed

[`maps/paper_eval_vpr.py`](../../maps/paper_eval_vpr.py) gains `--two-way LAYOUT_DIR...`. It reuses the reverse recordings already captured for the robotics study under ZBOX `runs/solarlab_next/robotics/captures/vpr/<layout>/`; nothing was re-recorded.

- **One-way database:** `clean_fwd`, the forward pass at a 0.5 m step.
- **Two-way database:** every other `clean_fwd` frame plus `clean_rev`, the reverse pass at a 1.0 m step. The number of images is **equal** to the one-way database; when a pass has an odd length, the last reverse frame is dropped.
- **Queries:** separate recordings offset by 0.5 m laterally and by half a step along the row. These are `clean_q_rev_off05`, `lowsun_q_rev_off05` (17:00), `dust_q_rev_off05` (AOD 1.0), and the forward control `clean_q_fwd_off05`.
- **Encoders and metrics:** the same as the benchmark (NetVLAD, MixVPR, BoQ, 32×24 thumbnail; 2 m Recall@N; WRR over corridor queries).

## Results (mean over layouts; per-site rows for BoQ)

| query pass | method | site | one-way R@1 / R@5 | two-way R@1 / R@5 | one-way WRR | two-way WRR |
|---|---|---|---:|---:|---:|---:|
| reverse, clean 12:00 | netvlad | all (15) | 0.7 / 2.3 | 80.8 / 97.0 | 95.6 | 9.5 |
| reverse, clean 12:00 | mixvpr | all (15) | 0.3 / 0.8 | 91.8 / 99.0 | 98.2 | 4.2 |
| reverse, clean 12:00 | boq | sand (5) | 0.7 / 1.4 | 95.8 / 99.8 | 99.4 | 4.0 |
| reverse, clean 12:00 | boq | agri (5) | 0.1 / 0.4 | 99.3 / 99.9 | 95.8 | 0.5 |
| reverse, clean 12:00 | boq | europe (5) | 0.1 / 1.0 | 87.3 / 99.4 | 98.6 | 3.3 |
| reverse, clean 12:00 | boq | all (15) | 0.3 / 0.9 | 94.1 / 99.7 | 97.9 | 2.6 |
| reverse, clean 12:00 | thumb | all (15) | 1.1 / 1.8 | 46.6 / 69.2 | 82.8 | 27.1 |
| reverse, low sun 17:00 | netvlad | all (15) | 0.8 / 2.4 | 62.3 / 90.0 | 90.1 | 19.6 |
| reverse, low sun 17:00 | mixvpr | all (15) | 0.4 / 0.8 | 78.7 / 95.7 | 94.6 | 12.1 |
| reverse, low sun 17:00 | boq | sand (5) | 0.4 / 0.9 | 86.3 / 99.0 | 97.9 | 7.9 |
| reverse, low sun 17:00 | boq | agri (5) | 0.0 / 0.4 | 89.6 / 99.0 | 86.2 | 1.6 |
| reverse, low sun 17:00 | boq | europe (5) | 0.2 / 0.8 | 72.9 / 96.4 | 98.9 | 11.8 |
| reverse, low sun 17:00 | boq | all (15) | 0.2 / 0.7 | 82.9 / 98.1 | 94.3 | 7.1 |
| reverse, low sun 17:00 | thumb | all (15) | 1.1 / 2.2 | 32.6 / 53.1 | 72.9 | 31.7 |
| reverse, dust AOD 1.0 | netvlad | all (15) | 0.7 / 2.8 | 54.2 / 81.0 | 90.6 | 32.9 |
| reverse, dust AOD 1.0 | mixvpr | all (15) | 0.4 / 0.8 | 69.0 / 90.7 | 95.5 | 23.0 |
| reverse, dust AOD 1.0 | boq | sand (5) | 1.1 / 2.2 | 68.5 / 93.3 | 96.3 | 24.6 |
| reverse, dust AOD 1.0 | boq | agri (5) | 0.0 / 0.4 | 90.9 / 99.8 | 93.3 | 6.8 |
| reverse, dust AOD 1.0 | boq | europe (5) | 0.5 / 0.9 | 59.5 / 87.5 | 98.1 | 25.2 |
| reverse, dust AOD 1.0 | boq | all (15) | 0.6 / 1.2 | 73.0 / 93.5 | 95.9 | 18.9 |
| reverse, dust AOD 1.0 | thumb | all (15) | 1.1 / 2.6 | 27.2 / 51.8 | 67.3 | 38.8 |
| forward (control), clean | netvlad | all (15) | 84.2 / 97.6 | 71.5 / 92.3 | 3.3 | 20.1 |
| forward (control), clean | mixvpr | all (15) | 94.5 / 99.5 | 87.4 / 97.8 | 0.8 | 9.2 |
| forward (control), clean | boq | sand (5) | 98.5 / 100.0 | 88.1 / 99.5 | 0.9 | 12.3 |
| forward (control), clean | boq | agri (5) | 99.5 / 100.0 | 98.6 / 99.9 | 0.0 | 0.0 |
| forward (control), clean | boq | europe (5) | 90.8 / 99.5 | 79.1 / 96.7 | 0.8 | 13.3 |
| forward (control), clean | boq | all (15) | 96.2 / 99.8 | 88.6 / 98.7 | 0.6 | 8.5 |
| forward (control), clean | thumb | all (15) | 55.0 / 72.9 | 44.4 / 67.7 | 13.7 | 28.5 |

## Findings

1. **A two-way database fixes reverse travel.** Reverse queries go from 0.3% to 94.1% Recall@1 with BoQ (WRR 97.9% → 2.6%), and from 0.3% to 91.8% with MixVPR. Agri gains most (99.3% R@1, 0.5% WRR); Europe gains least (87.3%, 3.3%).
2. **Low sun and dust still hurt.** For reverse queries with BoQ, two-way R@1 is 82.9% at 17:00 (WRR 7.1%) and 73.0% under AOD 1.0 dust (WRR 18.9%). In dust, Sand and Europe reach about 25% WRR.
3. **At an equal image budget, forward queries pay for it.** The forward control drops from 96.2% to 88.6% R@1 with BoQ, and WRR rises from 0.6% to 8.5%, mostly on Sand and Europe. Halving forward frame density costs recall, and reverse frames of a neighbouring row sometimes win. Two-way at the full forward density (twice the images) was not evaluated; it would remove this cost at twice the storage.
4. **These numbers agree with the robotics_next study** (`runs/solarlab_next/robotics/HANDOFF_AND_INSTRUCTIONS.md`: BoQ two-way 93.9% R@1, 2.6% WRR). This is an independent re-run through `paper_eval_vpr.py` with freshly computed embeddings.

## Reproduce (ZBOX, one GPU job)

```bash
cd ~/Desktop/SolarLab-72h/SolarLab
flock .local/gpu.lock env PYTHONPATH=. .local/v6/cuda/bin/python maps/paper_eval_vpr.py x runs/vpr_two_way \
    --two-way runs/solarlab_next/robotics/captures/vpr/*_L10?        # ~16 min on the RTX 4070 Laptop
```
