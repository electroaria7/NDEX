"""Per-shot optical corrections, evaluated on linear pixels before user crops."""

from __future__ import annotations

from dataclasses import dataclass, replace
from functools import lru_cache
import math
import re
from typing import TYPE_CHECKING

import lensfunpy as lf
import numpy as np
from PIL import Image

from ndex_raw import defringe

if TYPE_CHECKING:
    from ndex_raw.equipment import Equipment


@dataclass(frozen=True)
class LensProfile:
    # All curves use radius 0 at the optical centre, 1 at the sensor corner.
    # Distortion maps output to input radius. Shading is a linear light gain.
    distortion: tuple[float, ...] = ()
    vignetting: tuple[float, ...] = ()
    distortion_source: str = ""
    vignetting_source: str = ""
    # Per-channel scale relative to green. An empty curve means no shift.
    chromatic_aberration: tuple[tuple[float, ...], ...] = ()
    chromatic_aberration_source: str = ""


_RADIUS = np.linspace(0, 1, 257)


def _curve(values, *, gain=False):
    if values is None or not np.isfinite(values).all() or np.allclose(values, 1, atol=1e-6):
        return ()
    # Reject invalid maps, including folds, instead of amplifying arbitrary
    # metadata or mapping a second copy of the image into its own corners.
    if gain:
        if values.min() < .5 or values.max() > 16:
            return ()
    elif values.min() < .5 or values.max() > 1.5 or np.any(np.diff(values * _RADIUS) <= 0):
        return ()
    return tuple(values.tolist())


def _sony_samples(raw, channels=1):
    # Sony ARW SubIFD. The first short is the total sample count. The
    # trailing padding is not part of the sampled curve. Do not use the
    # similarly named JPEG processing fields from the maker notes.
    parts = str(raw).split()
    if not 1 + 2 * channels <= len(parts) <= 1 + 16 * channels:
        return None
    try:
        count = int(parts[0])
        if not 2 * channels <= count <= len(parts) - 1 or count % channels:
            return None
        values = np.array([int(x) for x in parts[1:count + 1]], dtype=float)
    except (ValueError, OverflowError):
        return None
    if np.abs(values).max() > 32767:
        return None
    return values.reshape(channels, -1)


def _sony_interpolate(factors):
    # Fixed-point conventions as documented in RawTherapee's Sony metadata
    # implementation. Interpolate at half-sample offsets on the half diagonal.
    count = len(factors)
    positions = (np.arange(count) + .5) / (count - 1)
    return np.interp(_RADIUS, positions, factors)


def _sony_curve(raw, *, gain=False):
    samples = _sony_samples(raw)
    if samples is None:
        return ()
    values = samples[0]
    factors = np.exp2(.5 * (np.exp2(values / 8192) - 1)) if gain else 1 + values / 16384
    return _curve(_sony_interpolate(factors), gain=gain)


def _channel_curves(red, blue):
    # Only accept small radial displacements. A malformed pair must not
    # introduce a coloured fringe on an otherwise aligned edge.
    for scale in (red, blue):
        if (not np.isfinite(scale).all() or np.max(np.abs(scale - 1)) > .02
                or np.any(np.diff(scale * _RADIUS) <= 0)):
            return ()
    r, b = _curve(red), _curve(blue)
    return (r, (), b) if r or b else ()


def _sony_tca(raw):
    samples = _sony_samples(raw, channels=2)
    if samples is None:
        return ()
    # Signed 2^-21 relative magnifications, all red samples then all blue.
    red, blue = 1 + samples / (1 << 21)
    return _channel_curves(_sony_interpolate(red), _sony_interpolate(blue))


@lru_cache(maxsize=1)
def _database():
    return lf.Database(load_common=False, load_bundled=True)


def _name(value):
    return re.sub(r"[^\w.]", "", value.casefold())


def _lens(gear: Equipment):
    if not (gear.make and gear.model and gear.lens_model and gear.focal_length):
        return None
    db = _database()
    cameras = db.find_cameras(gear.make, gear.model)
    if len(cameras) != 1:
        return None
    camera = cameras[0]
    candidates = db.find_lenses(camera, None, gear.lens_model)
    matches = []
    for lens in candidates:
        maker = _name(lens.maker)
        if gear.lens_make and maker != _name(gear.lens_make):
            continue
        # Lensfun can return partial matches. Accept only the actual model,
        # allowing the optional maker prefix and EXIF spacing/punctuation.
        if _name(lens.model).removeprefix(maker) != _name(gear.lens_model).removeprefix(maker):
            continue
        if lens.type != lf.LensType.RECTILINEAR or lens.center_x or lens.center_y:
            continue
        if lens.min_focal - .5 <= gear.focal_length <= lens.max_focal + .5:
            matches.append(lens)
    if len(matches) == 1:
        return camera, matches[0]
    return None


