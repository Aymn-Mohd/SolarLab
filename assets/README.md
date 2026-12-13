# Dubai daylight

[Qwantani Noon (Pure Sky)](https://polyhaven.com/a/qwantani_noon_puresky), Greg Zaal and Jarod Guest, Poly Haven, [CC0 1.0](https://polyhaven.com/license).
Source file `qwantani_noon_puresky_2k.exr` from the Poly Haven API, MD5 b972a2c173d971e02bec0d7dd26a60b1.
Run `bash assets/fetch.sh` then `.local/viewqa/bin/python assets/sky.py` with OpenEXR 3.5.5 and NumPy 2.5.5.
The linear RGB panorama is peak-limited to 0.65 per pixel preserving chromaticity, then divided by 0.22 for the diffuse dome in diffuse.exr. This suppresses the photographed sun. The directional light uses Dubai apparent elevation and azimuth from pvlib and is independent of the panorama. This is a lighting proxy, not a photograph of Dubai.

## Local benchmark dependencies

Isaac Sim 5.1, RTX runtime and NVIDIA resources remain in the local installation under the user home directory. No NVIDIA assets are redistributed. The farms, rover geometry and synthetic dust are procedural. The preset thermal projection uses parameters inspired by [DJI Mavic 3 Enterprise series specifications](https://enterprise.dji.com/mavic-3-enterprise/specs). No DJI images, SDK or thermal calibration files are included. ROS, Gazebo, KISS-ICP, PyTorch, ONNX Runtime and Studio packages remain separate dependencies under their respective licences. Package installation records are under twin/ and studio/package-lock.json. There are no bundled SLAM vocabularies, VPR weights or required Ultralytics dependency. Review code, data and third-party distribution rights before public release.
