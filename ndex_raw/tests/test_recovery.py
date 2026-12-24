import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from ndex_common import report, retry
from ndex_raw import archive, batch, recipes
from ndex_raw.engine import Edit
from ndex_raw.recovery import recovery_plan
from ndex_raw.tests.sensor import write_dng


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = patch.dict(os.environ, LOCALAPPDATA=tmp.name)
        env.start()
        self.addCleanup(env.stop)
        self.root = Path(tmp.name)

    def test_cancel_retry_preserves_quality_and_excludes_success(self):
        paths = [self.root / f"{n}.dng" for n in range(4)]
        for p in paths:
            p.touch()
        opts = batch.Options(self.root, "jpg", 82, 2400)
        with patch.object(batch, "_one", side_effect=[self.root / "0.jpg", OSError("bad"), batch.CancelledError()]):
            result = batch.run(paths, opts)
        job = report.read_report(result.manifest)
        self.assertEqual(job.counts, {"exported": 1, "failed": 1, "pending": 2})
        self.assertTrue(retry.retryable(job))
        self.assertEqual(retry.plan_retry(job).paths, tuple(paths[1:]))
        self.assertEqual(recovery_plan(result.manifest), (paths[1:], opts))

    def test_retry_supersedes_old_manifest(self):
        path = self.root / "recovered.dng"
        path.touch()
        opts = batch.Options(self.root)
        with patch.object(batch, "_one", side_effect=OSError("missing")):
            first = batch.run([path], opts)
        with patch.object(batch, "_one", return_value=self.root / "recovered.png"):
            batch.run(*recovery_plan(first.manifest), previous=first.manifest)
        with self.assertRaises(ValueError):
            recovery_plan(first.manifest)

    def test_unstarted_files_beyond_history_limit(self):
        paths = [self.root / f"{n}.dng" for n in range(1001)]
        cancel = Event()
        cancel.set()
        opts = batch.Options(self.root, frame=True)
        result = batch.run(paths, opts, cancel)
        self.assertEqual(recovery_plan(result.manifest), (paths, opts))

    def test_restore_missing_only(self):
        source = self.root / "A.dng"
        write_dng(source)
        recipe = recipes.recipe_path(source)
        profile = recipes.camera_profile_path("d"*64)
        recipes.save_recipe(recipe, Edit(exposure=1))
        recipes.save_recipe(profile, Edit(profile="standard"))
        output = self.root / "backup.zip"
        self.assertEqual(archive.backup(output), (2, 0))
        with self.assertRaises(FileExistsError):
            archive.backup(output)
        recipes.save_recipe(recipe, Edit(exposure=2))
        profile.unlink()
        self.assertEqual(archive.restore(output), (1, 1))
        self.assertEqual(recipes.read_recipe(recipe).exposure, 2)
        self.assertEqual(recipes.read_recipe(profile).profile, "standard")

    def test_restore_rejects_invalid_before_writing(self):
        path = self.root / "unsafe.zip"
        with ZipFile(path, "w") as z:
            z.writestr("edits/" + "a"*64 + ".json", '{"version":2,"edit":{}}')
            z.writestr("../outside.json", "{}")
        with self.assertRaises(ValueError):
            archive.restore(path)
        self.assertFalse((self.root / "outside.json").exists())
        self.assertFalse((self.root / "NDEX/RAW/edits").exists())