def _lensfun(gear: Equipment, distance: float):
    match = _lens(gear)
    if not match:
        return (), (), ()
    camera, lens = match
    # Centred Lensfun models are radial. Sample the native modifier along
    # a diagonal once, instead of building a full-resolution XY map for
    # every preview. Lensfun handles sensor crop and calibration interpolation.
    n = len(_RADIUS) - 1
    size = n * 2 + 1
    modifier = lf.Modifier(lens, camera.crop_factor, size, size)
    flags = lf.ModifyFlags.DISTORTION | lf.ModifyFlags.TCA
    if gear.aperture:
        flags |= lf.ModifyFlags.VIGNETTING
    modifier.initialize(gear.focal_length, gear.aperture, distance or 1000., scale=1.,
                        pixel_format=np.float32, flags=flags)
    distortion, shading, tca = (), (), ()
    indices = np.arange(n + 1)
    coords = modifier.apply_geometry_distortion()
    if coords is not None:
        scale = (coords[n + indices[1:], n + indices[1:], 0] - n) / indices[1:]
        distortion = _curve(np.r_[scale[0], scale])
    # Request TCA alone, since distortion may be disabled or supplied by
    # the RAW. The combined Lensfun map would include distortion twice.
    channels = modifier.apply_subpixel_distortion()
    if channels is not None:
        i = indices[1:]
        rgb = channels[n + i, n + i, :, 0]
        scales = 1 + (rgb[:, (0, 2)] - rgb[:, 1:2]) / i[:, None]
        red, blue = np.vstack((scales[:1], scales)).T
        tca = _channel_curves(red, blue)
    if gear.aperture:
        flat = np.full((size, size, 3), 1/16, np.float32)
        if modifier.apply_color_modification(flat):
            shading = _curve(16 * flat[n + indices, n + indices, 0], gain=True)
    return distortion, shading, tca


def find_profile(gear: Equipment, *, sony_distortion="", sony_vignetting="", sony_tca="", distance=0.) -> LensProfile:
    distortion, shading, tca = (), (), ()
    if gear.make.casefold() == "sony":
        distortion = _sony_curve(sony_distortion)
        shading = _sony_curve(sony_vignetting, gain=True)
        tca = _sony_tca(sony_tca)
    dist_source = "RAW" if distortion else ""
    vig_source = "RAW" if shading else ""
    tca_source = "RAW" if tca else ""
    if not (distortion and shading and tca):
        try:
            fallback_dist, fallback_vig, fallback_tca = _lensfun(gear, distance)
        except (OSError, ValueError, RuntimeError, TypeError, lf.LensfunError):
            # A missing calibration database must not prevent RAW development.
            fallback_dist, fallback_vig, fallback_tca = (), (), ()
        if not distortion and fallback_dist:
            distortion, dist_source = fallback_dist, "Lensfun"
        if not shading and fallback_vig:
            shading, vig_source = fallback_vig, "Lensfun"
        if not tca and fallback_tca:
            tca, tca_source = fallback_tca, "Lensfun"
    return LensProfile(distortion, shading, dist_source, vig_source, tca, tca_source)


def refine_tca(linear: np.ndarray, profile: LensProfile) -> LensProfile:
    """Check small shifts against full-resolution edges once for all render sizes."""
    h, w = linear.shape[:2]
    if not profile.chromatic_aberration or min(h, w) < 1024:
        return profile
    x, y = np.meshgrid(np.linspace(20, w-20, 40, dtype=int), np.linspace(20, h-20, 30, dtype=int))
    x, y = x.ravel(), y.ravel()
    u, v = x - w/2, y - h/2
    half_diagonal = math.hypot(w, h) / 2
    radius = np.hypot(u, v) / half_diagonal
    curves = list(profile.chromatic_aberration)
    for c in (0, 2):
        if not curves[c]:
            continue
        shift = np.asarray(curves[c]) - 1
        # A local gradient is only a good motion model at subpixel scales.
        if np.max(np.abs(shift) * _RADIUS) * half_diagonal > 1:
            continue
        delta = np.interp(radius, _RADIUS, shift)
        dx, dy = u * delta, v * delta
        distance = np.hypot(dx, dy)
        use = (distance >= .08) & (distance <= .5)
        if use.sum() < 12:
            continue
        offsets = np.arange(-16, 16)
        samples = linear[y[use, None, None] + offsets[:, None], x[use, None, None] + offsets]
        strength = _edge_support(samples, c, dx[use, None, None], dy[use, None, None])
        if strength < 1:
            curves[c] = tuple((1 + strength * shift).tolist()) if strength else ()
    active = any(curves)
    return replace(profile, chromatic_aberration=tuple(curves) if active else (),
                   chromatic_aberration_source=profile.chromatic_aberration_source if active else "")


