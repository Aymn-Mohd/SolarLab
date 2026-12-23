## Summary

<!-- Briefly describe what this PR changes and why. -->

## Related Issue

<!-- Fixes #(issue) -->

## Scope

- [ ] CPU simulator (`sim.py`, `evaluate.py`, `solar/`, `v8/`)
- [ ] WebGL 2 Studio (`studio/`, `maps/studio.*`)
- [ ] Isaac Sim / ROS 2 / SLAM (`maps/`, `twin/`, `studio/isaac-*.sh`)
- [ ] Documentation / community files (`README.md`, `docs/`)

## Verification

- [ ] `python -m pytest -q test_sim.py` passes (if Python files changed)
- [ ] `cd studio && npm test` passes (if Studio files changed)
- [ ] Determinism and non-overwriting output checks preserved
- [ ] No private USD/4K terrain assets, datasets, or model weights committed
- [ ] Any third-party assets or dependencies documented in `maps/CREDITS.md` / `docs/licences.md`
- [ ] Documentation updated where CLI flags, ROS 2 topics, or export schemas changed

## Notes

<!-- Mention any GPU / Isaac Sim / ROS 2 checks that were or were not run. -->
