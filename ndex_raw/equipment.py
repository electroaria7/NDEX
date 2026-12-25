"""Read camera and lens tags once. Only explicitly allowed tags leave the editor."""

from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import unicodedata
from dataclasses import dataclass, field, replace
from fractions import Fraction

from PIL import ExifTags, Image
from PIL.TiffImagePlugin import IFDRational

from ndex_common.osenv import EXIFTOOL_NAME
from ndex_raw.optics import LensProfile, find_profile


def exiftool() -> Path | None:
    # In a frozen app __file__ is inside the bundle. Never look up an executable
    # in a photo directory or load a user-supplied ExifTool config.
    tool = Path(__file__).resolve().parents[1] / "vendor" / "exiftool" / EXIFTOOL_NAME
    if os.name != "nt" and not tool.is_file():
        installed = shutil.which("exiftool")
        if not installed:
            return None
        tool = Path(installed)
    return tool if tool.is_file() else None


def _read_tags(path: Path) -> dict:
    tool = exiftool()
    name = str(path.resolve())
    if not tool or "\n" in name or "\r" in name:
        return {}
    args = [
        str(tool), "-config", "", "-charset", "filename=utf8", "-j",
        "-EXIF:Make", "-EXIF:Model", "-LensMake", "-LensModel", "-Composite:LensID",
        "-EXIF:LensInfo#", "-EXIF:FocalLength#", "-EXIF:FNumber#", "-EXIF:ISO#",
        "-EXIF:FocalLengthIn35mmFormat#", "-EXIF:SubjectDistance#",
        "-EXIF:ExposureTime#", "-EXIF:DateTimeOriginal", "-EXIF:SubSecTimeOriginal", "-EXIF:OffsetTimeOriginal",
        "-SubIFD:DistortionCorrParams#", "-SubIFD:VignettingCorrParams#",
        "-SubIFD:ChromaticAberrationCorrParams#", "-@", "-",
    ]
    try:
        result = subprocess.run(args, input=(name + "\n").encode("utf-8"),
                                capture_output=True, timeout=10, check=False,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        records = json.loads(result.stdout)
        if isinstance(records, list) and records and isinstance(records[0], dict):
            return records[0]
    except (OSError, subprocess.SubprocessError, ValueError):
        pass
    return {}


def _text(value) -> str:
    if not isinstance(value, str):
        return ""
    name = " ".join(value.replace("\0", "").split())
    if not name or len(name) > 200 or name.casefold() in {"unknown", "none", "null", "n/a", "manual", "mf"}:
        return ""
    return name if any(c.isalpha() for c in name) else ""


def _lens(value) -> str:
    name = _text(value)
    # A maker-note code can stand for several third-party lenses. Never
    # register that list or a generic marker as a distinct lens model.
    if re.search(r"^unknown|^0mm\b|^manual lens|no cpu|no lens|\bor\b|^lens id\b", name, re.I):
        return ""
    return name


def _positive(value) -> float:
    try:
        number = float(value)
    except (ValueError, TypeError, OverflowError):
        return 0
    return round(number, 4) if math.isfinite(number) and 0 < number < 65536 else 0


def _iso(value) -> int:
    try:
        number = round(float(value))
    except (ValueError, TypeError, OverflowError):
        return 0
    # 65535 is the EXIF short field's overflow marker.
    return number if 0 < number < 10_000_000 and number != 65535 else 0


def _match(pattern, value) -> str:
    text = str(value).strip() if isinstance(value, (str, int)) and not isinstance(value, bool) else ""
    return text if re.fullmatch(pattern, text) else ""


def _raw_metadata(raw, field):
    # LibRaw's optional fields can fail to decode (e.g. a malformed timestamp
    # in "other") even when the image and its standard EXIF are readable.
    try:
        return getattr(raw, field, None)
    except (OSError, OverflowError, ValueError):
        return None


def _key(*values: str) -> str:
    parts = [unicodedata.normalize("NFKC", " ".join(v.split())).casefold() for v in values]
    return hashlib.sha256("\0".join(parts).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Equipment:
    make: str = ""
    model: str = ""
    lens_make: str = ""
    lens_model: str = ""
    focal_length: float = 0
    aperture: float = 0
    equivalent_35mm: int = 0
    lens_info: tuple[float, ...] = ()
    legacy_key: str = ""
    optics: LensProfile = field(default=LensProfile(), repr=False)
    iso: int = 0
    bayer: bool = False
    exposure: float = 0  # shutter time in seconds
    taken: str = ""  # camera clock, "YYYY:MM:DD HH:MM:SS"
    subsecond: str = ""
    offset: str = ""  # "+09:00" when the camera recorded its time zone

    @property
    def camera_key(self) -> str:
        return _key("camera", self.make, self.model) if self.model else ""

    @property
    def lens_key(self) -> str:
        if not self.camera_key or not self.lens_model:
            return ""
        return _key("lens", self.camera_key, self.lens_make, self.lens_model)

    @classmethod
    def from_raw(cls, path, raw, legacy_key):
        tags = _read_tags(path)
        lens = _raw_metadata(raw, "lens")
        other = _raw_metadata(raw, "other")
        spec = tuple(_positive(n) for n in str(tags.get("LensInfo", "")).split())
        if len(spec) != 4 or not 0 < spec[0] <= spec[1]:
            spec = ()
        gear = cls(
            make=_text(tags.get("Make")),
            model=_text(tags.get("Model")),
            lens_make=_text(tags.get("LensMake")) or _text(getattr(lens, "make", None)),
            lens_model=(_lens(tags.get("LensModel")) or _lens(getattr(lens, "model", None))
                        or _lens(tags.get("LensID"))),
            focal_length=_positive(tags.get("FocalLength")) or _positive(getattr(other, "focal_length", 0)),
            aperture=_positive(tags.get("FNumber")) or _positive(getattr(other, "aperture", 0)),
            iso=_iso(tags.get("ISO")) or _iso(getattr(other, "iso_speed", 0)),
            equivalent_35mm=int(_positive(tags.get("FocalLengthIn35mmFormat"))),
            lens_info=spec, legacy_key=legacy_key,
            exposure=_positive(tags.get("ExposureTime")) or _positive(getattr(other, "shutter", 0)),
            taken=_match(r"(?!0000)\d{4}:\d\d:\d\d \d\d:\d\d:\d\d", tags.get("DateTimeOriginal")),
            subsecond=_match(r"\d{1,6}", tags.get("SubSecTimeOriginal")),
            offset=_match(r"[+-]\d\d:\d\d", tags.get("OffsetTimeOriginal")),
        )
        arw = path.suffix.casefold() == ".arw"
        return replace(gear, optics=find_profile(
            gear, distance=_positive(tags.get("SubjectDistance")),
            sony_distortion=tags.get("DistortionCorrParams") if arw else "",
            sony_vignetting=tags.get("VignettingCorrParams") if arw else "",
            sony_tca=tags.get("ChromaticAberrationCorrParams") if arw else "",
        ))

    def exif(self) -> bytes:
        # Construct a clean EXIF tree. Orientation has already been applied to
        # the pixels. GPS, serial numbers, thumbnails and maker notes stay out.
        # Capture time and shutter speed are kept, as a camera JPEG would.
        tags = ExifTags.Base
        data = Image.Exif()
        if self.make:
            data[tags.Make] = self.make
        if self.model:
            data[tags.Model] = self.model
        detail = {}
        if self.lens_make:
            detail[tags.LensMake] = self.lens_make
        if self.lens_model:
            detail[tags.LensModel] = self.lens_model
        if self.focal_length:
            detail[tags.FocalLength] = IFDRational(self.focal_length)
        if self.aperture:
            detail[tags.FNumber] = IFDRational(self.aperture)
        if 0 < self.iso < 65535:
            detail[tags.ISOSpeedRatings] = self.iso
        if self.equivalent_35mm:
            detail[tags.FocalLengthIn35mmFilm] = self.equivalent_35mm
        if self.lens_info:
            detail[tags.LensSpecification] = tuple(IFDRational(n) for n in self.lens_info)
        if self.exposure:
            shutter = Fraction(self.exposure).limit_denominator(64000)
            detail[tags.ExposureTime] = IFDRational(shutter.numerator, shutter.denominator)
        if self.taken:
            # Galleries sort by this; without it an export is dated by its file time.
            detail[tags.DateTimeOriginal] = self.taken
            if self.subsecond:
                detail[tags.SubsecTimeOriginal] = self.subsecond
            if self.offset:
                detail[tags.OffsetTimeOriginal] = self.offset
        if detail:
            data[tags.ExifOffset] = detail
        return data.tobytes() if data else b""
