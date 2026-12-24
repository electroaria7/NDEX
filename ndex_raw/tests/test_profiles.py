from __future__ import annotations

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageCms

from ndex_raw import engine
from ndex_raw.engine import Edit
from ndex_raw.main import main
from ndex_raw.recipes import recipe_path, read_recipe, save_recipe
from ndex_raw.tests.sensor import write_dng


class ProfileTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        env = patch.dict(os.environ, LOCALAPPDATA=folder.name)
        env.start()
        self.addCleanup(env.stop)

    def test_standard_lifts_midtones_preserves_neutrals_and_keeps_precision(self):
        ramp = np.arange(65536, dtype=np.uint16).reshape(256, 256)
        data = np.stack((ramp, ramp, ramp), axis=-1)
        neutral = engine.render(data, Edit(), bits=16)
        styled = engine.render(data, Edit(profile="standard"), bits=16)
        self.assertLessEqual(np.ptp(styled, axis=2).max(), 1)
        values = styled[..., 0].astype(int).ravel()
        self.assertTrue((np.diff(values) >= 0).all())
        self.assertEqual((values[0], values[-1]), (0, 65535))
        self.assertGreater(values[11796], neutral.reshape(-1, 3)[11796, 0])
        np.testing.assert_allclose(engine.render(data, Edit(profile="standard")), styled/257, atol=.51)

    def test_legacy_edit_is_not_restylized(self):
        path = self.root / "old.json"
        path.write_text(json.dumps({"version": 1, "edit": {"exposure": .35}}))
        self.assertEqual(read_recipe(path), Edit(exposure=.35))
        with self.assertRaises(ValueError):
            Edit(profile="reference")
        with self.assertRaises(ValueError):
            Edit(profile="invalid")

    def test_reference_fit_icc_and_recipe_roundtrip_without_reference(self):
        x, y = np.meshgrid(np.linspace(0, 1, 180), np.linspace(0, 1, 120))
        source = (np.stack((x, y, .25+.2*x+.2*y), -1) * 45000).astype(np.uint16)
        preview = engine.render(source, Edit(profile="standard"))
        target = np.clip(preview/255 * [.83, .95, .88] + [.045, .02, .01], 0, 1)
        path = self.root / "reference.jpg"
        icc = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
        Image.fromarray(np.rint(target*255).astype(np.uint8)).save(path, quality=98, icc_profile=icc)
        calibration, before, after = engine.match_reference(source, path)
        self.assertLess(after, before*.4)
        match = Edit(profile="reference", calibration=calibration)
        saved = self.root / "saved.json"
        save_recipe(saved, match)
        path.unlink()
        self.assertEqual(match, read_recipe(saved))
        rendered = engine.render(source, read_recipe(saved), bits=16)
        self.assertLess(np.mean(np.abs(rendered / 65535 - target)), .01)
        np.testing.assert_allclose(engine.render(source, match), rendered/257, atol=.51)
        for edit in (Edit(profile="reference", calibration=calibration, saturation=-100),
                     Edit(profile="standard", saturation=-100)):
            self.assertEqual(np.ptp(engine.render(source, edit, bits=16), axis=2).max(), 0)
        broken = json.loads(saved.read_text())
        broken["edit"]["calibration"]["mix"][1][1] = float("nan")
        saved.write_text(json.dumps(broken))
        with self.assertRaises(ValueError):
            read_recipe(saved)

    def test_reject_unrelated_flat_and_cropped_references(self):
        rng = np.random.default_rng(42)
        pixels = rng.integers(0, 50000, (96, 128, 3), dtype=np.uint16)
        target = engine.render(pixels, Edit(profile="standard"))
        ref = self.root / "reference.png"
        for bad in (target[::-1], np.zeros_like(target), target[:, :90]):
            Image.fromarray(bad).save(ref)
            with self.assertRaises(ValueError):
                engine.match_reference(pixels, ref)

    def test_command_line_override_preserves_saved_edits(self):
        path = self.root / "original.dng"
        write_dng(path)
        data = engine.decode(path)
        args = ["--source", str(path)]
        saved = Edit(crop=(.25, 0, .5, 1))
        save_recipe(recipe_path(path), saved)
        ref = engine.export(data, Edit(profile="standard", exposure=-.6), self.root / "reference.png")
        for name, params in (("matched", ["--reference", str(ref)]), ("styled", ["--profile", "standard"])):
            out = self.root / (name + ".png")
            self.assertEqual(main(args + params + ["--export", str(out)]), 0)
            with Image.open(out) as result:
                self.assertEqual(result.size, (64, 96))
        self.assertEqual(read_recipe(recipe_path(path)), saved)
