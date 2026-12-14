# Recorded results viewer

Open releases/results-05/SolarLab-Results.html directly in a current browser. The file is self-contained. The six tabs use different recorded dev runs. They do not share one mission clock.

From the private ZBOX checkout, reproduce with these commands.

```bash
python3 tools/results_view.py
python3 tools/results_build.py
PLAYWRIGHT_BROWSERS_PATH="$PWD/.local/browsers" .local/viewqa/bin/python tools/results_test.py
```

The extractor checks raw file hashes and joins the prediction timestamps. The visual and lidar plots use full-sequence rigid alignment matching the stored ATE. Compact depth previews use the recorded axial depth scale. Color IDs are for inspection only. The lidar plot clips to its local viewport. E3 false color shows temperature difference from the median central patch with a fixed range of −1 to +7 K. It clips highlights for display only. The recorded detector returns a frame-level alarm. No localization boxes are inferred.

Seed 100 is used for examples. E1a uses native sequence 000 and E1b uses Gazebo sequence 018 with noise replicate 0. E2 uses all 10 scenes for seed 100. E3 uses all 20 views at seed 100. The retrieval and thermal summaries also use seed 101. The motion controller view uses runs/v5/nav3 and displays full-mission totals. The plant view uses data/v5/day, row 1 measured DC and whole-farm true AC. Examples use presentation JPEGs. Scientific data remains in the original manifests, MCAP and raw files. The short preview summarizes selected frames from this fixed release. Regenerate and review the summary values before changing input experiments.
