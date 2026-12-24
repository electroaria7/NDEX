"""One development path for sensor previews, masters and Frame handoff."""

from __future__ import annotations

import hashlib
import math
import os
import struct
import tempfile
import zlib
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
import rawpy
from PIL import Image, ImageCms
from PySide6.QtCore import QFile, QIODevice
from PySide6.QtGui import QColorSpace, QImage

from ndex_common.raw_formats import is_raw_path
from ndex_raw import ai, color, detail, optics, profiles
from ndex_raw.equipment import Equipment


@dataclass(frozen=True)
class Edit:
    exposure: float = 0  # EV
    contrast: int = 0
    highlights: int = 0
    shadows: int = 0
    whites: int = 0
    blacks: int = 0
    warmth: int = 0  # Relative to camera WB, not a guessed Kelvin reading.
    tint: int = 0
    saturation: int = 0
    curve: tuple = color.FLAT
    hsl: tuple = color.NO_MIX
    angle: float = 0  # clockwise degrees
    crop: tuple[float, float, float, float] = (0, 0, 1, 1)  # normalized xywh
    profile: str = "neutral"
    calibration: profiles.Calibration | None = None
    distortion: bool = True
    vignetting: bool = True
    chromatic_aberration: bool = True
    axial_aberration: bool = True
    denoise: bool = True
    sharpen: bool = True
    ai_denoise: bool = False
    ai_amount: int | None = None  # Automatic per-shot mix when omitted.

    @property
    def standard_denoise(self):
        return self.denoise and not self.ai_denoise

    @property
    def lens_settings(self) -> tuple[bool, bool, bool, bool]:
        return self.distortion, self.vignetting, self.chromatic_aberration, self.axial_aberration

    def __post_init__(self):
        if self.profile not in ("neutral", "standard", "reference"):
            raise ValueError("Unknown colour profile")
        if self.profile == "reference":
            if not isinstance(self.calibration, profiles.Calibration):
                raise ValueError("Missing reference calibration")
        elif self.calibration is not None:
            raise ValueError("Unexpected reference calibration")
        color.validate(self.curve, self.hsl)
        for name, value in vars(self).items():
            if name in ("crop", "profile", "calibration", "curve", "hsl"):
                continue
            if name == "ai_amount":
                if value is not None and (type(value) is not int or not 0 <= value <= 100):
                    raise ValueError("Invalid AI amount")
                continue
            if name in ("distortion", "vignetting", "chromatic_aberration", "axial_aberration", "ai_denoise",
                        "denoise", "sharpen"):
                if type(value) is not bool:
                    raise ValueError(f"Invalid {name}")
                continue
            limit = {"exposure": 4, "angle": 45}.get(name, 100)
            if type(value) not in (int, float) or not -limit <= value <= limit:
                raise ValueError(f"Invalid {name}")
        x, y, w, h = self.crop
        if not all(type(v) in (int, float) and 0 <= v <= 1 for v in self.crop):
            raise ValueError("Invalid crop")
        if not w or not h or x + w > 1.000001 or y + h > 1.000001:
            raise ValueError("Crop outside image")


def decode(path: Path) -> np.ndarray:
    """Demosaic once at native resolution. LibRaw also applies EXIF orientation."""
    return decode_photo(path, metadata=False)[0]


def _linear(raw):
    return raw.postprocess(
        use_camera_wb=True, output_color=rawpy.ColorSpace.sRGB, output_bps=16,
        gamma=(1, 1), no_auto_bright=True, half_size=False,
        highlight_mode=rawpy.HighlightMode.ReconstructDefault,
    )


def decode_ai(path: Path, iso: int, progress=None) -> ai.Result:
    # Use a fresh sensor buffer. Original comparison and --original remain exact.
    with rawpy.imread(str(path)) as raw:
        amount, device = ai.apply(raw, iso, progress)
        return ai.Result(_linear(raw), amount, device)


