from dataclasses import replace
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image
from PySide6.QtGui import QImage

from ndex_raw import defringe, engine, optics
from ndex_raw.engine import Edit
from ndex_raw.main import main
from ndex_raw.recipes import profile_only, read_recipe, recipe_path, save_recipe
from ndex_raw.tests.sensor import write_dng
from ndex_raw.window import _Preview


def blurred_edge(distance, width):
    # A neutral target observed with a narrower green point spread function.
    return np.stack([25500 + 24500*np.tanh(distance / (width*k))
                     for k in (1., .5, 1.1)], axis=-1).astype(np.uint16)


class DefringeTests(unittest.TestCase):
    def test_axial_halos_at_centre_diagonal_and_bokeh_ring_preserve_luma(self):
        y, x = np.ogrid[:320, :480]
        for distance in (x - 240.5 + y*0, y - 128.5 + x*0, (x + .78*y - 320)*.7,
                         np.hypot(x-240, y-172) - 68):
            for width in (1.5, 3.5):
                data = blurred_edge(distance, width)
                before = data.copy()
                after = optics.correct(data, optics.LensProfile(), False, False, False, True)
                self.assertEqual(after.dtype, data.dtype)
                self.assertEqual(after.shape, data.shape)
                np.testing.assert_array_equal(data, before)
                for side in (distance < 0, distance > 0):
                    raw_chroma = np.ptp(data[side], axis=1).mean()
                    self.assertLess(np.ptp(after[side], axis=1).mean(), .52 * raw_chroma)
                weights = np.array([.2126, .7152, .0722])
                np.testing.assert_allclose(after @ weights, data @ weights, rtol=0, atol=.51)
                self.assertIs(optics.correct(data, optics.LensProfile(), axial_aberration=False), data)

    def test_hue_protection_and_noise(self):
        for rgb in ((5600, 28700, 4800), (22500, 3000, 34000), (0, 0, 45000), (50000, 1000, 2000)):
            data = np.full((128, 180, 3), rgb, dtype=np.uint16)
            data[:, 90:] = 52000
            np.testing.assert_array_equal(defringe.correct(data), data)
        # One isolated pixel, a pigment line away from an edge, and a
        # dark noisy patch should not trigger automatic colour suppression.
        data = np.full((120, 120, 3), 2800, dtype=np.uint16)
        data[:, 60:] = 52000
        data[42, 59] = [24000, 3000, 19000]
        data[:, 20:23] = [5000, 21000, 5200]
        data[:40, :14] = np.random.default_rng(21).integers(1, 400, (40, 14, 3))
        np.testing.assert_array_equal(defringe.correct(data), data)
        for shape in ((1, 1, 3), (5, 2, 3), (2, 32, 3)):
            data = np.full(shape, [15000, 4000, 18000], np.uint16)
            np.testing.assert_array_equal(defringe.correct(data), data)

    def test_saturated_pigment_requires_opposite_halo(self):
        data = np.zeros((96, 190, 3), np.uint16)
        data[:, 95:] = 65535
        data[:, 92:95] = [65535, 0, 65535]
        np.testing.assert_array_equal(defringe.correct(data), data)
        data[:, 95:98] = [0, 65535, 0]
        corrected = defringe.correct(data)
        self.assertLess(np.ptp(corrected[:, 92:98], axis=2).mean(), 20000)

    def test_strip_seams_crop_and_float_highlight_headroom(self):
        y, x = np.ogrid[:384, :326]
        linear = blurred_edge(y - 128.5 + x*0, 3.5).astype(np.float32) * 2
        corrected = defringe.correct(linear)
        self.assertGreater(corrected.max(), 65535)
        np.testing.assert_allclose(corrected, defringe.correct(linear.transpose(1, 0, 2)).transpose(1, 0, 2))
        edit = Edit(exposure=-1)
        whole = engine.render(linear, edit, bits=16)
        crop = engine.render(linear, replace(edit, crop=(0, 1/3, 1, 1/3)), bits=16)
        np.testing.assert_array_equal(crop, whole[128:256])
        tilted = engine.render(linear, replace(edit, angle=1), bits=16)
        np.testing.assert_array_equal(tilted[310, 100], whole[310, 100])

    def test_cached_preview_and_reference_match_apply_defringe_once(self):
        y, x = np.ogrid[:158, :314]
        data = blurred_edge(x + 0*y - 120.5, 3.5)
        edit = Edit(exposure=-.25)
        preview = _Preview(data, optics.LensProfile())
        with patch("ndex_raw.defringe.correct", wraps=defringe.correct) as run:
            after, before = preview.render(edit, True)
            preview.render(replace(edit, exposure=.5), False)
            self.assertEqual(run.call_count, 1)
            self.assertNotEqual(before, after)
            disabled, _ = preview.render(Edit(axial_aberration=False, denoise=False, sharpen=False), False)
            self.assertEqual(disabled, before)
            self.assertEqual(run.call_count, 1)
        self.assertEqual(after, engine.as_qimage(engine.render(data, edit)))
        with patch("ndex_raw.engine.profiles.fit_reference") as fit:
            for enabled in (True, False):
                engine.match_reference(data, Path("reference.png"), edit=Edit(axial_aberration=enabled))
                expected = engine.render(data, Edit(profile="standard", axial_aberration=enabled), bits=16)
                np.testing.assert_array_equal(fit.call_args.args[0], expected)

    def test_cli_without_lens_tags_saved_switch_and_original(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, LOCALAPPDATA=tmp):
            source = Path(tmp) / "축상 색수차.dng"
            write_dng(source, fringes=True)
            before = source.read_bytes()
            data, gear = engine.decode_photo(source)
            self.assertFalse(gear.optics.chromatic_aberration_source)
            expected = engine.render(data, Edit(), bits=16)
            disabled = engine.render(data, Edit(axial_aberration=False), bits=16)
            original = engine.render_corrected(data, Edit(), bits=16)
            self.assertFalse(np.array_equal(disabled, expected))
            for name, args, target in (("auto", [], expected), ("only", ["--no-ca"], expected),
                                       ("off", ["--no-loca"], disabled), ("neutral", ["--original"], original),
                                       ("saved", [], disabled)):
                if name == "saved":
                    save_recipe(recipe_path(source), Edit(axial_aberration=False))
                png = Path(tmp) / (name + ".png")
                self.assertEqual(main(["--source", str(source), "--export", str(png)] + args), 0)
                image = QImage(str(png)).convertToFormat(QImage.Format_RGBA64)
                actual = np.frombuffer(image.bits(), np.uint16).reshape(96, 128, 4)[..., :3]
                np.testing.assert_array_equal(actual, target)
            self.assertFalse(read_recipe(recipe_path(source)).axial_aberration)
            self.assertEqual(profile_only(Edit(axial_aberration=False)), Edit())
            self.assertEqual(source.read_bytes(), before)
            legacy = Path(tmp) / "old.json"
            legacy.write_text(json.dumps({"version": 2, "edit": {"chromatic_aberration": False}}))
            self.assertEqual(read_recipe(legacy), Edit(chromatic_aberration=False))
            with self.assertRaises(ValueError):
                Edit(axial_aberration=1)
            jpg = Path(tmp) / "auto.jpg"
            engine.export(data, Edit(), jpg, gear)
            with Image.open(jpg) as im:
                self.assertEqual(im.size, (128, 96))
                self.assertLess(np.abs(np.asarray(im) - expected/257).mean(), 2)
