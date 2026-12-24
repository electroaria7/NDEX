from dataclasses import replace
from pathlib import Path
import tempfile
import unittest

import numpy as np
from PySide6.QtGui import QImage

from ndex_raw import engine, masks, recipes
from ndex_raw.engine import Edit
from ndex_raw.optics import LensProfile
from ndex_raw.window import _Preview


class MaskTests(unittest.TestCase):
    def setUp(self):
        self.data = np.full((320, 480, 3), 9000, np.uint16)
        self.edit = Edit(denoise=False, sharpen=False, axial_aberration=False)

    def test_masks_follow_angle_crop_and_block_boundaries(self):
        layers = (
            masks.Mask("brush", ((.15, .22), (.65, .72)), warmth=20),
            masks.Mask("linear", ((.6, .3), (.9, .9)), saturation=40),
            masks.Mask("radial", ((.4, .45), (.62, .45)), exposure=-.7),
        )
        for angle in (0, 19, -30):
            edit = replace(self.edit, angle=angle, masks=layers)
            cropped = replace(edit, crop=(.25, .25, .5, .5))
            full = engine.render(self.data, edit, bits=16)
            part = engine.render(self.data, cropped, bits=16)
            np.testing.assert_array_equal(part, full[80:240, 120:360])
        self.assertTrue(np.all(self.data == 9000))

    def test_canvas_coordinates_track_rotation_and_lens_changes(self):
        edit = replace(self.edit, angle=12, crop=(.125, .125, .75, .75))
        layer = masks.from_canvas(self.data.shape, edit, "radial", ((.75, .25), (.85, .25)))
        lens = LensProfile(distortion=(1.1,)*257)
        strength = masks.weights(replace(layer, feather=100), self.data.shape, edit, lens, 0, 240)
        y, x = np.unravel_index(strength.argmax(), strength.shape)
        self.assertLessEqual(abs(x-270), 1)
        self.assertLessEqual(abs(y-60), 1)
        # A previously corrected point at x=.75 now follows a source at .70.
        lens = LensProfile(distortion=(.8,)*257)
        spot = masks.Mask("brush", ((.75, .5),), radius=3, feather=100)
        edit = replace(self.edit, masks=(spot,), distortion=False)
        rendered = engine.render(self.data, edit, lens=lens)
        self.assertLessEqual(abs(rendered[160, :, 0].argmax()-336), 2)

    def test_roundtrip_preview_export_and_inactive_identity(self):
        mask = masks.Mask("brush", ((.2, .4), (.85, .6)), exposure=0)
        edit = replace(self.edit, masks=(mask,))
        np.testing.assert_array_equal(engine.render(self.data, edit), engine.render(self.data, self.edit))
        edit = replace(edit, masks=(replace(mask, exposure=1.25, warmth=-25),), angle=-6)
        lens = LensProfile(distortion=(.95,)*257)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "recipe.json"
            recipes.save_recipe(path, edit)
            self.assertEqual(recipes.read_recipe(path), edit)
            out = engine.export(self.data, edit, Path(tmp)/"out.png", engine.Equipment(optics=lens))
            q = QImage(str(out)).convertToFormat(QImage.Format_RGBA64)
            rgb = np.frombuffer(q.bits(), np.uint16).reshape(320, 480, 4)[..., :3]
            np.testing.assert_array_equal(rgb, engine.render(self.data, edit, lens=lens, bits=16))
            after, _ = _Preview(self.data, lens).render(edit, False)
            self.assertEqual(after, engine.as_qimage(engine.render(self.data, edit, lens=lens)))
        with self.assertRaises(ValueError):
            masks.Mask("brush", ((float("nan"), .2),))