def decode_photo(path: Path, *, metadata=True) -> tuple[np.ndarray, Equipment]:
    """Decode the image and capture its equipment before closing LibRaw."""
    if not is_raw_path(path):
        raise ValueError(f"Unsupported RAW extension: {path.suffix}")
    with rawpy.imread(str(path)) as raw:
        bayer = metadata and ai.supported(raw)
        pixels = _linear(raw)
        if not metadata:
            return pixels, Equipment()
        equipment = _equipment(path, raw)
    return pixels, replace(equipment, bayer=bayer, optics=optics.refine_tca(pixels, equipment.optics))


def read_equipment(path):
    with rawpy.imread(str(path)) as raw:
        return replace(_equipment(path, raw), bayer=ai.supported(raw))


def _equipment(path, raw):
    # Older profiles used a sensor fingerprint, without EXIF.
    matrix = raw.rgb_xyz_matrix
    key = ""
    if np.any(matrix):
        sensor = f"{path.suffix.lower()} {raw.sizes.raw_width} {raw.sizes.raw_height}"
        key = hashlib.sha256(sensor.encode() + matrix.tobytes()).hexdigest()
    equipment = Equipment.from_raw(path, raw, key)
    return equipment


def preview_source(linear: np.ndarray, max_edge: int = 1600) -> np.ndarray:
    """Reduce the same linear 16-bit data used for export, before tone mapping."""
    h, w = linear.shape[:2]
    if max(w, h) <= max_edge:
        return linear
    scale = max_edge / max(w, h)
    size = max(1, round(w * scale)), max(1, round(h * scale))
    out = np.empty((size[1], size[0], 3), dtype=np.uint16)
    for c in range(3):
        plane = Image.fromarray(linear[:, :, c]).resize(size, Image.Resampling.BOX)
        out[:, :, c] = np.asarray(plane)
    return out


def _geometry(linear: np.ndarray, edit: Edit) -> np.ndarray:
    height, width = linear.shape[:2]
    x, y, w, h = edit.crop
    left, top = min(width - 1, round(x * width)), min(height - 1, round(y * height))
    cw = min(width - left, max(1, round(w * width)))
    ch = min(height - top, max(1, round(h * height)))
    if not edit.angle:
        return linear[top:top + ch, left:left + cw]

    a = math.radians(edit.angle)
    scale = math.cos(a) + abs(math.sin(a)) * max(height / width, width / height)
    c, s = math.cos(a) / scale, math.sin(a) / scale
    dx, dy = left - width / 2, top - height / 2
    # Pillow takes the inverse mapping from cropped output pixels to the source.
    matrix = (c, s, width/2 + c*dx + s*dy, -s, c, height/2 - s*dx + c*dy)
    # Preserve floating point highlight headroom from the optical pass.
    result = np.empty((ch, cw, 3), dtype=linear.dtype)
    for i in range(3):
        plane = Image.fromarray(linear[:, :, i]).convert("F")
        plane = plane.transform((cw, ch), Image.Transform.AFFINE, matrix, Image.Resampling.BICUBIC)
        upper = None if linear.dtype == np.float32 else 65535
        result[:, :, i] = np.clip(np.asarray(plane), 0, upper)
    return result


