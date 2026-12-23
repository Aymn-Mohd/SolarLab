# Accessibility Statement

## Commitment

**SolarLab** aims to make its documentation, command-line workflows, project website ([solarlab.aymnmohd.me](https://solarlab.aymnmohd.me)), and browser-based **SolarLab Studio** accessible to as many researchers, students, and engineers as possible, guided by the [Web Content Accessibility Guidelines (WCAG) 2.1 Level AA](https://www.w3.org/TR/WCAG21/).

## Supported Environments & Accessible Alternatives

- **Command-Line & Python Workflows (Fully Text-Based):** Every core simulation, energy calculation, dataset export, and verification step (`sim.py`, `studio/cli.js`, `studio/verify.py`, `maps/days.mjs`, `maps/samples.mjs`, and headless `--check` / `--out` Isaac Sim runs) can be executed entirely from a terminal without relying on 3D GUI viewports.
- **Documentation & Project Website:** Written in semantic Markdown and HTML with descriptive headings, table headers, alt text for figures, high-contrast palettes, keyboard navigation, and reduced-motion (`prefers-reduced-motion`) support.
- **WebGL 2 SolarLab Studio (`SolarLab-Studio.html`):** Runs in modern Chromium, Firefox, and Safari browsers with WebGL 2 enabled. Keyboard navigation (`W/A/S/D` and arrow keys) steers the rover when the viewport is focused, while form controls (`select`, `input`) retain standard keyboard focus and ignore rover keybindings while active.

## Known Limitations

- **3D WebGL & Isaac Sim Viewports:** Real-time 3D scene inspection (`SolarLab-Studio.html` and NVIDIA Isaac Sim GUI) relies heavily on visual rendering and pointer orbit/pan/zoom interactions. All underlying per-panel and per-row electrical, thermal, and dust metrics remain available as structured CSV, JSON, Parquet, and ZIP outputs for screen-reader and programmatic access.
- **Pre-rendered Benchmark Figures & Silent Videos:** Some historical plots in `docs/paper/figures/` use dense multi-panel layouts and colour encoding, and overview demo clips are silent. Underlying numerical tables are provided alongside figures in Markdown (`docs/paper/SOLARLAB_BENCHMARK_REPORT.md`), CSV (`docs/paper/csv/`), JSON (`docs/paper/json/`), and LaTeX (`docs/paper/tables.tex`).

## Reporting Accessibility Barriers

If you encounter an accessibility barrier in the repository, documentation, website, or Studio interface, please let us know so we can prioritize a fix:

- Open an issue at [github.com/Aymn-Mohd/SolarLab/issues](https://github.com/Aymn-Mohd/SolarLab/issues) with the component name, assistive technology / browser / OS used, and a brief description of the barrier.
