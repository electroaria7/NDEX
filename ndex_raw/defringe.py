"""Suppress local purple/green focus fringes in linear, 16-bit-scale RGB."""

from __future__ import annotations

import numpy as np


def _ramp(value, low, high):
    return np.clip((value - low) / (high - low), 0., 1.)


def _luma(rgb):
    return .2126 * rgb[..., 0] + .7152 * rgb[..., 1] + .0722 * rgb[..., 2]


def _colour_features(rgb):
    # Green must be either below both other channels or above both. Reduce
    # confidence for blue, red, yellow and cyan dominance and for dark noise.
    red, green, blue = rgb.transpose(2, 0, 1)
    rb_min, rb_max = np.minimum(red, blue), np.maximum(red, blue)
    purple, lime = rb_min - green, green - rb_max
    peak = np.maximum(rb_max, green)
    saturation = (peak - np.minimum(rb_min, green)) / (peak + 1536)
    cast = (np.maximum(purple, 0) - np.maximum(lime, 0)) / (peak + 1024)
    excess = np.maximum(purple, lime) - .12 * np.abs(red - blue)
    candidate = excess > 70 + .022 * (peak + 1024)
    # Single hot pixels and isolated coloured noise aren't a fringe.
    adjacent = np.zeros_like(candidate)
    adjacent[1:] |= candidate[:-1]
    adjacent[:-1] |= candidate[1:]
    adjacent[:, 1:] |= candidate[:, :-1]
    adjacent[:, :-1] |= candidate[:, 1:]
    adjacent[1:, 1:] |= candidate[:-1, :-1]
    adjacent[:-1, :-1] |= candidate[1:, 1:]
    adjacent[1:, :-1] |= candidate[:-1, 1:]
    adjacent[:-1, 1:] |= candidate[1:, :-1]
    return candidate & adjacent, cast, saturation


def _estimate(rgb, luma, pos, step):
    """Infer colour from the surfaces on both sides at the original luminance."""
    a, b = rgb[pos - step], rgb[pos + step]
    y, ya, yb = luma[pos], luma[pos - step], luma[pos + step]
    # Interpolate two real surface colours, rather than replacing colour
    # with gray. Constrain the estimate to the segment joining those surfaces.
    t = np.clip((y - ya) / (yb - ya), 0., 1.)
    target = a + t[:, None] * (b - a)
    return target * (y / np.maximum(_luma(target), 1.))[:, None]


def _confidence(cast, saturation, brightness, pos, step, stride):
    # Both red/green and blue/green differences must have a narrow excursion
    # relative to the adjacent surfaces. A coloured region continuing through
    # the edge (e.g. a leaf against sky) must retain its colour.
    left, right = pos - step, pos + step
    direction = np.sign(cast[pos])
    local = np.abs(cast[pos])
    surrounding = np.maximum(0., np.maximum(direction * cast[left], direction * cast[right]))
    confidence = _ramp(local - surrounding, .022, .10)
    confidence *= 1 - _ramp(surrounding, .035, .18)
    # Near black the colour difference can be dominated by sensor noise.
    confidence *= _ramp(brightness[pos], 20., 38.)
    # Protect strongly coloured surfaces. For a saturated fringe require
    # evidence of the opposite hue across the same transition.
    confidence *= 1 - _ramp(np.maximum(saturation[left], saturation[right]), .15, .48)
    pigment = _ramp(local, .72, .96)
    strong = (pigment > 0) & (confidence > 0)
    if strong.any():
        index, sign = pos[strong], direction[strong]
        opposite = np.zeros(len(index), dtype=np.float32)
        for offset in range(stride, min(step, 7 * stride), stride):
            other = np.minimum(sign * cast[index - offset], sign * cast[index + offset])
            np.maximum(opposite, -other, out=opposite)
        pigment[strong] *= 1 - .9 * _ramp(opposite, .06, .22)
    confidence *= 1 - pigment
    confidence *= _ramp(np.abs(brightness[left] - brightness[right]), 27., 75.)
    return confidence


def _edge_positions(brightness, mask, radius, vertical):
    # Only gather neighbourhoods for candidate colours spanning a visible
    # light/dark transition. Slices never wrap around the image boundary.
    view = brightness.T if vertical else brightness
    if view.shape[1] <= 2 * radius:
        return np.empty(0, dtype=np.intp)
    valid = np.abs(view[:, :-2*radius] - view[:, 2*radius:]) > 27
    valid &= (mask.T if vertical else mask)[:, radius:-radius]
    row, col = np.nonzero(valid)
    col += radius
    if vertical:
        row, col = col, row
    width = mask.shape[1]
    pos = row * width + col
    stride = width if vertical else 1
    light = brightness.ravel()
    a, b, center = light[pos - radius*stride], light[pos + radius*stride], light[pos]
    valid = (center >= np.minimum(a, b) - 4) & (center <= np.maximum(a, b) + 4)
    if radius > 2:
        # For wider fringes require a nearly monotone edge, not unrelated
        # detail or a flat patch of paint between two distant surfaces.
        half = (radius // 2) * stride
        near_a, near_b = light[pos - half], light[pos + half]
        valid &= (np.abs(near_a - a) + np.abs(center - near_a) +
                  np.abs(near_b - center) + np.abs(b - near_b) < np.abs(b - a) + 14)
        valid &= np.abs(near_a - near_b) > 9
    return pos[valid]


def _strip(rgb, top, bottom, radii):
    h, w = rgb.shape[:2]
    mask, cast, saturation = _colour_features(rgb)
    mask[:top] = False
    mask[bottom:] = False
    if not mask.any():
        return None
    luma = _luma(rgb)
    brightness = np.sqrt(luma)
    pixels = rgb.reshape(-1, 3)
    values = luma.ravel()
    best = np.zeros(h * w, dtype=np.float32)
    output = None
    for radius in radii:
        for vertical, stride in ((False, 1), (True, w)):
            step = radius * stride
            pos = _edge_positions(brightness, mask, radius, vertical)
            if not pos.size:
                continue
            weight = _confidence(cast.ravel(), saturation.ravel(), brightness.ravel(), pos, step, stride)
            use = weight > best[pos]
            if not use.any():
                continue
            if output is None:
                output = rgb[top:bottom].copy().reshape(-1, 3)
            pos = pos[use]
            best[pos] = weight[use]
            original = pixels[pos]
            target = _estimate(pixels, values, pos, step)
            output[pos - top*w] = original + (.94 * weight[use, None]) * (target - original)
    return None if output is None else output.reshape(bottom - top, w, 3)


def correct(linear: np.ndarray) -> np.ndarray:
    """Use overlapping strips to keep edges continuous without modifying the decoded photo."""
    h, w = linear.shape[:2]
    radius = min(20, max(15, round(max(w, h) / 400)))
    radii = (2, 5, radius)
    result = linear
    for start in range(0, h, 128):
        stop = min(h, start + 128)
        first = max(0, start - radius)
        tile = linear[first:stop + radius].astype(np.float32, copy=False)
        strip = _strip(tile, start - first, stop - first, radii)
        if strip is None:
            continue
        if result is linear:
            result = linear.copy()
        if linear.dtype == np.uint16:
            np.clip(np.rint(strip), 0, 65535, out=strip)
        result[start:stop] = strip
    return result
