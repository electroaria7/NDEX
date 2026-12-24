"""Run with python -m ndex_raw.tests.smoke_packaged [PROGRAM] after PyInstaller."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image
from PySide6.QtGui import QImage

from ndex_raw.engine import Edit, decode, decode_ai, decode_photo, export, render
from ndex_raw.equipment import Equipment
from ndex_raw.recipes import recipe_path, save_default, save_recipe
from ndex_raw.tests.sensor import write_dng


def main():
    exe = (Path(sys.argv[1]).resolve() if len(sys.argv) > 1
           else Path(__file__).resolve().parents[1] / "dist" / "NDEX_RAW.exe")
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        os.environ["LOCALAPPDATA"] = str(root)
        source = root / "RAW 원본.dng"
        destination = root / "developed.png"
        write_dng(source, lens="NDEX 24-70mm", focal=42)
        original = source.read_bytes()
        save_recipe(recipe_path(source), Edit(exposure=.4, angle=1.5, crop=(0, 0, .5, .5)))
        reference = export(decode(source), Edit(profile="standard", exposure=-.6), root / "reference.png")
        subprocess.run([exe, "--source", source, "--reference", reference, "--export", destination],
                       check=True, timeout=60, cwd=root)
        if source.read_bytes() != original or destination.read_bytes()[24] != 16:
            raise RuntimeError("Source changed or master is not 16-bit")
        with Image.open(destination) as image:
            image.load()
            if image.size != (64, 48) or not image.info.get("icc_profile"):
                raise RuntimeError("Incorrect crop or missing ICC profile")
            tags = image.getexif()
            lens = tags.get_ifd(34665)
            if tags.get(272) != "Test sensor" or lens.get(42036) != "NDEX 24-70mm" or lens.get(37386) != 42:
                raise RuntimeError("The packaged EXIF reader or writer is missing")
        other = root / "zoom.dng"
        write_dng(other, lens="NDEX 24-70mm", focal=70, aperture=8)
        gear = Equipment(make="NDEX", model="Test sensor", lens_model="NDEX 24-70mm")
        save_default(gear.lens_key, Edit(profile="standard"))
        automatic = root / "automatic.png"
        subprocess.run([exe, "--source", other, "--export", automatic], check=True, timeout=60, cwd=root)
        expected = render(decode(other), Edit(profile="standard"))
        with Image.open(automatic) as image:
            color = image.convert("RGB").getpixel((28, 32))
            if any(abs(int(a)-int(b)) > 1 for a, b in zip(color, expected[32, 28])):
                raise RuntimeError("The packaged editor did not apply the lens default")
            if image.getexif().get_ifd(34665).get(37386) != 70:
                raise RuntimeError("The output reused another photo's focal length")
        optical = root / "lens.dng"
        write_dng(optical, make="Canon", model="Canon EOS R", lens="EF24-70mm f/2.8L II USM", focal=24)
        data, equipment = decode_photo(optical)
        if not (equipment.optics.distortion and equipment.optics.vignetting and equipment.optics.chromatic_aberration):
            raise RuntimeError("Missing Lensfun calibration on build machine")
        corrected = root / "corrected.png"
        subprocess.run([exe, "--source", optical, "--export", corrected], check=True, timeout=60, cwd=root)
        expected = render(data, Edit(), lens=equipment.optics, bits=16)
        without_ca = render(data, Edit(chromatic_aberration=False), lens=equipment.optics, bits=16)
        image = QImage(str(corrected)).convertToFormat(QImage.Format_RGBA64)
        pixels = np.frombuffer(image.bits(), np.uint16).reshape(96, 128, 4)[..., :3]
        if np.array_equal(expected, without_ca) or not np.array_equal(expected, pixels):
            raise RuntimeError("Packaged Lensfun database or per-channel rendering does not match")
        fringes = root / "axial.dng"
        write_dng(fringes, fringes=True)
        data = decode(fringes)
        expected = render(data, Edit(), bits=16)
        disabled = render(data, Edit(axial_aberration=False), bits=16)
        if np.array_equal(expected, disabled):
            raise RuntimeError("Missing axial aberration test signal")
        for name, flags, target in (("auto", [], expected), ("off", ["--no-loca"], disabled)):
            out = root / f"axial-{name}.png"
            subprocess.run([exe, "--source", fringes, "--export", out, *flags], check=True, timeout=60, cwd=root)
            image = QImage(str(out)).convertToFormat(QImage.Format_RGBA64)
            pixels = np.frombuffer(image.bits(), np.uint16).reshape(96, 128, 4)[..., :3]
            if not np.array_equal(pixels, target):
                raise RuntimeError(f"Packaged axial correction failed ({name})")
        noisy = root / "high-iso.dng"
        write_dng(noisy, iso=6400, noisy=True)
        data, equipment = decode_photo(noisy)
        if equipment.iso != 6400:
            raise RuntimeError("Missing test ISO")
        expected = render(data, Edit(), bits=16, iso=6400)
        disabled = render(data, Edit(denoise=False, sharpen=False), bits=16, iso=6400)
        if np.array_equal(expected, disabled):
            raise RuntimeError("Missing detail test signal")
        ai_master = root / "ai.png"
        neural = decode_ai(noisy, equipment.iso)
        enhanced = render(data, Edit(ai_denoise=True, ai_amount=80), bits=16, iso=6400, neural=neural)
        subprocess.run([exe, "--source", noisy, "--export", ai_master, "--ai-denoise", "80"],
                       check=True, timeout=90, cwd=root)
        image = QImage(str(ai_master)).convertToFormat(QImage.Format_RGBA64)
        actual = np.frombuffer(image.bits(), np.uint16).reshape(96, 128, 4)[..., :3]
        if np.array_equal(expected, enhanced) or not np.array_equal(actual, enhanced):
            raise RuntimeError("Packaged AI denoise failed")
        for name, flags, target in (("auto", [], expected), ("off", ["--no-denoise", "--no-sharpen"], disabled)):
            out = root / f"detail-{name}.png"
            subprocess.run([exe, "--source", noisy, "--export", out, *flags], check=True, timeout=60, cwd=root)
            image = QImage(str(out)).convertToFormat(QImage.Format_RGBA64)
            pixels = np.frombuffer(image.bits(), np.uint16).reshape(96, 128, 4)[..., :3]
            if not np.array_equal(pixels, target):
                raise RuntimeError(f"Packaged detail correction failed ({name})")
            with Image.open(out) as master:
                if master.getexif().get_ifd(34665).get(34855) != 6400:
                    raise RuntimeError("Missing output ISO")
        folder = root / "batch"
        subprocess.run([exe, source, other, "--batch", folder, "--format", "jpg",
                        "--quality", "82", "--long-edge", "56"], check=True, timeout=60, cwd=root)
        if len(list(folder.glob("*.jpg"))) != 2 or source.read_bytes() != original:
            raise RuntimeError("Packaged batch failed or changed its source")
        for output in folder.glob("*.jpg"):
            with Image.open(output) as image:
                if image.size != (56, 42):
                    raise RuntimeError("Incorrect batch size")
    print("NDEX RAW packaged smoke passed")


if __name__ == "__main__":
    main()
