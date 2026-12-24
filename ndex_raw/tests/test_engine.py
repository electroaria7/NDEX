from __future__ import annotations

import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image
from PySide6.QtGui import QImage
import rawpy

from ndex_raw import engine
from ndex_raw.engine import Edit
from ndex_raw.main import main
from ndex_raw.recipes import legacy_path, read_recipe, recipe_path, save_recipe
from ndex_raw.tests.sensor import write_dng


class DevelopmentTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        env = patch.dict(os.environ, LOCALAPPDATA=str(self.root))
        env.start()
        self.addCleanup(env.stop)
        self.source = self.root / "촬영 원본.DNG"
        write_dng(self.source)

    def test_demosaic_an_actual_cfa_with_no_embedded_preview(self):
        data = engine.decode(self.source)
        self.assertEqual(data.shape, (96, 128, 3))
        self.assertEqual(data.dtype, np.uint16)
        self.assertGreater(len(np.unique(data)), 256)
        self.assertGreater(data[:, -10:].mean(), data[:, :10].mean())
        small = engine.preview_source(data, 64)
        self.assertEqual(small.shape, (48, 64, 3))
        self.assertEqual(small.dtype, np.uint16)

    def test_direct_full_resolution_linear_decode_only(self):
        with patch.object(rawpy, "imread") as open_raw:
            raw = open_raw.return_value.__enter__.return_value
            raw.rgb_xyz_matrix = np.eye(3, dtype=np.float32)
            engine.decode(self.source)
            raw.extract_thumb.assert_not_called()
            options = raw.postprocess.call_args.kwargs
            self.assertEqual(options["output_bps"], 16)
            self.assertEqual(options["output_color"], rawpy.ColorSpace.sRGB)
            self.assertEqual(options["gamma"], (1, 1))
            self.assertTrue(options["use_camera_wb"])
            self.assertTrue(options["no_auto_bright"])
            self.assertFalse(options["half_size"])

    def test_no_jpeg_fallback_even_with_raw_extension(self):
        jpeg = self.root / "fake.jpg"
        Image.new("RGB", (100, 100)).save(jpeg)
        with self.assertRaises(ValueError):
            engine.decode(jpeg)
        jpeg.replace(self.source)
        with self.assertRaises(rawpy.LibRawError):
            engine.decode(self.source)

    def test_float_edits_share_transfer_curve_and_preserve_source(self):
        data = np.full((256, 128, 3), 11796, dtype=np.uint16)
        original = data.copy()
        neutral = engine.render(data, Edit())
        self.assertEqual(int(neutral[0, 0, 0]), 118)  # linear 18% grey in sRGB
        edit = Edit(exposure=1, warmth=35, tint=-5, highlights=-25, contrast=10)
        full = engine.render(data, edit, bits=16)
        self.assertGreater(full[0, 0, 0], full[0, 0, 2])
        small = engine.render(engine.preview_source(data, 64), edit)
        np.testing.assert_allclose(small, full[::4, ::4] / 257, atol=.51)
        np.testing.assert_array_equal(original, data)

    def test_level_and_crop_preserve_filled_edges_in_portrait_and_landscape(self):
        for shape in ((128, 96, 3), (96, 128, 3)):
            data = np.full(shape, 20000, dtype=np.uint16)
            for angle in (-45, -2.5, 0, 10, 45):
                result = engine.render(data, Edit(angle=angle, crop=(.25, 0, .5, 1)))
                self.assertEqual(result.shape, (shape[0], shape[1]//2, 3))
                self.assertGreater(result.min(), 145)

    def test_png_keeps_16_bit_color_and_matches_preview_at_same_size(self):
        data = engine.decode(self.source)
        edit = Edit(exposure=.6, angle=2.5, shadows=10, warmth=-12,
                    saturation=18, crop=(.02, .1, .85, .75))
        target = engine.export(data, edit, self.root / "developed.png")
        image = QImage(str(target)).convertToFormat(QImage.Format_RGBA64)
        pixels = np.frombuffer(image.bits(), dtype=np.uint16).reshape(image.height(), image.width(), 4)
        rgb = pixels[:, :, :3]
        np.testing.assert_array_equal(rgb, engine.render(data, edit, bits=16))
        np.testing.assert_allclose(rgb / 257, engine.render(data, edit), atol=.51)

    def test_export_with_saved_edit_and_full_resolution_original(self):
        before = self.source.read_bytes()
        edit = Edit(crop=(.25, .25, .5, .5), saturation=-100, angle=-3)
        save_recipe(recipe_path(self.source), edit)
        self.assertEqual(read_recipe(recipe_path(self.source)), edit)
        png, jpg = self.root / "완료.png", self.root / "master.jpg"
        args = ["--source", str(self.source), "--export"]
        self.assertEqual(main(args + [str(png)]), 0)
        self.assertEqual(png.read_bytes()[24], 16)
        with Image.open(png) as master:
            self.assertEqual(master.size, (64, 48))
            self.assertTrue(master.info["icc_profile"])
            self.assertEqual(len(set(master.convert("RGB").getpixel((15, 15)))), 1)
        self.assertEqual(main(args + [str(jpg), "--original"]), 0)
        with Image.open(jpg) as original:
            self.assertEqual(original.size, (128, 96))
            self.assertTrue(original.info["icc_profile"])
        self.assertEqual(self.source.read_bytes(), before)
        self.assertFalse(self.source.with_suffix(".xmp").exists())

    def test_no_overwrite_or_partial_file_on_error(self):
        data = np.zeros((2, 3, 3), dtype=np.uint16)
        path = self.root / "master.png"
        path.write_bytes(b"keep")
        with self.assertRaises(FileExistsError):
            engine.export(data, Edit(), path)
        self.assertEqual(path.read_bytes(), b"keep")
        with self.assertRaises(ValueError):
            engine.export(data, Edit(), self.source)
        with patch.object(engine, "_encode", side_effect=OSError("full disk")):
            with self.assertRaises(OSError):
                engine.export(data, Edit(), self.root / "other.png")
        self.assertFalse(list(self.root.glob("*.ndex_tmp")))
        self.assertFalse((self.root / "other.png").exists())

    def test_legacy_migration_and_shared_content_across_moves_and_copies(self):
        old = legacy_path(self.source)
        save_recipe(old, Edit(exposure=1))
        original = old.read_bytes()
        current = recipe_path(self.source)
        self.assertEqual(read_recipe(current), Edit(exposure=1))
        save_recipe(current, Edit(exposure=2))
        self.assertEqual(read_recipe(recipe_path(self.source)), Edit(exposure=2))
        self.assertEqual(old.read_bytes(), original)
        moved = self.source.rename(self.root / "renamed.dng")
        other = self.root / "folder" / "copy.dng"
        other.parent.mkdir()
        shutil.copyfile(moved, other)
        self.assertEqual(recipe_path(moved), current)
        self.assertEqual(recipe_path(other), current)
        stamp = other.stat()
        with other.open("r+b") as handle:
            handle.seek(stamp.st_size // 2)
            changed = handle.read(1)[0] ^ 255
            handle.seek(-1, 1)
            handle.write(bytes([changed]))
        os.utime(other, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
        self.assertNotEqual(recipe_path(other), current)

    def test_recipe_is_invalidated_when_file_is_replaced(self):
        first = recipe_path(self.source)
        save_recipe(first, Edit(exposure=.4))
        self.source.write_bytes(b"new file")
        self.assertNotEqual(recipe_path(self.source), first)
        self.assertEqual(read_recipe(recipe_path(self.source)), Edit())
        for kwargs in ({"angle": float("nan")}, {"crop": (0, 0, 0, 1)}, {"warmth": 101}):
            with self.assertRaises(ValueError):
                Edit(**kwargs)