def _edge_support(samples, c, dx, dy):
    """Reduce a calibrated shift only if many textured patches contradict it."""
    def dot(a, b):
        return np.mean(a * b, axis=(1, 2))

    # Remove local colour and fit the channel's contrast to green first.
    a = np.sqrt(samples.astype(np.float32) / 65535)
    edges = a[:, 2:-2, 2:-2] - .25 * (a[:, :-4, 2:-2] + a[:, 4:, 2:-2]
                                      + a[:, 2:-2, :-4] + a[:, 2:-2, 4:])
    green = edges[:, 1:-1, 1:-1, 1]
    src = edges[:, 1:-1, 1:-1, c]
    power, reference = dot(src, src), dot(green, green)
    shared = dot(src, green)
    contrast = shared / (power + 1e-12)
    similarity = shared / np.sqrt(power * reference + 1e-12)
    # Linearised change in the edge if we follow the profile's displacement.
    change = .5 * (dx * (edges[:, 1:-1, 2:, c] - edges[:, 1:-1, :-2, c])
                   + dy * (edges[:, 2:, 1:-1, c] - edges[:, :-2, 1:-1, c]))
    signal = dot(change, change)
    good = (power > 4e-5) & (reference > 4e-5) & (similarity > .65) & (signal > 1e-7)
    if good.sum() < 12:
        return 1.
    fit = dot(green - contrast[:, None, None] * src, change)[good] / (contrast[good] * signal[good])
    # A best-fit fraction below 1/2 favours no shift over the full one.
    # Never reverse or amplify the manufacturer's correction.
    if np.mean(fit < .5) >= 2/3:
        return 0. if np.median(fit) <= 0 else .5
    return 1.


def _mesh(w, h, curve, channel=(), *, sensor_radius=False):
    # Pillow uses corner coordinates. A shared lattice keeps adjacent quads
    # continuous. Fit the complete output rectangle inside the source.
    step = max(12, min(64, max(w, h) // 84))
    xs = list(range(0, w, step)) + [w]
    ys = list(range(0, h, step)) + [h]
    x, y = np.meshgrid(np.asarray(xs) - w/2, np.asarray(ys) - h/2)
    zoom = max(1., max(curve, default=1.))
    radius = np.hypot(x, y) / (.5 * math.hypot(w, h) * zoom)
    geometry = np.interp(radius, _RADIUS, curve) if curve else 1.
    factor = geometry / zoom
    pad = 0
    if channel:
        # Lensfun's subpixel operation follows the geometry map, whereas
        # the Sony curves share the same output radius. Resample only once.
        r = radius * geometry if sensor_radius else radius
        factor = factor * np.interp(r, _RADIUS, channel)
        # Extend only this channel's border. Independently zooming each
        # colour to fit would undo a constant magnification correction.
        pad = max(0, math.ceil((factor.max() - 1) * max(w, h) / 2))
    u, v = x * factor + w/2 + pad, y * factor + h/2 + pad
    vertices = [[(float(a), float(b)) for a, b in zip(row_u, row_v)] for row_u, row_v in zip(u, v)]
    mesh = [((x0, y0, x1, y1), top[i] + bottom[i] + bottom[i+1] + top[i+1])
            for y0, y1, top, bottom in zip(ys, ys[1:], vertices, vertices[1:])
            for i, (x0, x1) in enumerate(zip(xs, xs[1:]))]
    return mesh, pad


def correct(linear: np.ndarray, profile: LensProfile, distortion=True, vignetting=True,
            chromatic_aberration=True, axial_aberration=True) -> np.ndarray:
    """Correct once in sensor coordinates, keeping over-range light for negative EV."""
    pixels = _calibrated(linear, profile, distortion, vignetting, chromatic_aberration)
    # Check for residual axial fringes after lateral channel registration.
    # This pass needs no lens profile and also works near the image centre.
    return defringe.correct(pixels) if axial_aberration else pixels


def _calibrated(linear, profile, distortion, vignetting, chromatic_aberration):
    warp = profile.distortion if distortion else ()
    shading = profile.vignetting if vignetting else ()
    tca = profile.chromatic_aberration if chromatic_aberration else ()
    if not warp and not shading and not tca:
        return linear
    h, w = linear.shape[:2]
    corrected = np.empty(linear.shape, np.float32)
    if shading:
        unit = .5 * math.hypot(w, h)
        x2 = ((np.arange(w, dtype=np.float32) + .5 - w/2) / unit) ** 2
        y2 = ((np.arange(h, dtype=np.float32) + .5 - h/2) / unit) ** 2
        for row in range(0, h, 128):
            rows = slice(row, row + 128)
            r = np.sqrt(y2[rows, None] + x2)
            gains = np.interp(r, _RADIUS, shading).astype(np.float32)
            np.multiply(linear[rows], gains[:, :, None], out=corrected[rows])
    if warp or tca:
        base = _mesh(w, h, warp) if warp else None
        source = corrected if shading else linear
        for c in range(3):
            if tca and tca[c]:
                mesh, pad = _mesh(w, h, warp, tca[c], sensor_radius=profile.chromatic_aberration_source == "Lensfun")
            elif base:
                mesh, pad = base
            else:
                if not shading:
                    corrected[..., c] = linear[..., c]
                continue
            channel = source[..., c]
            if pad:
                channel = np.pad(channel, pad, mode="edge")
            plane = Image.fromarray(np.ascontiguousarray(channel, np.float32))
            remapped = plane.transform((w, h), Image.Transform.MESH, mesh, Image.Resampling.BICUBIC)
            corrected[..., c] = np.asarray(remapped)
            del channel, plane, remapped
        np.maximum(corrected, 0, out=corrected)
    return corrected
