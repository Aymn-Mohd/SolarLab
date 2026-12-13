# Dubai daylight

[Qwantani Noon (Pure Sky)](https://polyhaven.com/a/qwantani_noon_puresky), Greg Zaal and Jarod Guest, Poly Haven, [CC0 1.0](https://polyhaven.com/license).
Source file `qwantani_noon_puresky_2k.exr` from the Poly Haven API, MD5 b972a2c173d971e02bec0d7dd26a60b1.
Run `bash assets/fetch.sh` then `.local/viewqa/bin/python assets/sky.py` with OpenEXR 3.5.5 and NumPy 2.5.5.
The linear RGB panorama is peak-limited to 0.65 per pixel preserving chromaticity, then divided by 0.22 for the diffuse dome in diffuse.exr. This suppresses the photographed sun. The directional light uses Dubai apparent elevation and azimuth from pvlib and is independent of the panorama. This is a lighting proxy, not a photograph of Dubai.
