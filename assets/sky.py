"""Remove the photographed solar hotspot. Only pvlib drives the direct light."""
import OpenEXR
import numpy as np
from pathlib import Path

root = Path(__file__).parent
rgb = OpenEXR.File(str(root/'qwantani_noon_puresky_2k.exr')).channels()['RGB'].pixels
sky = rgb / np.maximum(1, rgb.max(axis=2, keepdims=True)/0.65)
OpenEXR.File({}, {'RGB': (sky / 0.22).astype('float32')}).write(str(root/'diffuse.exr'))
