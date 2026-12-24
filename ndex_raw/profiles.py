"""Optional display rendering and per-camera colour calibration for linear RAWs."""

from __future__ import annotations

import io
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageCms, ImageOps

from ndex_common.i18n import _

# Linear sRGB D65 -> ProPhoto primaries D50, with Bradford adaptation.
# This gives the tone operator room to work, but cannot recover clipped input.
_TO_WIDE = np.array([[.52928041, .33015299, .14056660],
                     [.09836622, .87346395, .02816983],
                     [.01687534, .11765941, .86546525]], dtype=np.float32).T
_TO_SCREEN = np.linalg.inv(_TO_WIDE)
_KNOTS = 33
# Extra sampling near black helps match lifted shadows without discarding the
# sub-8-bit differences that are still available in the RAW.
_AXIS = np.linspace(0, 1, _KNOTS, dtype=np.float32)**4


def _segment(x):
    index = np.minimum((np.sqrt(np.sqrt(x)) * (_KNOTS - 1)).astype(np.int32), _KNOTS - 2)
    left = _AXIS[index]
    return index, (x - left) / (_AXIS[index+1] - left)


def _chroma(rgb):
    # Keep shadow colour differences visible to the regression, with a
    # finite slope near black so sensor noise has bounded influence.
    return np.cbrt(rgb + .0004)


def _tone(x: np.ndarray) -> np.ndarray:
    """Smooth rational approximation to the midtone lift of the ACR3 reference.

    The old DNG reference response is a guide for contrast, not a camera
    profile. Our curve has a soft toe, maps 18% to ~39% and fixes both ends.
    """
    return x * (.63 + 34.17*x) / (1 + x * (7.9 + x * (22.3 + 3.6*x)))


def standard(rgb: np.ndarray) -> np.ndarray:
    """Map the darkest and brightest channel, preserving the middle one's hue."""
    wide = np.clip(rgb @ _TO_WIDE, 0, 1)
    r, g, b = wide.transpose(2, 0, 1)
    low = np.minimum(np.minimum(r, g), b)
    high = np.maximum(np.maximum(r, g), b)
    base = _tone(low)
    slope = (_tone(high) - base) / np.maximum(high - low, 1e-7)
    wide -= low[:, :, None]
    wide *= slope[:, :, None]
    wide += base[:, :, None]
    result = wide @ _TO_SCREEN
    # Add colour mostly in the midtones. Reduce chroma evenly when a channel
    # would leave the display gamut, so saturated highlights keep their hue.
    r, g, b = result.transpose(2, 0, 1)
    y = np.clip(.2126*r + .7152*g + .0722*b, 0, 1)
    gain = 1 + .22*y*(1-y)
    gain = np.minimum(gain, y / np.maximum(y - np.minimum(np.minimum(r, g), b), 1e-7))
    gain = np.minimum(gain, (1-y) / np.maximum(np.maximum(np.maximum(r, g), b) - y, 1e-7))
    result -= y[:, :, None]
    result *= gain[:, :, None]
    result += y[:, :, None]
    return result


@dataclass(frozen=True)
class Calibration:
    """Three monotone response curves and two cross-channel terms per channel."""
    curves: tuple[tuple[float, ...], ...]
    mix: tuple[tuple[float, ...], ...]

    def __post_init__(self):
        for rows, size in ((self.curves, _KNOTS), (self.mix, 2)):
            if len(rows) != 3 or any(len(row) != size for row in rows):
                raise ValueError("Invalid profile dimensions")
            for row in rows:
                if not all(type(v) in (float, int) and math.isfinite(v) for v in row):
                    raise ValueError("Invalid profile coefficients")
        if any(not 0 <= row[0] <= row[-1] <= 1 or tuple(sorted(row)) != row for row in self.curves):
            raise ValueError("Invalid profile curve")
        if any(abs(v) > .25 for row in self.mix for v in row):
            raise ValueError("Invalid profile mixing")

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict):
            raise ValueError("Invalid camera calibration")
        return cls(*(tuple(tuple(row) for row in data.get(key, ())) for key in ("curves", "mix")))

    def apply(self, srgb: np.ndarray) -> np.ndarray:
        """Apply in display coordinates. No reference pixels are kept."""
        out = np.empty_like(srgb)
        color = _chroma(srgb)
        for i, (curve, (a, b)) in enumerate(zip(self.curves, self.mix)):
            x = srgb[..., i]
            j, fraction = _segment(x)
            values = np.asarray(curve, np.float32)
            out[..., i] = (values[j] + (values[j+1] - values[j]) * fraction
                           + a*(color[..., (i+1)%3] - color[..., i])
                           + b*(color[..., (i+2)%3] - color[..., i]))
        return np.clip(out, 0, 1)


