"""Optional display-referred colour controls and camera-relative WB sampling."""
import numpy as np

from ndex_common.i18n import _


FLAT = (0, 0, 0)
NO_MIX = (FLAT,) * 6


def validate(curve, hsl):
    if (len(hsl) != 6 or any(len(row) != 3 or any(type(x) is not int or abs(x) > 100 for x in row)
                              for row in (curve, *hsl))):
        raise ValueError(_("Invalid curve or HSL values."))


def apply(rgb, curve, hsl):
    if curve != FLAT:
        # Three interior knots, with fixed black and white endpoints.
        knots = np.linspace(0, 1, 5)
        values = knots.copy()
        values[1:-1] += np.asarray(curve) / 400
        rgb = np.interp(rgb, knots, values).astype(np.float32)
    if hsl == NO_MIX:
        return rgb
    r, g, b = rgb.transpose(2, 0, 1)
    high, low = rgb.max(axis=2), rgb.min(axis=2)
    width = high - low
    light = (high + low) * .5
    sat = width / np.maximum(1 - abs(2*light-1), 1e-7)
    span = np.maximum(width, 1e-7)
    hue = np.where(high == r, (g-b)/span,
                   np.where(high == g, (b-r)/span + 2, (r-g)/span + 4)) % 6
    # Interpolate around the full hue circle, fading adjustments near neutral.
    index = hue.astype(np.int32)
    frac = (hue-index)[..., None].astype(np.float32)
    mix = np.asarray(hsl, np.float32) / 100
    delta = mix[index % 6] * (1-frac) + mix[(index+1) % 6] * frac
    delta *= np.minimum(width*32, 1)[..., None]
    hue += .5 * delta[..., 0]
    sat = np.clip(sat * (1 + delta[..., 1]), 0, 1)
    light = np.clip(light + .5 * delta[..., 2], 0, 1)
    chroma = (1 - abs(2*light-1)) * sat
    result = np.empty_like(rgb)
    for i, offset in enumerate((0, 4, 2)):
        weight = np.clip(abs((hue + offset) % 6 - 3) - 1, 0, 1)
        result[..., i] = light + chroma * (weight - .5)
    return np.clip(result, 0, 1)


def white_balance(pixels, x, y):
    """Solve the two log gain differences used by engine._develop."""
    height, width = pixels.shape[:2]
    i, j = min(width-1, int(width*x)), min(height-1, int(height*y))
    sample = pixels[max(0, j-2):j+3, max(0, i-2):i+3]
    rgb = np.median(sample, axis=(0, 1))
    if min(rgb) <= 0 or max(rgb) >= 65535:
        raise ValueError(_("Choose a neutral patch without clipping."))
    r, g, b = np.log2(rgb)
    return tuple(round(float(np.clip(v, -100, 100))) for v in (80*(b-r), 200*(2*g-r-b)/3))
