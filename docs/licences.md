# Distribution review through 0.8.8-dev

SolarLab's own source code is released under the MIT licence (root `LICENSE`, Copyright (c) 2026 Ayman Mohammed). That licence does not cover third-party assets (`maps/CREDITS.md`), live weather feeds (Open-Meteo and CAMS, CC-BY-4.0) or external software (Isaac Sim, ROS 2, FAST-LIO2) listed below, which keep their own terms. One exception: `v6/orb.cc` links ORB-SLAM3 and is GPL-3.0-or-later (`v6/COPYING`). Keep runtime dependencies and downloaded weights external. Distinguish source rights from pretrained parameters, data terms, asset terms and binary redistribution. The exact commits are in v6/upstream.lock. Before any distribution check the actual files, licence notices and transitive dependencies with the university.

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

Original code is MIT (root `LICENSE`). Still open: who owns the simulator, benchmark and generated data? Should the data have separate attribution or research terms? Can the linked ORB adapter be distributed with corresponding source? Who will confirm the FAST_LIO conflict, model rights and Isaac output terms? Until those decisions, treat third-party components, model weights and generated data as private and do not redistribute them. The FAST-LIO2 conflict (GPL-2.0 `LICENSE` versus BSD `package.xml`) remains unresolved upstream, so FAST-LIO2 stays external.


## 0.8.6 • Ground surfaces, 14 December 2026

Poly Haven 1k JPEG sources. Seeded blend and ripple masks generated locally.

- [sand_01 Diffuse](https://dl.polyhaven.org/file/ph-assets/Textures/jpg/1k/sand_01/sand_01_diff_1k.jpg) · [CC0](https://polyhaven.com/license) · SHA-256 `a73b90eaa6d675ef57e7d48a8cf23e1f412e353ab2e29cf73930b8ecd4e76875`
- [sand_01 nor_gl](https://dl.polyhaven.org/file/ph-assets/Textures/jpg/1k/sand_01/sand_01_nor_gl_1k.jpg) · [CC0](https://polyhaven.com/license) · SHA-256 `73984aecdc35b1ffbc322d64b7f8d8165b06970d11f37dd47010609fcb532704`
- [sand_01 Rough](https://dl.polyhaven.org/file/ph-assets/Textures/jpg/1k/sand_01/sand_01_rough_1k.jpg) · [CC0](https://polyhaven.com/license) · SHA-256 `ccb179b12c56a9032d60e4f4e2da690b3612a58e1784eb14576372690cdcd1cb`
- [dirt Diffuse](https://dl.polyhaven.org/file/ph-assets/Textures/jpg/1k/dirt/dirt_diff_1k.jpg) · [CC0](https://polyhaven.com/license) · SHA-256 `6ce6ca7e28ed046f7f93fa60dcb29f8cf42cd5a539adc5676675acccfa34efd3`
- [dirt nor_gl](https://dl.polyhaven.org/file/ph-assets/Textures/jpg/1k/dirt/dirt_nor_gl_1k.jpg) · [CC0](https://polyhaven.com/license) · SHA-256 `5a5f97d920fdcdf352b350b95558bf48bb306be1fe61a47418aadc60b7deb0ce`
- [dirt Rough](https://dl.polyhaven.org/file/ph-assets/Textures/jpg/1k/dirt/dirt_rough_1k.jpg) · [CC0](https://polyhaven.com/license) · SHA-256 `eff62d5ae7bf0c46b84173bc46f07528dd164aa39f5d550c93a805b36f54b704`
- [gravel_ground_01 Diffuse](https://dl.polyhaven.org/file/ph-assets/Textures/jpg/1k/gravel_ground_01/gravel_ground_01_diff_1k.jpg) · [CC0](https://polyhaven.com/license) · SHA-256 `c3a12b0e3a9399913158dd5cfa1d67ede066970acd1f99e5b89969ac13f89089`
- [gravel_ground_01 nor_gl](https://dl.polyhaven.org/file/ph-assets/Textures/jpg/1k/gravel_ground_01/gravel_ground_01_nor_gl_1k.jpg) · [CC0](https://polyhaven.com/license) · SHA-256 `3a832b27276d1457031b164147434558bd245469dc27fd1ff6ae075bde0b12b2`
- [gravel_ground_01 Rough](https://dl.polyhaven.org/file/ph-assets/Textures/jpg/1k/gravel_ground_01/gravel_ground_01_rough_1k.jpg) · [CC0](https://polyhaven.com/license) · SHA-256 `49030879da62c9fe5def030e33be2262c8b68c7c50cd189c4bab0f16c229e410`
# Ground and sky provenance

Original crop geometry from local procedural primitives. Poly Haven textures under CC0 1.0. Desert, dirt and gravel hashes in assets/README.md. Textures are blended in metric coordinates. Furrows are visual microrelief.

- [Kloofendal partly cloudy sky](https://dl.polyhaven.org/file/ph-assets/HDRIs/exr/1k/kloofendal_48d_partly_cloudy_puresky_1k.exr) · [CC0](https://polyhaven.com/license) · SHA-256 e56328a09baa9c2569e9ab5d91234fc39e91fb2c4b36d27e190c9c3c4f2b26ad
- [grass_ground Diffuse](https://dl.polyhaven.org/file/ph-assets/Textures/jpg/1k/grass_ground/grass_ground_diff_1k.jpg) · [CC0](https://polyhaven.com/license) · SHA-256 `a79cc5ed65af0f80261b39a383b64a8c5272c5144d724deb43dbc29f0e4cd19b`
- [grass_ground nor_gl](https://dl.polyhaven.org/file/ph-assets/Textures/jpg/1k/grass_ground/grass_ground_nor_gl_1k.jpg) · [CC0](https://polyhaven.com/license) · SHA-256 `7000e2ccd479bb7b66dcdf4faef7b47554324566886314ca620cbf03e274e826`
- [grass_ground Rough](https://dl.polyhaven.org/file/ph-assets/Textures/jpg/1k/grass_ground/grass_ground_rough_1k.jpg) · [CC0](https://polyhaven.com/license) · SHA-256 `111341f948b7e073edf7ac6add8777e1bf10df8959400df3863243e89bbc8c08`
- [brown_mud Diffuse](https://dl.polyhaven.org/file/ph-assets/Textures/jpg/1k/brown_mud/brown_mud_diff_1k.jpg) · [CC0](https://polyhaven.com/license) · SHA-256 `df3f135c899f10a3b018738343b222cbc67d13e7c76c5d8da834a3d34c984417`
- [brown_mud nor_gl](https://dl.polyhaven.org/file/ph-assets/Textures/jpg/1k/brown_mud/brown_mud_nor_gl_1k.jpg) · [CC0](https://polyhaven.com/license) · SHA-256 `ac517ca39eb507ae0f27e2b3db431c60888f9b5c3c52bec49d2c0775da0920cb`
- [brown_mud Rough](https://dl.polyhaven.org/file/ph-assets/Textures/jpg/1k/brown_mud/brown_mud_rough_1k.jpg) · [CC0](https://polyhaven.com/license) · SHA-256 `ae9fb57c1173ccb4579f40edf8321a30bdca815042ffd72015a2a707c7e2e7ba`