def _solve(source: np.ndarray, target: np.ndarray) -> Calibration:
    """Fit a small, smooth correction, regularised toward identity in unseen colours."""
    curves, mix = [], []
    # Penalise curve roughness and aggressive channel mixing. The scale is
    # independent of the number of sampled image patches.
    penalty = np.diag([.001]*_KNOTS + [.003, .003])
    curvature = np.diff(np.eye(_KNOTS), n=2, axis=0)
    penalty[:_KNOTS, :_KNOTS] += .008 * curvature.T @ curvature
    color = _chroma(source)
    for i in range(3):
        x = source[:, i]
        design = np.zeros((len(x), _KNOTS + 2))
        j, fraction = _segment(x)
        rows = np.arange(len(x))
        design[rows, j] = 1 - fraction
        design[rows, j+1] = fraction
        design[:, -2] = color[:, (i+1)%3] - color[:, i]
        design[:, -1] = color[:, (i+2)%3] - color[:, i]
        residual = target[:, i] - x
        weights = np.ones(len(x))
        # Downweight lens-correction displacement, sharpening and local edits.
        for _iteration in range(4):
            wt = design.T * (weights / len(x))
            fit = np.linalg.solve(wt @ design + penalty, wt @ residual)
            weights = .06 / np.maximum(.06, np.abs(design @ fit - residual))
        curve = _AXIS + np.clip(fit[:_KNOTS], -.35, .35)
        curves.append(tuple(np.maximum.accumulate(np.clip(curve, 0, 1)).tolist()))
        mix.append(tuple(np.clip(fit[-2:], -.25, .25).tolist()))
    return Calibration(tuple(curves), tuple(mix))


def _reference(path: Path, size: tuple[int, int]) -> np.ndarray:
    with Image.open(path, formats=("JPEG", "PNG", "TIFF")) as image:
        if image.mode != "RGB" or getattr(image, "n_frames", 1) != 1:
            raise ValueError(_("Choose an RGB JPEG, PNG or TIFF export."))
        profile = image.info.get("icc_profile")
        image.draft("RGB", (size[0]*3, size[1]*3))
        upright = ImageOps.exif_transpose(image)
        if abs(upright.width / upright.height / (size[0] / size[1]) - 1) > .03:
            raise ValueError(_("Use an uncropped export of this RAW in the same orientation."))
        if profile:
            upright = ImageCms.profileToProfile(
                upright, ImageCms.ImageCmsProfile(io.BytesIO(profile)), ImageCms.createProfile("sRGB"))
        return np.asarray(upright.resize(size, Image.Resampling.BOX), np.float32) / 255


def _ranks(channel):
    # Tone compression can radically change brightness while preserving the
    # ordering of scene features. Average ties to avoid matching flat images.
    _, inverse, counts = np.unique(channel.ravel(), return_inverse=True, return_counts=True)
    return (np.cumsum(counts) - .5*counts)[inverse]


def _patches(pixels, size):
    return np.stack([np.asarray(Image.fromarray(channel).resize(size, Image.Resampling.BOX))
                     for channel in pixels.transpose(2, 0, 1)], axis=2)


def fit_reference(standard_preview: np.ndarray, path: Path) -> tuple[Calibration, float, float]:
    """Match the *same* photo. Test the fit on held-out grid cells before use."""
    h, w = standard_preview.shape[:2]
    scale = min(1, 128 / max(w, h))
    size = max(1, round(w*scale)), max(1, round(h*scale))
    pixels = standard_preview.astype(np.float32) / 65535
    source = _patches(pixels, size)
    target = _reference(path, size)
    a, b = source.mean(axis=2), target.mean(axis=2)
    if min(size) < 32 or min(a.std(), b.std()) < .025 or np.corrcoef(_ranks(a), _ranks(b))[0, 1] < .85:
        raise ValueError(_("Use the same uncropped photo with enough light and dark detail."))
    y, x = np.indices(a.shape)
    test = (y//5 + 3*(x//5)) % 5 == 0
    calibration = _solve(source[~test], target[~test])
    before = float(np.mean(np.abs(source[test] - target[test])) * 255)
    matched = _patches(calibration.apply(pixels), size)
    after = float(np.mean(np.abs(matched[test] - target[test])) * 255)
    if after >= before or after > 18:
        raise ValueError(_("No reliable improvement. Check the framing and Lightroom export settings."))
    return calibration, before, after
