"""Offline neural noise estimation for the four phases of a Bayer sensor."""

from __future__ import annotations

from concurrent.futures import CancelledError
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np

from ndex_common.i18n import _
from ndex_common import nvidia, performance

# Six 3x3 convolutions and a five-sample local mean require eight packed
# pixels of context. Only the centres of the tiles are written to the mosaic.
_SIZE = 320
_HALO = 8
_STEP = _SIZE - 2 * _HALO


@dataclass(frozen=True)
class Result:
    pixels: np.ndarray
    amount: int
    device: str


def mix(original, filtered, amount):
    """Interpolate two linear, identically developed versions without repeating inference."""
    if original.shape != filtered.shape:
        raise ValueError("AI image size mismatch")
    if not amount:
        return original
    if amount == 100:
        return filtered
    out = np.empty_like(original)
    for y in range(0, len(out), 128):
        s = slice(y, y + 128)
        delta = filtered[s].astype(np.float32) - original[s]
        out[s] = np.rint(original[s] + delta * (amount / 100))
    return out


def supported(raw):
    try:
        pattern = raw.raw_pattern
        if getattr(pattern, "shape", None) != (2, 2):
            return False
        colors = bytes(raw.color_desc[i] for i in pattern.flat)
        return colors in (b"RGGB", b"BGGR", b"GRBG", b"GBRG") and raw.raw_image_visible.ndim == 2
    except (AttributeError, IndexError, ValueError, NotImplementedError):
        # Some non-mosaic RAWs have no CFA or no visible sample view.
        return False


@lru_cache(maxsize=2)
def _compile(device):
    # Lazy load so browsing photos does not load GPU drivers or the model.
    import openvino as ov
    from openvino import opset13 as ops

    param = ops.parameter([1, 4, _SIZE, _SIZE], np.float32)
    x = param
    with np.load(Path(__file__).with_name("bayer_v1.npz"), allow_pickle=False) as params:
        for i in range(6):
            weight = ops.constant(np.ascontiguousarray(params[f"w{i}"]))
            bias = ops.constant(params[f"b{i}"].reshape(1, -1, 1, 1))
            x = ops.convolution(x, weight, [1, 1], [1, 1], [1, 1], [1, 1])
            x = ops.add(x, bias)
            if i < 5:
                x = ops.relu(x)
    config = {"PERFORMANCE_HINT": "LATENCY"}
    if device == "CPU":
        config["INFERENCE_NUM_THREADS"] = performance.current.threads
    return ov.Core().compile_model(ov.Model([x], [param]), device, config)


