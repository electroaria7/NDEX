"""Adaptive denoising and edge-masked sharpening for linear 16-bit-scale RGB."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from ndex_common import performance
from dataclasses import dataclass
import math

import numpy as np


@dataclass(frozen=True)
class Noise:
    # Standard deviations relative to sqrt(signal + black-level floor).
    luma: float
    chroma: float
    scale: float = 1.

    def at_scale(self, scale: float) -> Noise:
        # Box reduction averages away much of the noise. Neighbouring RAW
        # samples are correlated after demosaicing, so retain some variance.
        factor = math.sqrt(scale)
        return Noise(self.luma * factor, self.chroma * factor, scale)


_FLOOR = 96.


def _luma(rgb):
    return .2126 * rgb[..., 0] + .7152 * rgb[..., 1] + .0722 * rgb[..., 2]


def _sigma(plane):
    # A two-pixel offset avoids adjacent samples sharing most of the same
    # demosaicing inputs. The residual cancels a constant or linear ramp.
    residual = plane[:, 2:-2, 2:-2] - .25 * (plane[:, 2:-2, :-4] + plane[:, 2:-2, 4:]
                                            + plane[:, :-4, 2:-2] + plane[:, 4:, 2:-2])
    sigma = np.median(np.abs(residual), axis=(1, 2)) / (.67449 * math.sqrt(1.25))
    # Reject a simple edge or a ramp with curvature in only one direction.
    cross = (plane[:, :-2, :-2] - plane[:, 2:, :-2]) - (plane[:, :-2, 2:] - plane[:, 2:, 2:])
    support = np.median(np.abs(cross), axis=(1, 2))
    return np.where(support > .1 * sigma, sigma, 0.)


def measure(pixels: np.ndarray, iso: int = 0) -> Noise:
    """Use quieter patches across the frame so texture doesn't set the noise floor."""
    h, w = pixels.shape[:2]
    size = min(16, h, w)
    if size < 8:
        return Noise(0., 0.)
    y = np.linspace(0, h-size, min(h//size, 24), dtype=int)
    x = np.linspace(0, w-size, min(w//size, 32), dtype=int)
    i = np.arange(size)
    tiles = pixels[y[:, None, None, None] + i[None, None, :, None], x[None, :, None, None] + i]
    tiles = tiles.reshape(-1, size, size, 3).astype(np.float32)
    light = _luma(tiles)
    level = np.median(light, axis=(1, 2))
    good = (level > 4) & (level < 64000)
    if not good.any():
        return Noise(0., 0.)
    # ISO is a weak prior. A noiseless high-ISO image must still measure zero.
    gain = min(4., max(0., math.log2(max(100, iso) / 100) / 2))
    scale = np.sqrt(level[good] + _FLOOR)

    def estimate(values):
        relative = values[good] / scale
        # Constant or quantized blocks carry no useful measurement. Require
        # evidence from several patches before treating isolated detail as noise.
        measured = relative[relative > .025]
        if measured.size < min(4, relative.size):
            return 0.
        quiet = float(np.percentile(measured, 18)) * 1.10
        ceiling = 3.5 + 2.5 * gain if iso else 10.
        return min(ceiling, quiet * (1 + .045 * gain))

    luma = estimate(_sigma(light))
    chroma = estimate(.5 * (_sigma(tiles[..., 0] - light) + _sigma(tiles[..., 2] - light)))
    return Noise(luma, chroma)


def _blur(p, step=1, *, extend_slope=False):
    """Mirror slopes across frame edges for signal, repeat edges for energy."""
    s = step
    padding = dict(mode="reflect", reflect_type="odd") if extend_slope else dict(mode="edge")
    a = np.pad(p, ((0, 0), (2*s, 2*s)), **padding)
    b = ((a[:, :-4*s] + a[:, 4*s:]) + 4*(a[:, s:-3*s] + a[:, 3*s:-s]) + 6*p) * .0625
    a = np.pad(b, ((2*s, 2*s), (0, 0)), **padding)
    return ((a[:-4*s] + a[4*s:]) + 4*(a[s:-3*s] + a[3*s:-s]) + 6*b) * .0625


def _shrink(residual, variance):
    # Local energy includes the centre sample so thin lines survive even
    # when there are very few other edges in the surrounding neighbourhood.
    power = residual * residual
    return residual * (variance / (variance + .75 * _blur(power) + .25 * power + 1e-6))


def _sharpen(luma, smooth, medium, variance):
    # Only boost structure resolved above the estimated local noise. Measure
    # it on the low-pass image so grain itself doesn't create a sharpness mask.
    gy, gx = np.gradient(smooth)
    power = _blur(gx*gx + gy*gy)
    floor = variance + (.002 * smooth + 6) ** 2
    mask = np.clip((power - .35 * floor) / (power + 2 * floor), 0., 1.)
    # Clamp to the local extrema. Sharpen a soft transition, but don't
    # create a bright or dark outline outside it.
    p = np.pad(luma, 1, mode="edge")
    left, right, up, down = p[1:-1, :-2], p[1:-1, 2:], p[:-2, 1:-1], p[2:, 1:-1]
    low = np.minimum(np.minimum(left, right), np.minimum(up, down))
    high = np.maximum(np.maximum(left, right), np.maximum(up, down))
    delta = (.64 * (luma - smooth) + .30 * medium) * mask
    return np.clip(delta, np.minimum(low - luma, 0), np.maximum(high - luma, 0))


def _process(rgb, noise, denoise, sharpen):
    light = _luma(rgb)
    smooth = _blur(light, extend_slope=True)
    signal = smooth + _FLOOR
    variance = noise.luma**2 * signal
    medium = smooth - _blur(smooth, 2, extend_slope=True)
    delta = np.zeros_like(light)
    if denoise and noise.luma > .025:
        amount = min(1., .45 + .20 * noise.luma)
        delta -= amount * (_shrink(light - smooth, 2.5 * variance) + .7 * _shrink(medium, .22 * variance))
    if sharpen:
        delta += noise.scale * _sharpen(light + delta, smooth, medium, variance)

    if denoise and noise.chroma > .025:
        # Filter colour differences more broadly than luminance. Reconstruct
        # green so the chroma pass alone cannot change luminance.
        color_variance = 5 * noise.chroma**2 * signal

        def color_noise(channel):
            chroma = rgb[..., channel] - light
            return _shrink(chroma - _blur(_blur(chroma), 2), color_variance)

        r, b = color_noise(0), color_noise(2)
        rgb[..., 0] -= r
        rgb[..., 2] -= b
        rgb[..., 1] += (.2126 * r + .0722 * b) / .7152
    rgb += delta[..., None]
    return rgb


def apply(pixels: np.ndarray, *, denoise: bool, sharpen: bool, noise: Noise) -> np.ndarray:
    """Read overlapping tiles from the source and write disjoint output regions."""
    h, w = pixels.shape[:2]
    if not (denoise or sharpen) or min(w, h) < 3:
        return pixels
    if not sharpen and max(noise.luma, noise.chroma) <= .025:
        return pixels
    out = np.empty_like(pixels)
    # Two blur scales (2+4), energy window (2) and extrema (1).
    halo = 9
    rows, cols = 192, 512

    def process(position):
        y, x = position
        y0, x0 = max(0, y - halo), max(0, x - halo)
        tile = pixels[y0:y+rows+halo, x0:x+cols+halo].astype(np.float32, copy=True, order="C")
        _process(tile, noise, denoise, sharpen)
        processed = tile[y-y0:y-y0+rows, x-x0:x-x0+cols]
        if out.dtype == np.uint16:
            np.rint(processed, out=processed)
            np.clip(processed, 0, 65535, out=processed)
        else:
            np.maximum(processed, 0, out=processed)
        out[y:y+rows, x:x+cols] = processed

    tiles = ((y, x) for y in range(0, h, rows) for x in range(0, w, cols))
    if h * w < 256_000:
        for tile in tiles:
            process(tile)
    else:
        with ThreadPoolExecutor(max_workers=performance.current.threads, thread_name_prefix="detail") as pool:
            list(pool.map(process, tiles))
    return out
