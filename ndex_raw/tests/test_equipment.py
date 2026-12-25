from __future__ import annotations

from dataclasses import replace
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image
from PySide6.QtGui import QImage

from ndex_raw import engine
from ndex_raw.engine import Edit
from ndex_raw.equipment import Equipment
from ndex_raw.main import main
from ndex_raw.recipes import (
    camera_profile_path, equipment_default, initial_edit, recipe_path, save_default, save_recipe,
)
from ndex_raw.tests.sensor import needs_exiftool, write_dng


class EquipmentTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        env = patch.dict(os.environ, LOCALAPPDATA=folder.name)
        env.start()
        self.addCleanup(env.stop)
        self.gear = Equipment(make="Sony", model="ILCE-6600", lens_model="Zoom 18-50mm",
                              focal_length=22, aperture=4, legacy_key="old-sensor-id")

    def test_profile_priority_and_independence_from_exposure_and_zoom(self):
        shot = self.root / "recipe.json"
        gear = self.gear
        alt = replace(gear, make="SONY", model="  ilce-6600  ", lens_model="ZOOM  18-50mm",
                      focal_length=50, aperture=11)
        self.assertEqual(gear.lens_key, alt.lens_key)
        self.assertNotEqual(gear.lens_key, replace(alt, model="ILCE-7M4").lens_key)
        self.assertFalse(replace(gear, model="").lens_key)
        self.assertFalse(replace(gear, lens_model="").lens_key)
        save_recipe(camera_profile_path(gear.legacy_key), Edit(profile="standard", exposure=1))
        self.assertEqual(initial_edit(shot, gear)[:2], (Edit(profile="standard"), "legacy"))
        save_default(gear.camera_key, Edit())
        self.assertEqual(initial_edit(shot, gear)[:2], (Edit(), "camera"))
        save_default(gear.lens_key, Edit(profile="standard", exposure=2, angle=20, crop=(0, 0, .3, .3)))
        self.assertEqual(initial_edit(shot, alt)[:2], (Edit(profile="standard"), "lens"))
        for lens in ("Prime 50mm", ""):
            self.assertEqual(initial_edit(shot, replace(alt, lens_model=lens))[:2], (Edit(), "camera"))
        save_recipe(shot, Edit())
        self.assertEqual(initial_edit(shot, alt)[:2], (Edit(), "photo"))
        save_recipe(shot, Edit(exposure=1.2))
        self.assertEqual(initial_edit(shot, alt)[:2], (Edit(exposure=1.2), "photo"))

    def test_corrupt_shared_defaults_do_not_break_photo_or_camera_fallback(self):
        gear = self.gear
        save_default(gear.camera_key, Edit(profile="standard"))
        camera_profile_path(gear.lens_key).write_text("broken")
        self.assertEqual(equipment_default(gear), (Edit(profile="standard"), "camera"))
        camera_profile_path(gear.camera_key).write_text("broken")
        self.assertEqual(equipment_default(gear), (Edit(), ""))

    def test_ambiguous_lens_is_never_a_lens_key(self):
        for name in ("Unknown 70-300mm", "Manual Lens No CPU", "Lens A or Lens B", "0mm f/0", "n/a", "0"):
            with patch("ndex_raw.equipment._read_tags", return_value={"Model": "Body", "LensID": name}):
                eq = Equipment.from_raw(self.root / "test.CR3", None, "")
                self.assertFalse(eq.lens_key, name)
                self.assertTrue(eq.camera_key)
        with patch("ndex_raw.equipment._read_tags", return_value={}):
            self.assertEqual(Equipment.from_raw(self.root / "test.CR3", None, ""), Equipment())

    def test_optional_libraw_fields_cannot_block_valid_exif(self):
        class BrokenMetadata:
            @property
            def lens(self):
                raise ValueError("invalid lens string")

            @property
            def other(self):
                raise OverflowError("invalid timestamp")

        tags = {"Model": "Body", "LensModel": "Prime 50mm", "FocalLength": 50, "FNumber": 2}
        with patch("ndex_raw.equipment._read_tags", return_value=tags):
            gear = Equipment.from_raw(self.root / "test.dng", BrokenMetadata(), "")
        self.assertTrue(gear.lens_key)
        self.assertEqual((gear.focal_length, gear.aperture), (50, 2))

    @needs_exiftool
    def test_camera_lens_and_shot_values_survive_both_encoders_without_private_metadata(self):
        original = self.root / "카메라 원본.dng"
        write_dng(original, lens="Zoom 24-70mm", focal=35, aperture=2.8)
        before = original.read_bytes()
        pixels, gear = engine.decode_photo(original)
        self.assertEqual(gear.model, "Test sensor")
        self.assertEqual(gear.lens_model, "Zoom 24-70mm")
        edit = Edit(angle=2, crop=(0, 0, .5, 1))
        for suffix in (".jpg", ".png"):
            path = self.root / ("보정" + suffix)
            engine.export(pixels, edit, path, gear)
            with Image.open(path) as image:
                self.assertEqual(image.size, (64, 96))
                self.assertTrue(image.info["icc_profile"])
                exif = image.getexif()
                self.assertEqual((exif[271], exif[272]), ("NDEX", "Test sensor"))
                lens = exif.get_ifd(34665)
                self.assertEqual(lens[42036], "Zoom 24-70mm")
                self.assertEqual(lens[37386], 35)
                self.assertAlmostEqual(float(lens[33437]), 2.8)
                self.assertNotIn(42033, lens)
                self.assertNotIn(34853, exif)
                self.assertNotIn(274, exif)
            if suffix == ".png":
                image = QImage(str(path)).convertToFormat(QImage.Format_RGBA64)
                data = np.frombuffer(image.bits(), np.uint16).reshape(96, 64, 4)
                np.testing.assert_array_equal(data[:, :, :3], engine.render(pixels, edit, bits=16))
        self.assertEqual(original.read_bytes(), before)

    @needs_exiftool
    def test_cli_uses_correct_profile_and_respects_original_and_manual_overrides(self):
        path = self.root / "camera.dng"
        write_dng(path, lens="NDEX prime")
        pixels, gear = engine.decode_photo(path)
        save_default(gear.lens_key, Edit(profile="standard"))
        for label, options, expected in (("auto", [], Edit(profile="standard")),
                                         ("original", ["--original"], Edit(denoise=False, sharpen=False)),
                                         ("manual", ["--profile", "neutral"], Edit())):
            out = self.root / (label + ".png")
            self.assertEqual(main(["--source", str(path), "--export", str(out)] + options), 0)
            with Image.open(out) as master:
                np.testing.assert_allclose(np.asarray(master.convert("RGB")), engine.render(pixels, expected), atol=1)
        self.assertFalse(recipe_path(path).exists())
