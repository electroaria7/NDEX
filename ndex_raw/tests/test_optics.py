from dataclasses import replace
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from PySide6.QtGui import QImage

from ndex_raw import engine, optics
from ndex_raw.engine import Edit
from ndex_raw.equipment import Equipment
from ndex_raw.main import main
from ndex_raw.recipes import profile_only
from ndex_raw.tests.sensor import needs_exiftool, write_dng


class OpticsTests(unittest.TestCase):
    def setUp(self):
        self.sony = Equipment(make="SONY", model="ILCE-6600")
        self.zoom = Equipment(make="Canon", model="Canon EOS R", lens_model="EF24-70mm f/2.8L II USM",
                              focal_length=24, aperture=5.6)
        self.raw = optics.find_profile(
            self.sony, sony_distortion="11 9 -4 -32 -72 -129 -199 -282 -368 -451 -510 -539 0 0 0 0 0",
            sony_vignetting="11 0 64 160 320 544 864 1376 2240 3488 5216 7520 0 0 0 0 0")

    def test_sony_subifd_counts_and_independent_per_effect_fallback(self):
        self.assertEqual((self.raw.distortion_source, self.raw.vignetting_source), ("RAW", "RAW"))
        self.assertAlmostEqual(self.raw.distortion[-1], .96798706, places=6)
        self.assertAlmostEqual(self.raw.vignetting[-1], 1.28653007, places=6)
        gear = replace(self.sony, lens_model="18-50mm F2.8 DC DN | Contemporary 021",
                       focal_length=22, aperture=4)
        profile = optics.find_profile(gear, sony_distortion="3 0 -80 -200 123 456")
        self.assertEqual((profile.distortion_source, profile.vignetting_source), ("RAW", "Lensfun"))
        self.assertAlmostEqual(profile.distortion[-1], 1 - 140 / 16384)
        self.assertEqual(profile.chromatic_aberration_source, "Lensfun")
        with patch("ndex_raw.optics._lensfun", side_effect=AssertionError("duplicate correction")):
            both = optics.find_profile(gear, sony_distortion="3 0 -80 -200", sony_vignetting="3 0 100 300",
                                       sony_tca="6 1024 512 0 -256 -256 -128 0 0")
        self.assertEqual(both.distortion, profile.distortion)
        self.assertEqual(both.chromatic_aberration_source, "RAW")
        red, green, blue = both.chromatic_aberration
        self.assertEqual(red[0], 1 + 1024 / (1 << 21))
        self.assertEqual(red[-1], 1 + 256 / (1 << 21))
        self.assertFalse(green)
        self.assertEqual(blue[-1], 1 - 192 / (1 << 21))

    def test_missing_or_malformed_data_is_a_no_op(self):
        data = np.full((20, 36, 3), 3700, dtype=np.uint16)
        for bad in ("", "0", "11 1 2 3", "3 0 1 x", "3 0 0 0", "3 1 0 500000"):
            p = optics.find_profile(self.sony, sony_distortion=bad, sony_vignetting=bad, sony_tca=bad)
            self.assertIs(optics.correct(data, p), data)
        for field in (dict(model="invalid"), dict(lens_model="EF24-70mm"), dict(focal_length=0),
                      dict(lens_make="Unrelated"), dict(focal_length=200), dict(lens_model="")):
            self.assertEqual(optics.find_profile(replace(self.zoom, **field)), optics.LensProfile())
        with patch("ndex_raw.optics._database", side_effect=OSError("unavailable")):
            self.assertEqual(optics.find_profile(self.zoom), optics.LensProfile())
        with self.assertRaises(ValueError):
            Edit(vignetting="off")
        with self.assertRaises(ValueError):
            Edit(chromatic_aberration=1)

    def test_lensfun_resolves_focal_and_aperture_for_each_photo(self):
        wide = optics.find_profile(self.zoom)
        long = optics.find_profile(replace(self.zoom, focal_length=70))
        dark = optics.find_profile(replace(self.zoom, aperture=2.8))
        no_aperture = optics.find_profile(replace(self.zoom, aperture=0))
        self.assertEqual((wide.distortion_source, wide.vignetting_source), ("Lensfun", "Lensfun"))
        self.assertLess(wide.distortion[-1], 1)
        self.assertGreater(long.distortion[-1], 1)
        self.assertNotEqual(wide.vignetting, dark.vignetting)
        self.assertEqual(no_aperture.distortion, wide.distortion)
        self.assertFalse(no_aperture.vignetting)
        self.assertEqual(no_aperture.chromatic_aberration, wide.chromatic_aberration)
        self.assertNotEqual(wide.chromatic_aberration, long.chromatic_aberration)
        self.assertEqual(profile_only(Edit(distortion=False, vignetting=False, chromatic_aberration=False)), Edit())

    def test_ca_is_independent_of_other_tables_and_never_guesses_a_lens(self):
        for raw in ("5 10 20 30 40 50", "6 1 2 3 4 5", "4 0 0 0 0", "4 10 20 bad 30", "4 40000 0 0 0"):
            profile = optics.find_profile(self.sony, sony_tca=raw, sony_distortion="3 0 -80 -200")
            self.assertFalse(profile.chromatic_aberration)
            self.assertTrue(profile.distortion)
        tags = {"Make": "SONY", "Model": "Body", "ChromaticAberrationCorrParams": "4 1024 1024 0 0"}
        with patch("ndex_raw.equipment._read_tags", return_value=tags):
            profile = Equipment.from_raw(Path("test.ARW"), None, "").optics
            self.assertEqual(profile.chromatic_aberration_source, "RAW")
            self.assertFalse(profile.chromatic_aberration[2])
            self.assertFalse(Equipment.from_raw(Path("test.dng"), None, "").optics.chromatic_aberration)
        lens = replace(self.zoom, lens_model="RF 100-400mm F5.6-8 IS USM", focal_length=100)
        profile = optics.find_profile(lens)
        self.assertTrue(profile.distortion)
        self.assertFalse(profile.chromatic_aberration)

    def test_radial_colour_fringes_reduced_with_or_without_geometry(self):
        # Generate the displaced channels analytically, independently of the remapper.
        profile = optics.find_profile(self.sony, sony_tca="4 12288 12288 -8192 -8192",
                                      sony_distortion="3 0 -100 -540")
        for h, w in ((560, 850), (850, 560)):
            y, x = np.ogrid[:h, :w]
            r = np.hypot(x + .5 - w/2, y + .5 - h/2)
            rings = [19000 + 15500 * np.tanh(4*np.sin(r / scale / 11))
                     for scale in (1 + 3/512, 1, 1 - 1/256)]
            data = np.stack(rings, axis=-1).astype(np.uint16)
            untouched = data.copy()
            for warp in (False, True):
                before = optics.correct(data, profile, distortion=warp, chromatic_aberration=False,
                                        axial_aberration=False)
                after = optics.correct(data, profile, distortion=warp, axial_aberration=False)
                np.testing.assert_array_equal(before[..., 1], after[..., 1])
                self.assertGreater(after.min(), 3000)
                residual = np.ptp(after[6:-6, 6:-6], axis=2).mean()
                self.assertLess(residual, .08 * np.ptp(before[6:-6, 6:-6], axis=2).mean())
                combined = optics.correct(data, profile, distortion=warp)
                self.assertLessEqual(np.ptp(combined[6:-6, 6:-6], axis=2).mean(), residual)
            np.testing.assert_array_equal(data, untouched)

    def test_edge_check_keeps_correct_shift_and_rejects_misaligned_direction_per_channel(self):
        profile = optics.find_profile(self.sony, sony_tca="4 1024 1024 -1024 -1024")
        y, x = np.ogrid[:1100, :1390]
        r = np.hypot(y + .5 - 550, x + .5 - 695)
        green = 18000 + 16000 * np.sin(r / 2.5)
        larger = 18000 + 16000 * np.sin(r / (1 + 1/2048) / 2.5)
        # Both colours in this fixture need a positive shift, but the table
        # prescribes a negative shift for blue. It must not be applied.
        data = np.stack((larger, green, larger), axis=-1).astype(np.uint16)
        checked = optics.refine_tca(data, profile)
        self.assertEqual(checked.chromatic_aberration[0], profile.chromatic_aberration[0])
        self.assertFalse(checked.chromatic_aberration[2])
        data.fill(10000)
        self.assertEqual(optics.refine_tca(data, profile), profile)

    def test_geometry_direction_orientation_and_filled_edges(self):
        for h, w in ((270, 400), (400, 270)):
            ramp = np.broadcast_to(np.arange(w, dtype=np.uint16)[None, :, None] * 100 + 1000, (h, w, 3))
            before = ramp.copy()
            out = optics.correct(ramp, self.raw, vignetting=False)
            self.assertGreater(out[0, 0, 0], before[0, 0, 0] + 200)
            self.assertLess(out[-1, -1, 0], before[-1, -1, 0] - 200)
            self.assertAlmostEqual(out[h//2, w//2, 0], float(before[h//2, w//2, 0]), delta=1)
            np.testing.assert_array_equal(before, ramp)
            self.assertIs(optics.correct(ramp, self.raw, False, False), ramp)
            pincushion = optics.find_profile(replace(self.zoom, focal_length=70))
            flat = np.full_like(ramp, 10000)
            for profile in (self.raw, pincushion):
                result = engine.render(flat, Edit(angle=8, vignetting=False), lens=profile)
                self.assertLessEqual(int(np.ptp(result)), 1)

    def test_vignetting_in_linear_light_before_crop_and_exposure(self):
        data = np.full((256, 384, 3), 60000, dtype=np.uint16)
        lifted = optics.correct(data, self.raw, distortion=False)
        self.assertGreater(lifted[0, 0, 0], 65535)
        self.assertEqual(lifted[128, 192, 0], 60000)
        edit = Edit(distortion=False, exposure=-1)
        full = engine.render(data, edit, bits=16, lens=self.raw)
        self.assertGreater(full[0, 0, 0], full[128, 192, 0])
        self.assertLess(full[0, 0, 0], 60000)
        crop = engine.render(data, replace(edit, crop=(0, 0, .5, .5)), bits=16, lens=self.raw)
        np.testing.assert_array_equal(crop, full[:128, :192])
        reduced = engine.render(engine.preview_source(data, 192), edit, bits=16, lens=self.raw)
        np.testing.assert_allclose(reduced, full[::2, ::2], atol=110)

    @needs_exiftool
    def test_headless_export_respects_each_switch_and_original(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, LOCALAPPDATA=tmp):
            path = Path(tmp) / "광학 교정.dng"
            write_dng(path, make=self.zoom.make, model=self.zoom.model, lens=self.zoom.lens_model, focal=24)
            linear, equipment = engine.decode_photo(path)
            self.assertEqual(equipment.optics.chromatic_aberration_source, "Lensfun")
            self.assertTrue(equipment.optics.distortion and equipment.optics.vignetting)
            for option, edit in (("", Edit()), ("--no-distortion", Edit(distortion=False)),
                                 ("--no-vignetting", Edit(vignetting=False)),
                                 ("--no-chromatic-aberration", Edit(chromatic_aberration=False)),
                                 ("--original", Edit(distortion=False, vignetting=False, chromatic_aberration=False,
                                                     axial_aberration=False, denoise=False, sharpen=False))):
                out = Path(tmp) / (option + "master.png")
                args = ["--source", str(path), "--export", str(out)]
                self.assertEqual(main(args + ([option] if option else [])), 0)
                img = QImage(str(out)).convertToFormat(QImage.Format_RGBA64)
                actual = np.frombuffer(img.bits(), np.uint16).reshape(96, 128, 4)[..., :3]
                np.testing.assert_array_equal(actual, engine.render(linear, edit, bits=16, lens=equipment.optics))