def _estimate(mosaic, black, white, iso):
    """Robust shot-noise estimate using mixed differences within each colour plane."""
    h, w = mosaic.shape
    size = min(16, h // 2, w // 2)
    if size < 4:
        return 0., 0
    y = np.linspace(0, h//2 - size, min(16, h//2//size), dtype=int)
    x = np.linspace(0, w//2 - size, min(20, w//2//size), dtype=int)
    i = np.arange(size)
    y = 2 * (y[:, None, None, None] + i[None, None, :, None])
    x = 2 * (x[None, :, None, None] + i)
    levels = []
    span = white - float(black.mean())
    for phase, base in enumerate(black):
        a = mosaic[y + phase//2, x + phase%2].astype(np.float32) - base
        light = a.mean((-1, -2))
        d = np.diff(np.diff(a, axis=-1), axis=-2)
        sigma = np.median(np.abs(d), axis=(-1, -2)) / 1.349
        ok = (light < .94 * span) & (sigma > 0)
        levels.extend(sigma[ok] / np.sqrt(np.maximum(light[ok], 0) + .004 * span))
    if not levels:
        return 0., 0
    # Use the quieter blocks to avoid fitting textures. ISO limits the estimate
    # when even the quietest blocks are textured, and nudges the initial mix.
    stops = np.clip(np.log2(max(100, iso) / 100), 0, 8) if iso else 3.
    ceiling = np.sqrt(span / 4800 * 2**stops)
    gain = min(float(ceiling), float(np.percentile(levels, 26)) * 1.055)
    relative = gain * np.sqrt(.184 * span) / span
    amount = round(float(np.clip(34 + 12 * np.log2(1 + relative * 700) + 2 * stops, 35, 96)))
    return gain, amount


def _mean5(tile):
    size = tile.shape[-1] - 4
    # The outer two rows are discarded with the tile halo.
    a = sum(tile[:, :, i:i+size] for i in range(5))
    return sum(a[:, i:i+size] for i in range(5)) * .04


def _filter(mosaic, black, white, gain, device, progress):
    if device == "CUDA":
        from ndex_raw.cuda import compiled
        with compiled() as model:
            return _tiles(mosaic, black, white, gain, device, progress, model, model.size)
    return _tiles(mosaic, black, white, gain, device, progress, _compile(device), _SIZE)


def _tiles(mosaic, black, white, gain, device, progress, model, size):
    step = size - 2 * _HALO
    h, w = mosaic.shape
    rows, cols = (h+1)//2, (w+1)//2
    # Keep phases in their physical order, including for shifted Bayer crops.
    packed = np.pad(mosaic, ((0, h%2), (0, w%2)), mode="reflect")
    planes = packed.reshape(rows, 2, cols, 2).transpose(1, 3, 0, 2).reshape(4, rows, cols)
    output = np.empty_like(packed)
    grid = output.reshape(rows, 2, cols, 2)
    floor = .004 * (white - float(black.mean()))
    count = ((rows + step-1)//step) * ((cols + step-1)//step)
    completed = 0
    indices = np.arange(-_HALO - 2, size - _HALO + 2)
    for y in range(0, rows, step):
        iy = (indices + y).clip(0, rows - 1)
        for x in range(0, cols, step):
            if progress:
                progress(completed, count, device)
            ix = (indices + x).clip(0, cols - 1)
            tile = planes[:, iy[:, None], ix].astype(np.float32)
            mean = _mean5(tile)
            center = tile[:, 2:-2, 2:-2]
            sigma = gain * np.sqrt(np.maximum(mean - black[:, None, None], 0) + floor)
            high = (center - mean) / np.maximum(sigma, .25)
            inputs = np.ascontiguousarray(np.clip(high, -6, 6)[None])
            prediction = model([inputs])[0][0]
            if not np.isfinite(prediction).all():
                raise RuntimeError("Non-finite AI prediction")
            # Limit corrections across very strong edges and never alter clipped samples.
            weight = np.clip((9 - np.abs(high)) / 4, 0, 1)
            delta = np.clip(prediction, -3.5, 3.5) * sigma * weight
            values = np.where(center >= white, center, np.clip(center - delta, 0, white))
            dy, dx = min(step, rows-y), min(step, cols-x)
            body = values[:, _HALO:_HALO+dy, _HALO:_HALO+dx]
            grid[y:y+dy, :, x:x+dx, :] = np.rint(body).reshape(2, 2, dy, dx).transpose(2, 0, 3, 1)
            completed += 1
    return output[:h, :w]


def apply(raw, iso, progress=None, *, device=None):
    """Replace only a newly opened LibRaw buffer, after all the tiles succeed."""
    if not supported(raw):
        raise ValueError(_("AI denoise requires a Bayer RAW file."))
    mosaic = raw.raw_image_visible
    colors = raw.raw_colors_visible[:2, :2].ravel()
    black = np.asarray(raw.black_level_per_channel, dtype=np.float32)[colors]
    white = raw.white_level
    if white <= black.max():
        raise ValueError(_("Invalid RAW black or white level."))
    gain, amount = _estimate(mosaic, black, white, iso)
    if not gain:
        return 0, ""
    if device is None:
        device = performance.current.device
    if device == "auto":
        device = None
    if device:
        targets = (device,)
    else:
        targets = ("CUDA", "CPU") if nvidia.best_device() else ("GPU", "CPU")
    for target in targets:
        try:
            result = _filter(mosaic, black, white, gain, target, progress)
        except CancelledError:
            raise
        except (ImportError, OSError, RuntimeError, ValueError, MemoryError) as exc:
            if target in ("GPU", "CUDA") and not device:
                continue
            if target == "CUDA":
                raise RuntimeError(_("NVIDIA CUDA unavailable. Check the driver and available VRAM or choose Auto.")) from exc
            if target == "GPU":
                raise RuntimeError(_("GPU unavailable. Choose Auto or CPU in Launcher settings.")) from exc
            raise RuntimeError(_("AI denoise failed. Check the model and OpenVINO installation.")) from exc
        mosaic[:] = result
        return amount, target
