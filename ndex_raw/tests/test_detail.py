"""Photometric checks and end-to-end controls for per-shot detail processing."""

from dataclasses import replace
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image
from PySide6.QtGui import QImage

from ndex_raw import detail, engine, optics
from ndex_raw.engine import Edit
from ndex_raw.equipment import Equipment
from ndex_raw.main import main
from ndex_raw.recipes import profile_only, recipe_path, save_recipe
from ndex_raw.tests.sensor import write_dng
from ndex_raw.window import _Preview


def filtered(data, *, iso=0, denoise=True, sharpen=True):
    return detail.apply(data, noise=detail.measure(data, iso), denoise=denoise, sharpen=sharpen)


class DetailTests(unittest.TestCase):
    def test_noise_adapts_to_signal_with_or_without_iso_and_sharpening_masks_grain(self):
        rng = np.random.default_rng(710)
        grain = rng.normal(0, 1, (192, 240, 3))
        quiet = (6500 + 45 * grain).astype(np.uint16)
        noisy = (6500 + 450 * grain).astype(np.uint16)
        source = noisy.copy()
        self.assertGreater(detail.measure(noisy).luma, 5 * detail.measure(quiet).luma)
        self.assertGreater(detail.measure(noisy, 6400).chroma, detail.measure(noisy, 100).chroma)
        light = detail._luma(noisy)
        color = noisy[..., 0].astype(float) - noisy[..., 1]
        for iso in (0, 6400):
            result = filtered(noisy, iso=iso)
            self.assertLess(detail._luma(result).std(), light.std() * .6)
            self.assertLess((result[..., 0].astype(float) - result[..., 1]).std(), color.std() * .5)
            np.testing.assert_allclose(result.mean((0, 1)), noisy.mean((0, 1)), atol=2)
            edges_only = filtered(noisy, iso=iso, denoise=False)
            self.assertLess(detail._luma(edges_only).std(), light.std() * 1.01)
        np.testing.assert_array_equal(noisy, source)
        self.assertIs(filtered(noisy, denoise=False, sharpen=False), noisy)

    def test_neutral_ramp_solid_color_and_high_contrast_boundaries(self):
        ramp = np.tile(np.arange(128, dtype=np.uint16) * 350 + 100, (128, 1))
        flat = np.full((48, 48, 3), [1203, 35000, 65535], np.uint16)
        hard = np.where(ramp < 16500, 1300, 62000).astype(np.uint16)
        for data in (flat, np.repeat(ramp[..., None], 3, 2), np.repeat(hard[..., None], 3, 2)):
            np.testing.assert_array_equal(filtered(data, iso=25600), data)
        for h, w in ((1, 1), (2, 500), (4, 7)):
            data = flat[:h, :w]
            np.testing.assert_array_equal(filtered(data), data)

    def test_featureless_regions_do_not_hide_noise_in_other_parts_of_the_photo(self):
        data = np.full((256, 240, 3), 14000, dtype=np.uint16)
        data[:128] = np.random.default_rng(7).normal(1800, 180, (128, 240, 3)).astype(np.uint16)
        result = filtered(data)
        self.assertLess(result[:110].std(), .6 * data[:110].std())
        np.testing.assert_array_equal(result[145:], data[145:])

    def test_sharpening_steepens_soft_edges_without_overshoot_or_tint(self):
        x = np.arange(120) - 59.5
        step = (22000 + 19000 * np.tanh(x / 2.5)).round().astype(np.uint16)
        data = np.tile(step[None, :, None], (140, 1, 3))
        enhanced = filtered(data)
        self.assertGreater(np.diff(enhanced[55, :, 0].astype(int)).max(), 1.1 * np.diff(step.astype(int)).max())
        self.assertEqual((data.min(), data.max()), (enhanced.min(), enhanced.max()))
        self.assertEqual(np.ptp(enhanced, axis=2).max(), 0)
        np.testing.assert_array_equal(filtered(data, sharpen=False), data)

    def test_tiles_match_single_pass_across_corners_preserve_headroom_and_crop(self):
        y, x = np.ogrid[:420, :680]
        a = 42000 + 39000 * np.tanh((y - 192 + (x - 512) * .32) / 2.5)
        data = (a[..., None] + np.random.default_rng(72).normal(0, 380, (420, 680, 3))).astype(np.float32)
        noise = detail.measure(data, 3200)
        expected = detail._process(data.copy(), noise, True, True).clip(0, None)
        result = filtered(data, iso=3200)
        np.testing.assert_allclose(result, expected, rtol=1e-6, atol=.02)
        self.assertGreater(result.max(), 65535)
        edit = Edit(exposure=-1, axial_aberration=False)
        whole = engine.render(data, edit, bits=16, iso=3200)
        crop = engine.render(data, replace(edit, crop=(.5, 0, .5, .5)), bits=16, iso=3200)
        np.testing.assert_array_equal(crop, whole[:210, 340:])

    def test_iso_fallback_and_switch_validation(self):
        raw = SimpleNamespace(other=SimpleNamespace(iso_speed=102400.))
        for value, expected in (("6400", 6400), (None, 102400), ("nan", 102400), (65535, 102400)):
            with patch("ndex_raw.equipment._read_tags", return_value={"ISO": value}):
                self.assertEqual(Equipment.from_raw(Path("image.arw"), raw, "").iso, expected)
        for key in ("denoise", "sharpen"):
            with self.assertRaises(ValueError):
                Edit(**{key: 1})
        self.assertEqual(profile_only(Edit(denoise=False, sharpen=False)), Edit())

    def test_preview_caches_detail_and_uses_same_filtered_source_for_matching(self):
        data = np.random.default_rng(1).integers(2000, 4000, (192, 320, 3), dtype=np.uint16)
        small = engine.preview_source(data, 160)
        noise = detail.measure(data, 800).at_scale(.5)
        full = detail.measure(data, 800)
        self.assertLess(noise.luma, full.luma)
        preview = _Preview(small, optics.LensProfile(), noise)
        with patch("ndex_raw.detail.apply", wraps=detail.apply) as run, \
                patch("ndex_raw.optics.correct", wraps=optics.correct) as lens:
            after, before = preview.render(Edit(), True)
            preview.render(Edit(exposure=.5), False)
            self.assertEqual(run.call_count, 1)
            preview.render(Edit(sharpen=False), False)
            self.assertEqual((run.call_count, lens.call_count), (2, 1))
            preview.render(Edit(axial_aberration=False), False)
            self.assertEqual((run.call_count, lens.call_count), (3, 2))
        self.assertEqual(after, engine.as_qimage(engine.render(small, Edit(), noise=noise)))
        self.assertEqual(before, engine.as_qimage(engine.render_corrected(small, Edit())))
        with patch("ndex_raw.engine.profiles.fit_reference") as fit:
            engine.match_reference(small, Path("reference.png"), edit=Edit(sharpen=False, exposure=1), noise=noise)
            base = Edit(profile="standard", sharpen=False)
            np.testing.assert_array_equal(fit.call_args.args[0], engine.render(small, base, bits=16, noise=noise))

    def test_noisy_dng_independent_cli_overrides_saved_switches_and_original(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, LOCALAPPDATA=tmp):
            source = Path(tmp) / "고감도.dng"
            write_dng(source, noisy=True, iso=6400)
            original = source.read_bytes()
            pixels, equipment = engine.decode_photo(source)
            self.assertEqual(equipment.iso, 6400)
            versions = {}
            for mode, flags, edit in (
                ("auto", [], Edit()),
                ("sharpen", ["--no-denoise"], Edit(denoise=False)),
                ("denoise", ["--no-sharpen"], Edit(sharpen=False)),
                ("original", ["--original"], None),
                ("saved", [], Edit(denoise=False, sharpen=False)),
            ):
                if mode == "saved":
                    save_recipe(recipe_path(source), edit)
                output = Path(tmp) / f"{mode}.png"
                self.assertEqual(main(["--source", str(source), "--export", str(output), *flags]), 0)
                image = QImage(str(output)).convertToFormat(QImage.Format_RGBA64)
                rgb = np.frombuffer(image.bits(), np.uint16).reshape(96, 128, 4)[..., :3].copy()
                target = (engine.render(pixels, edit, iso=6400, bits=16) if edit else
                          engine.render_corrected(pixels, Edit(), bits=16))
                np.testing.assert_array_equal(rgb, target)
                versions[mode] = rgb
                with Image.open(output) as im:
                    self.assertEqual(im.getexif().get_ifd(34665)[34855], 6400)
            for key in ("sharpen", "denoise", "original"):
                self.assertFalse(np.array_equal(versions["auto"], versions[key]))
            light = {mode: detail._luma(data) for mode, data in versions.items()}
            patch_area = np.s_[10:-10, 10:44]
            self.assertLess(light["auto"][patch_area].std(), .8 * light["original"][patch_area].std())
            self.assertGreater(np.diff(light["auto"].mean(0))[63], np.diff(light["denoise"].mean(0))[63])
            jpg = engine.export(pixels, Edit(), Path(tmp) / "export.jpg", equipment)
            with Image.open(jpg) as im:
                self.assertEqual(im.getexif().get_ifd(34665)[34855], 6400)
                self.assertLess(np.abs(np.asarray(im) - versions["auto"]/257).mean(), 4)
            self.assertEqual(source.read_bytes(), original)
