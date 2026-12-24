import os
from dataclasses import replace
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from ndex_raw import color, engine, presets, recipes
from ndex_raw.engine import Edit


class ColorTests(unittest.TestCase):
    def test_hue_circle_neutrals_and_tone_knots(self):
        data = np.array([[[1, 0, 0], [0, 0, 1], [.5, .5, .5]]], np.float32)
        self.assertIs(color.apply(data, color.FLAT, color.NO_MIX), data)
        mix = ((100, 0, 0),) + color.NO_MIX[1:]
        result = color.apply(data, color.FLAT, mix)
        np.testing.assert_allclose(result[0, 0], [1, .5, 0])
        np.testing.assert_array_equal(result[:, 1:], data[:, 1:])
        np.testing.assert_allclose(color.apply(data, (0, 40, 0), color.NO_MIX)[0, 2], .6)
        with self.assertRaises(ValueError):
            Edit(hsl=((0, 0, 101),)*6)

    def test_eyedropper_solves_camera_relative_gains(self):
        data = np.full((10, 20, 3), (12000, 16000, 18000), np.uint16)
        data[:, :10] = 0
        from ndex_raw.optics import LensProfile
        edit = Edit(crop=(.5, 0, .5, 1), angle=3, sharpen=False, denoise=False, axial_aberration=False)
        warmth, tint = engine.sample_wb(data, edit, LensProfile(), None, None, .3, .4)
        result = engine.render_corrected(data, Edit(warmth=warmth, tint=tint))
        self.assertLessEqual(np.ptp(result[3, 14]), 1)
        with self.assertRaises(ValueError):
            color.white_balance(data, .2, .3)

    def test_saved_mix_preset_preserves_framing_and_equipment(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, LOCALAPPDATA=tmp):
            path = Path(tmp) / "saved.json"
            look = Edit(exposure=.4, curve=(2, 1, -4), hsl=((1, -20, 4),)*6)
            recipes.save_recipe(path, look)
            self.assertEqual(recipes.read_recipe(path), look)
            presets.save("가을", look)
            with self.assertRaises(ValueError):
                presets.save("가을", Edit())
            applied = presets.apply("가을", Edit(angle=7, profile="standard", ai_amount=65))
            self.assertEqual(applied, replace(look, angle=7, profile="standard", ai_amount=65))
