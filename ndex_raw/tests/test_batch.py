import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch

from PIL import Image

from ndex_common import manifest, xmp
from ndex_raw import batch, engine, filmstrip, recipes, sync
from ndex_raw.engine import Edit
from ndex_raw.equipment import Equipment
from ndex_raw.main import main
from ndex_raw.profiles import Calibration
from ndex_raw.tests.sensor import needs_exiftool, write_dng


class BatchTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = patch.dict(os.environ, LOCALAPPDATA=tmp.name)
        env.start()
        self.addCleanup(env.stop)
        self.root = Path(tmp.name)
        self.paths = [self.root / name for name in ("one.dng", "two.dng")]
        write_dng(self.paths[0])
        write_dng(self.paths[1], iso=800)

    def test_skip_personal_and_incompatible_values(self):
        target = Edit(profile="standard", crop=(0, 0, .5, 1), angle=1, ai_amount=80)
        gear = Equipment(model="A", bayer=True)
        cal = Calibration(((0.1,)*33,)*3, ((0., 0.),)*3)
        copy = Edit(profile="reference", calibration=cal, exposure=1, ai_denoise=True, ai_amount=37)
        for key in ("", Equipment(model="B").camera_key):
            result, notes = sync.merge(target, copy, sync.DEFAULT, key, gear)
            self.assertTrue(notes)
            self.assertEqual(result, Edit(profile="standard", crop=target.crop, angle=1, exposure=1,
                                          ai_denoise=True, ai_amount=80))
        self.assertEqual(sync.merge(target, copy, sync.GROUPS, gear.camera_key, gear), (copy, []))

    def test_restore_previous_or_missing_and_preserve_newer_edit(self):
        first, second = map(recipes.recipe_path, self.paths)
        recipes.save_recipe(first, Edit(exposure=-1))
        changes, notes = sync.apply(self.paths, Edit(exposure=1), ["light"], "", Event(), lambda *a: None)
        self.assertFalse(notes)
        self.assertEqual(len(changes), 2)
        self.assertEqual(recipes.read_recipe(first).exposure, 1)
        self.assertEqual(sync.undo(changes), ([], []))
        self.assertFalse(second.exists())
        self.assertEqual(recipes.read_recipe(first).exposure, -1)
        self.assertTrue(sync.undo(changes)[1])
        self.assertEqual(recipes.read_recipe(first).exposure, -1)

    def test_partial_failure_no_overwrite_individual_crop_and_frame(self):
        bad = self.root / "bad.dng"
        bad.write_bytes(b"corrupt")
        old = self.root / "one_NDEX.png"
        old.write_bytes(b"keep")
        recipes.save_recipe(recipes.recipe_path(self.paths[0]), Edit(crop=(0, 0, .5, .5)))
        with patch("ndex_raw.batch.launch_app", return_value=True) as launch:
            report = batch.run([self.paths[0], bad, self.paths[1]], batch.Options(self.root, frame=True))
        self.assertEqual(old.read_bytes(), b"keep")
        self.assertEqual(len(report.errors), 1)
        self.assertEqual(manifest.load_manifest(report.manifest)["counts"]["exported"], 2)
        handoff = manifest.load_manifest(Path(launch.call_args.args[1][-1]))
        self.assertEqual(manifest.handoff_files(handoff), report.outputs)
        for out, size in zip(report.outputs, [(64, 48), (128, 96)]):
            self.assertEqual(out.read_bytes()[24], 16)
            with Image.open(out) as im:
                self.assertEqual(im.size, size)

    def test_cancel_before_publication_and_no_frame(self):
        cancel = Event()
        encode = engine._encode

        def stop(*args):
            encode(*args)
            cancel.set()

        with patch.object(engine, "_encode", side_effect=stop), patch.object(batch, "open_frame") as launch:
            result = batch.run(self.paths, batch.Options(self.root, frame=True), cancel)
        self.assertTrue(result.cancelled)
        self.assertFalse(result.outputs or result.errors)
        self.assertFalse(list(self.root.glob("*.ndex_tmp")))
        self.assertTrue(manifest.load_manifest(result.manifest)["context"]["cancelled"])
        launch.assert_not_called()

    def test_explicit_missing_input_is_reported(self):
        missing = self.root / "gone.nef"
        self.assertEqual(main([str(missing), str(self.paths[1]), "--batch", str(self.root)]), 1)
        self.assertTrue((self.root / "two_NDEX.png").exists())

    def test_handoff_keeps_all_inputs_beyond_history_limit(self):
        paths = [self.root / f"{i}.png" for i in range(503)]
        with patch("ndex_raw.batch.launch_app", return_value=True) as launch:
            self.assertTrue(batch.open_frame(paths))
        handoff = manifest.load_manifest(Path(launch.call_args.args[1][-1]))
        self.assertEqual([item["path"] for item in handoff["items"]], list(map(str, paths)))

    @needs_exiftool
    def test_ai_and_defaults_per_photo(self):
        gear = engine.read_equipment(self.paths[0])
        recipes.save_default(gear.camera_key, Edit(profile="standard"))
        recipes.save_recipe(recipes.recipe_path(self.paths[0]), Edit(ai_denoise=True, ai_amount=32))
        with patch.object(engine, "decode_ai", wraps=engine.decode_ai) as ai, \
                patch.object(engine, "export", wraps=engine.export) as export:
            report = batch.run(self.paths, batch.Options(self.root))
        self.assertEqual(report.errors, [])
        self.assertEqual(ai.call_count, 1)
        self.assertEqual(export.call_args_list[0].args[1], Edit(ai_denoise=True, ai_amount=32))
        self.assertEqual(export.call_args_list[1].args[1], Edit(profile="standard"))

    def test_xmp_and_cli(self):
        sidecar = xmp.write_xmp_sidecar(self.paths[0], rating=4, keywords=["NDEX Pick"])
        before = sidecar.read_bytes()
        self.assertEqual(filmstrip.flags(self.paths[0]), (4, True))
        self.assertEqual(main(["--source", str(self.root), "--batch", str(self.root), "--format", "jpg",
                               "--quality", "70", "--long-edge", "80"]), 0)
        self.assertEqual(before, sidecar.read_bytes())
        for path in self.paths:
            with Image.open(self.root / (path.stem + "_NDEX.jpg")) as im:
                self.assertEqual(im.size, (80, 60))
