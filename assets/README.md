# Dubai daylight

[Qwantani Noon (Pure Sky)](https://polyhaven.com/a/qwantani_noon_puresky), Greg Zaal and Jarod Guest, Poly Haven, [CC0 1.0](https://polyhaven.com/license).
Source file `qwantani_noon_puresky_2k.exr` from the Poly Haven API, MD5 b972a2c173d971e02bec0d7dd26a60b1.
Run `bash assets/fetch.sh` then `.local/viewqa/bin/python assets/sky.py` with OpenEXR 3.5.5 and NumPy 2.5.5.
The linear RGB panorama is peak-limited to 0.65 per pixel preserving chromaticity, then divided by 0.22 for the diffuse dome in diffuse.exr. This suppresses the photographed sun. The directional light uses Dubai apparent elevation and azimuth from pvlib and is independent of the panorama. This is a lighting proxy, not a photograph of Dubai.

## Local benchmark dependencies

Isaac Sim 5.1, RTX runtime and NVIDIA resources remain in the local installation under the user home directory. No NVIDIA assets are redistributed. The farms, rover geometry and synthetic dust are procedural. The preset thermal projection uses parameters inspired by [DJI Mavic 3 Enterprise series specifications](https://enterprise.dji.com/mavic-3-enterprise/specs). No DJI images, SDK or thermal calibration files are included. ROS, Gazebo, KISS-ICP, PyTorch, ONNX Runtime and Studio packages remain separate dependencies under their respective licences. Package installation records are under twin/ and studio/package-lock.json. There are no bundled SLAM vocabularies, VPR weights or required Ultralytics dependency. Review code, data and third-party distribution rights before public release.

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
