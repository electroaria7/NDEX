import numpy as np
from PIL import Image, TiffImagePlugin
import unittest

from ndex_raw.equipment import exiftool

# Camera and lens names come from ExifTool; Linux source checkouts use the installed one.
needs_exiftool = unittest.skipUnless(exiftool(), "ExifTool is not installed")


def write_dng(path, *, make="NDEX", model="Test sensor", lens="", focal=50, aperture=5.6,
              fringes=False, iso=0, noisy=False, taken="", subsecond="", shutter=0):
    # An uncompressed RGGB sensor pattern with no embedded JPEG or thumbnail.
    tags = TiffImagePlugin.ImageFileDirectory_v2()
    for number, kind, value in (
        (262, 3, 32803), (271, 2, make), (272, 2, model),
        (33421, 3, (2, 2)), (33422, 1, bytes([0, 1, 1, 2])),
        (50706, 1, bytes([1, 4, 0, 0])), (50707, 1, bytes([1, 1, 0, 0])),
        (50708, 2, "NDEX Test sensor"), (50717, 4, 16383),
        (50721, 10, (1, 0, 0, 0, 1, 0, 0, 0, 1)),
        (50728, 5, (1, 1, 1)), (50778, 3, 21),
    ):
        tags.tagtype[number] = kind
        tags[number] = value
    exif = {}
    if lens:
        exif.update({
            42036: lens, 37386: TiffImagePlugin.IFDRational(focal),
            33437: TiffImagePlugin.IFDRational(aperture), 42033: "private serial number",
        })
    if iso:
        exif[34855] = iso
    if taken:
        exif[36867] = taken
    if subsecond:
        exif[37521] = subsecond
    if shutter:
        exif[33434] = TiffImagePlugin.IFDRational(*shutter)
    if exif:
        tags[34665] = exif
    if fringes:
        # A neutral step with different red/blue and green focus widths.
        y, x = np.ogrid[:96, :128]
        width = np.where((x + y) % 2, 2.2, 4.6)
        mosaic = (6700 + 6100 * np.tanh((x - 63.5) / width)).astype(np.uint16)
    elif noisy:
        x = np.arange(128)
        step = 5200 + 3100 * np.tanh((x - 63.5) / 2.2)
        mosaic = np.clip(step + np.random.default_rng(10).normal(0, 190, (96, 128)), 0, 16383).astype(np.uint16)
    else:
        mosaic = np.tile(np.arange(128, dtype=np.uint16) * 96 + 384, (96, 1))
    Image.fromarray(mosaic).save(path, format="TIFF", tiffinfo=tags)
