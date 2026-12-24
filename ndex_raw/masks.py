"""Photo-local masks in normalized, upright, uncropped lens coordinates."""
from dataclasses import dataclass
import math

import numpy as np

from ndex_common.i18n import _


@dataclass(frozen=True)
class Mask:
    kind: str
    points: tuple[tuple[float, float], ...]
    distortion: bool = True
    exposure: float = .5
    warmth: int = 0
    saturation: int = 0
    radius: int = 5  # Brush radius as a percentage of the shorter edge.
    feather: int = 70

    def __post_init__(self):
        if (self.kind not in ("linear", "radial", "brush") or not self.points
                or self.kind != "brush" and len(self.points) != 2
                or any(len(p) != 2 or not all(type(v) in (int, float) and 0 <= v <= 1 for v in p)
                       for p in self.points)
                or type(self.distortion) is not bool
                or type(self.exposure) not in (float, int) or not -4 <= self.exposure <= 4
                or any(type(v) is not int or abs(v) > 100 for v in
                       (self.warmth, self.saturation, self.radius, self.feather))
                or not 1 <= self.radius <= 50 or self.feather < 1):
            raise ValueError(_("Invalid local mask."))


def geometry(shape, edit, *, absolute=False):
    """One inverse affine for Pillow, pointer input and all mask samples."""
    height, width = shape[:2]
    x, y, w, h = edit.crop
    left, top = min(width - 1, round(x * width)), min(height - 1, round(y * height))
    cw = min(width - left, max(1, round(w * width)))
    ch = min(height - top, max(1, round(h * height)))
    a = math.radians(edit.angle)
    scale = math.cos(a) + abs(math.sin(a)) * max(height / width, width / height)
    c, s = math.cos(a) / scale, math.sin(a) / scale
    dx, dy = (0 if absolute else left) - width / 2, (0 if absolute else top) - height / 2
    matrix = (c, s, width/2 + c*dx + s*dy, -s, c, height/2 - s*dx + c*dy)
    return left, top, cw, ch, matrix


def from_canvas(shape, edit, kind, points):
    h, w = shape[:2]
    _, _, cw, ch, (a, b, c, d, e, f) = geometry(shape, edit)

    def unit(v):
        return max(0., min(1., v))

    coords = tuple((unit((a*x*cw + b*y*ch + c)/w), unit((d*x*cw + e*y*ch + f)/h)) for x, y in points)
    return Mask(kind, coords, distortion=edit.distortion)


def _lens(x, y, width, height, curve, corrected):
    # Map back to the lens state in which this mask was drawn. Match the
    # green channel's output-to-input radial map, including automatic zoom.
    dx, dy = x-width/2, y-height/2
    r = np.hypot(dx, dy) / (.5 * math.hypot(width, height))
    zoom = max(1., max(curve))
    axis = np.linspace(0, 1, len(curve))
    if corrected:
        factor = np.interp(r/zoom, axis, curve) / zoom
    else:
        factor = zoom / np.interp(r, axis*np.asarray(curve), curve)
    return width/2 + dx*factor, height/2 + dy*factor


def _brush(x, y, points, radius):
    # Bound work to tiles intersecting a stroke. The closest segment wins,
    # so overlapping dabs and block boundaries never build up extra exposure.
    distance = np.full(x.shape, radius*radius, np.float32)
    starts = points[:-1] if len(points) > 1 else points
    ends = points[1:] if len(points) > 1 else points
    lo, hi = np.minimum(starts, ends)-radius, np.maximum(starts, ends)+radius
    for col in range(0, x.shape[1], 128):
        span = np.s_[:, col:col+128]
        u, v = x[span], y[span]
        hit = ((lo[:, 0] <= u.max()) & (hi[:, 0] >= u.min()) &
               (lo[:, 1] <= v.max()) & (hi[:, 1] >= v.min()))
        best = distance[span]
        for (px, py), (dx, dy) in zip(starts[hit], ends[hit]-starts[hit]):
            xx, yy = u-px, v-py
            t = np.clip((xx*dx + yy*dy) / max(1e-12, dx*dx + dy*dy), 0, 1)
            np.minimum(best, (xx-t*dx)**2 + (yy-t*dy)**2, out=best)
    return np.sqrt(distance) / radius


def weights(mask, shape, edit, lens, row, rows):
    h, w = shape[:2]
    # Evaluate in absolute pixel coordinates so cropping never changes
    # rounding of the mask at a given pixel or across processing blocks.
    left, top, cw, _, (a, b, c, d, e, f) = geometry(shape, edit, absolute=True)
    u = np.arange(left, left+cw, dtype=np.float32)[None, :] + .5
    v = np.arange(top+row, top+row+rows, dtype=np.float32)[:, None] + .5
    x, y = a*u + b*v + c, d*u + e*v + f
    if edit.distortion != mask.distortion and lens.distortion:
        x, y = _lens(x, y, w, h, lens.distortion, edit.distortion)
    points = np.asarray(mask.points, np.float32) * np.array((w, h), np.float32)
    if mask.kind == "brush":
        distance = _brush(x, y, points, mask.radius * min(w, h)/100)
    else:
        dx, dy = points[1]-points[0]
        x, y = x-points[0, 0], y-points[0, 1]
        if mask.kind == "linear":
            return np.clip(1 - (x*dx + y*dy)/max(1e-10, dx*dx + dy*dy), 0, 1).astype(np.float32)
        distance = np.hypot(x, y) / max(1e-5, math.hypot(dx, dy))
    t = np.clip((1-distance)*(100/mask.feather), 0, 1)
    return (t*t*(3-2*t)).astype(np.float32)


def apply(rgb, shape, edit, lens, row):
    for mask in edit.masks:
        if not (mask.exposure or mask.warmth or mask.saturation):
            continue
        amount = weights(mask, shape, edit, lens, row, len(rgb))
        if mask.exposure or mask.warmth:
            warmth = mask.warmth / 160
            gains = np.array([warmth, 0, -warmth], np.float32) + mask.exposure
            rgb *= np.exp2(amount[..., None] * gains)
        if mask.saturation:
            gray = rgb @ np.array([.2126, .7152, .0722], np.float32)
            rgb += (rgb-gray[..., None]) * (amount * (mask.saturation/100))[..., None]
            np.maximum(rgb, 0, out=rgb)
