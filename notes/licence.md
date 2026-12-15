# SolarLab v0.9 Third-Party Licence Compatibility Audit

Status: Private research repository. No code release is performed or planned in v0.9.
This audit records the licence of every benchmark component and map scan source required by Section 8 of the v0.9 specification.

| Component | Source | Licence | Public SolarLab Release Compatibility | Notes |
|---|---|---|---|---|
| ORB-SLAM3 | `UZ-SLAMLab/ORB_SLAM3` | GPL-3.0 | NOT COMPATIBLE with permissive (MIT/Apache-2.0) code release | Copyleft; must stay external or release linked adapter under GPL-3.0. |
| FAST-LIO2 | `hku-mars/FAST_LIO` (ROS2 branch) | Conflict: LICENSE file states GPL-2.0, `package.xml` states BSD | NOT COMPATIBLE pending maintainer clarification | Copyleft conflict plus separate review needed for `ikd-Tree`; keep strictly external. |
| KISS-ICP | `PRBonn/kiss-icp` | MIT | COMPATIBLE (preserve copyright and permission notice) | Installed as external Python package in `.local/model5`. |
| NetVLAD | `cvg/Hierarchical-Localization` (HLoc) + Pitts30K weights | Code: Apache-2.0; Weights (`Pitts30K_struct.mat`): research/non-commercial | Code COMPATIBLE; pretrained weights NOT COMPATIBLE for redistribution | Keep weights external; download separately from upstream. |
| MixVPR | `amaralibey/MixVPR` | No licence file at pinned revision (all rights reserved by default) | NOT COMPATIBLE | Cannot redistribute code or weights without explicit author permission; keep external. |
| BoQ | `amaralibey/Bag-of-Queries` | MIT (code); ResNet50 weights subject to upstream terms | Code COMPATIBLE; weights kept external | Preserve MIT notice; download weights externally. |
| Freiburg scan source ("Solar Farm HD") | Sketchfab `Adroneltd` (`solar-farm-hd-dfd12813fbdb4c23b895407ca7b0aaf2`) | CC-BY-4.0 | COMPATIBLE with attribution (CC-BY-4.0) | Attribution kept in `maps/CREDITS.md`; original scanned panels replaced by authored SolarLab panel geometry. |

## Release Policy
Do not release SolarLab code or third-party weights. If a reviewer requests reproducibility artifacts, share only frozen configs, manifests, exclusion lists, and parameter tables (per `docs/RESEARCH_PLAYBOOK.md` section 12).