def _develop(rgb: np.ndarray, edit: Edit) -> np.ndarray:
    """Process in float32 linear sRGB. Encode to display sRGB only at the end."""
    warmth, tint = edit.warmth / 160, edit.tint / 200
    gains = np.exp2(np.array([warmth + tint/2, -tint, -warmth + tint/2], dtype=np.float32))
    rgb *= gains * (2.0 ** edit.exposure / 65535)
    luma = rgb[..., 0]*0.2126 + rgb[..., 1]*0.7152 + rgb[..., 2]*0.0722
    # Localize the tone controls in luminance, not in three independent RGB curves.
    t = np.sqrt(np.clip(luma, 0, 1))
    dark = 1 - t
    ev = (edit.shadows * 6 * dark**2 * t + edit.highlights * 6 * t**2 * dark
          + edit.whites * t**4 + edit.blacks * dark**4) / 60
    if edit.contrast:
        ev += (edit.contrast / 220) * np.log2(np.maximum(luma, 0.0001) / 0.18)
    if edit.saturation and edit.calibration is None:
        rgb -= luma[:, :, None]
        rgb *= 1 + edit.saturation / 100
        rgb += luma[:, :, None]
    rgb *= np.exp2(ev)[:, :, None]
    if edit.profile != "neutral":
        rgb = profiles.standard(rgb)
        if edit.saturation == -100 and edit.calibration is None:
            rgb[:] = rgb[..., 1:2]
    np.clip(rgb, 0, 1, out=rgb)
    # IEC sRGB transfer function.
    srgb = np.where(rgb <= .0031308, rgb * 12.92, 1.055 * np.power(rgb, 1 / 2.4) - .055)
    if edit.calibration is not None:
        srgb = edit.calibration.apply(srgb)
        # A saved colour correction must not add a cast to the B&W preset.
        if edit.saturation:
            grey = srgb @ np.array([.2126, .7152, .0722], np.float32)
            srgb = grey[..., None] + (srgb - grey[..., None]) * (1 + edit.saturation/100)
            np.clip(srgb, 0, 1, out=srgb)
    return color.apply(srgb, edit.curve, edit.hsl)


def source_pixels(linear, edit, neural):
    if not edit.ai_denoise:
        return linear
    if neural is None:
        raise ValueError("Missing AI denoise result")
    amount = neural.amount if edit.ai_amount is None else edit.ai_amount
    return ai.mix(linear, neural.pixels, amount)


def sample_wb(linear, edit, lens, noise, neural, x, y):
    corrected = _corrected(linear, edit, lens, 0, noise, neural)
    return color.white_balance(_geometry(corrected, edit), x, y)


def render(linear: np.ndarray, edit: Edit, *, bits: int = 8, lens: optics.LensProfile = optics.LensProfile(),
           iso: int = 0, noise: detail.Noise | None = None, neural: ai.Result | None = None) -> np.ndarray:
    return render_corrected(_corrected(linear, edit, lens, iso, noise, neural), edit, bits=bits)


def _corrected(linear, edit, lens, iso, noise, neural):
    corrected = optics.correct(source_pixels(linear, edit, neural), lens, *edit.lens_settings)
    if edit.standard_denoise or edit.sharpen:
        corrected = detail.apply(corrected, denoise=edit.standard_denoise, sharpen=edit.sharpen,
                                 noise=noise or detail.measure(linear, iso))
    return corrected


def render_corrected(corrected: np.ndarray, edit: Edit, *, bits: int = 8) -> np.ndarray:
    """Bound float working memory even when exporting a large full-frame image."""
    if bits not in (8, 16):
        raise ValueError("Output depth must be 8 or 16")
    pixels = _geometry(corrected, edit)
    out = np.empty(pixels.shape, dtype=np.uint8 if bits == 8 else np.uint16)
    for y in range(0, len(pixels), 128):
        block = _develop(pixels[y:y + 128].astype(np.float32), edit)
        out[y:y + 128] = np.rint(block * ((1 << bits) - 1))
    return out


def match_reference(preview: np.ndarray, path: Path, lens=optics.LensProfile(),
                    edit=Edit(), noise=None, neural=None) -> tuple[profiles.Calibration, float, float]:
    # Match the current optical geometry without baking slider edits into the profile.
    base = Edit(profile="standard", distortion=edit.distortion, vignetting=edit.vignetting,
                chromatic_aberration=edit.chromatic_aberration, axial_aberration=edit.axial_aberration,
                denoise=edit.denoise, sharpen=edit.sharpen, ai_denoise=edit.ai_denoise, ai_amount=edit.ai_amount)
    return profiles.fit_reference(render(preview, base, bits=16, lens=lens, noise=noise, neural=neural), path)


