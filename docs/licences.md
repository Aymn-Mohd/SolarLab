# Distribution review • 0.7-dev

Private research inventory, no project licence selected. Keep runtime dependencies and downloaded weights external. Distinguish source rights from pretrained parameters, data terms, asset terms and binary redistribution. The exact commits are in v6/upstream.lock. Before any distribution check the actual files, licence notices and transitive dependencies with the university.

| Component | Evidence | Distribution decision for SolarLab |
|---|---|---|
| [ORB-SLAM3](https://github.com/UZ-SLAMLab/ORB_SLAM3/blob/master/LICENSE) | GPLv3 | External build. Redistribution would require applicable GPL notices and corresponding source. Review linked tracker separately before release. |
| [FAST_LIO ROS2](https://github.com/hku-mars/FAST_LIO/tree/ROS2) | LICENSE says GPLv2, package.xml says BSD | Keep external pending clarification from maintainers and separate review of ikd-Tree. |
| [Pangolin](https://github.com/stevenlovegrove/Pangolin/blob/v0.8/LICENCE) | MIT | Redistribution conditional on keeping copyright and permission text. External build here. |
| [Livox ROS driver messages](https://github.com/Livox-SDK/livox_ros_driver2) | MIT notice for driver portions | Include notices if redistributing covered files. Generate the messages externally. No hardware driver bundled. |
| [HLoc](https://github.com/cvg/Hierarchical-Localization/blob/master/LICENSE) | Apache-2.0 | Preserve licence and applicable notices, mark modifications. External. |
| [BoQ](https://github.com/amaralibey/Bag-of-Queries/blob/main/LICENSE) | MIT | Preserve licence and copyright if redistributed. External. |
| [MixVPR](https://github.com/amaralibey/MixVPR) | No licence identified at pinned revision | No redistribution assumed. Obtain permission for code and weights separately. |
| [Isaac Sim 5.1](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/common/licenses-isaac-sim.html) | NVIDIA software, materials and component-specific licences | User installs separately. Exclude Kit, binaries and NVIDIA content. Review applicable terms for outputs before public distribution. |
| [Gazebo Classic](https://github.com/gazebosim/gazebo-classic/blob/gazebo11/LICENSE) | Apache-2.0 core | External. Check models and plugins separately, preserve notices on covered redistribution. |
| [ROS 2 Humble](https://docs.ros.org/en/humble/) | Per-package licences, including Apache-2.0 and BSD | External ROS installation. Inventory package.xml and installed copyright notices before distributing any binaries. |
| [Qwantani Noon Pure Sky](https://polyhaven.com/a/qwantani_noon_puresky) | [CC0](https://polyhaven.com/license), Greg Zaal and Jarod Guest | Derived diffuse.exr included. Retain provenance and processing in assets/README.md. |

## Model files

Each entry stays external. Code licences alone do not resolve the rights in parameters or source datasets. Check training-data conditions, upstream attribution and permission to republish each file.

| File | Source | SHA-256 |
|---|---|---|
| boq.weights | [ResNet50 16384](https://github.com/amaralibey/Bag-of-Queries/releases/download/v1.0/resnet50_16384.pth) | 4691d1545db847da2c0ba911f34e6c520a5da63f8b94c6415fe87d0d8800ebaa |
| mix.weights | [ResNet50 4096](https://drive.google.com/file/d/1vuz3PvnR7vxnDDLQrdHJaOA04SQrtk5L/view) | 97528606773e9920e93ca4d211daeabf1c7312480f38b45379ee5551a1b4dd24 |
| netvlad.weights | [Pitts30K](https://cvg-data.inf.ethz.ch/hloc/netvlad/Pitts30K_struct.mat) | a67d9d897d3b7942f206478e3a22a4c4c9653172ae2447041d35f6cb278fdc67 |
| ORBvoc.txt | [ORB vocabulary](https://github.com/UZ-SLAMLab/ORB_SLAM3/tree/master/Vocabulary) | f8dd027f7a6cb88129821341194d7f2c75b77b3394257ddd0d2229863d1a3570 |

## Decisions for Dr. Afsari

Who owns the simulator, benchmark and generated data? Should original code use MIT, Apache-2.0 with its explicit patent grant, or a copyleft licence after compatibility review? Should the data have separate attribution or research terms? Can the linked ORB adapter be distributed with corresponding source? Who will confirm the FAST_LIO conflict, model rights and Isaac output terms? Until those decisions, keep the package private.