def as_qimage(pixels: np.ndarray) -> QImage:
    """Copy the buffer so Qt can keep displaying it after a worker returns."""
    h, w = pixels.shape[:2]
    image = QImage(pixels.data, w, h, pixels.strides[0], QImage.Format.Format_RGB888).copy()
    image.setColorSpace(QColorSpace(QColorSpace.NamedColorSpace.SRgb))
    return image


def _save_png(image: QImage, path: Path, exif: bytes) -> None:
    if not exif:
        if not image.save(str(path), "PNG"):
            raise OSError(f"Could not write 16-bit PNG: {path}")
        return
    # PNG eXIf carries just the TIFF body. Reserve its space before encoding
    # so only the signature and fixed-size IHDR must move, even on large RAWs.
    body = b"eXIf" + exif[6:]
    chunk = struct.pack(">I", len(body) - 4) + body + struct.pack(">I", zlib.crc32(body))
    file = QFile(str(path))
    if not file.open(QIODevice.ReadWrite | QIODevice.Truncate):
        raise OSError(file.errorString())
    try:
        if file.write(bytes(len(chunk))) != len(chunk) or not image.save(file, "PNG") or not file.seek(len(chunk)):
            raise OSError(f"Could not encode 16-bit PNG: {path}")
        header = bytes(file.read(33))
        if len(header) != 33 or header[12:16] != b"IHDR":
            raise OSError("Invalid PNG header")
        if not file.seek(0) or file.write(header + chunk) != len(header) + len(chunk) or not file.flush():
            raise OSError(file.errorString())
    finally:
        file.close()


def _encode(pixels: np.ndarray, path: Path, exif: bytes = b"", quality=97) -> None:
    if pixels.dtype == np.uint8:
        profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
        Image.fromarray(pixels).save(path, format="JPEG", quality=quality, subsampling=0, icc_profile=profile, exif=exif)
    else:
        h, w = pixels.shape[:2]
        rgba = np.empty((h, w, 4), dtype=np.uint16)
        rgba[:, :, :3] = pixels
        rgba[:, :, 3] = 65535
        image = QImage(rgba.data, w, h, rgba.strides[0], QImage.Format.Format_RGBX64)
        image.setColorSpace(QColorSpace(QColorSpace.NamedColorSpace.SRgb))
        _save_png(image, path, exif)


def export(linear: np.ndarray, edit: Edit, destination: Path, equipment: Equipment = Equipment(),
           neural: ai.Result | None = None, *, quality=97, edge=0, check=None) -> Path:
    """Commit exactly once, never replacing a RAW, another master or an existing link."""
    ext = destination.suffix.lower()
    if ext not in {".jpg", ".jpeg", ".png"}:
        raise ValueError("Choose .png (16-bit) or .jpg (8-bit)")
    if destination.exists():
        raise FileExistsError(str(destination))
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=destination.parent, suffix=".ndex_tmp")
    os.close(fd)
    temporary = Path(name)
    try:
        pixels = render(linear, edit, bits=16 if ext == ".png" else 8, lens=equipment.optics,
                        iso=equipment.iso, neural=neural)
        if check:
            check()
        if edge and max(pixels.shape[:2]) > edge:
            if pixels.dtype == np.uint16:
                pixels = preview_source(pixels, edge)
            else:
                resized = Image.fromarray(pixels)
                resized.thumbnail((edge, edge), Image.Resampling.LANCZOS)
                pixels = np.asarray(resized)
        _encode(pixels, temporary, equipment.exif(), quality)
        if check:
            check()
        if os.name == "nt":
            os.rename(temporary, destination)
        else:
            os.link(temporary, destination)
        return destination
    finally:
        temporary.unlink(missing_ok=True)
