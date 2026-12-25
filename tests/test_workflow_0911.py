"""Cross-app checks for NDEX 0.9.11, with isolated photos and preferences."""
from datetime import datetime
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

from dsb_image_manager.dsb_image_manager.core.models import burst_groups
from dsb_image_manager.dsb_image_manager.services.catalog import Catalog
from dsb_image_manager.dsb_image_manager.services.metadata import metadata_from_exiftool_row
from dsb_image_manager.dsb_image_manager.services.scanner import ImageScanner
from ndex_common import raw_journal, report
from ndex_frame.core.models import SourceItem
from ndex_frame.services import project
from ndex_frame.services.presets import PresetStore
from ndex_frame.ui.workspace import WorkspaceState
from ndex_raw import batch, engine
from ndex_raw.recovery import recovery_plan
from ndex_raw.tests.sensor import write_dng


def write_jpg(path, stamp="", fraction="", color="gray"):
    exif = Image.Exif()
    exif[272] = "TestCam"
    if stamp:
        detail = exif.get_ifd(0x8769)
        detail[36867] = stamp
        if fraction:
            detail[37521] = fraction
    Image.new("RGB", (64, 48), color).save(path, "JPEG", exif=exif)


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        # Resolved, as Frame's importer spells its photos: a CI temp folder has a short name.
        self.root = Path(tmp.name).resolve()
        env = patch.dict(os.environ, LOCALAPPDATA=tmp.name)
        env.start()
        self.addCleanup(env.stop)

    def test_burst_times_keep_fractions_through_scan_catalog_and_upgrade(self):
        photos = self.root / "photos"
        photos.mkdir()
        shots = {"A.jpg": ("2026:12:24 10:00:00", "01"), "B.jpg": ("2026:12:24 10:00:01", "99"),
                 "Z_first.jpg": ("2026:12:24 10:00:05", "10"), "A_second.jpg": ("2026:12:24 10:00:05", "60")}
        for name, (stamp, fraction) in shots.items():
            write_jpg(photos / name, stamp, fraction)
        result = ImageScanner().scan(photos)
        rows = {row.file_path.name: row for row in result.records}
        self.assertEqual(rows["B.jpg"].capture_datetime, datetime(2026, 12, 24, 10, 0, 1, 990000))
        self.assertEqual(rows["Z_first.jpg"].capture_datetime.microsecond, 100000)

        def names(gap):
            return [[row.file_path.name for row in group] for group in burst_groups(result.records, gap)]
        # A and B are 1.98 s apart; whole seconds used to put them one second apart.
        self.assertEqual(names(1), [["Z_first.jpg", "A_second.jpg"]])
        self.assertEqual(names(2), [["A.jpg", "B.jpg"], ["Z_first.jpg", "A_second.jpg"]])
        self.assertEqual(names(.3), [])

        # A catalog written before 0.9.11 holds whole seconds and no version marker.
        catalog = Catalog(result.catalog_path)
        catalog.update_selection(rows["B.jpg"].id, rating=4)
        catalog.close()
        with sqlite3.connect(result.catalog_path) as db:
            # File times stay in whole seconds: their text decides whether a file changed.
            self.assertEqual({len(text) for (text,) in db.execute("SELECT file_modified_datetime FROM images")}, {19})
            db.execute("UPDATE images SET capture_datetime = substr(capture_datetime, 1, 19)")
            db.execute("DELETE FROM settings WHERE key = 'metadata_version'")
        db.close()
        again = {row.file_path.name: row for row in ImageScanner().scan(photos).records}
        self.assertEqual(again["B.jpg"].capture_datetime, rows["B.jpg"].capture_datetime)
        self.assertEqual(again["B.jpg"].rating, 4)
        self.assertEqual(again["B.jpg"].thumbnail_path, rows["B.jpg"].thumbnail_path)
        stored = Catalog(result.catalog_path)
        self.addCleanup(stored.close)
        self.assertEqual(stored.get_setting("metadata_version"), "2")
        self.assertEqual(stored.records_by_path()[str(rows["A.jpg"].file_path)].capture_datetime.microsecond, 10000)

    def test_exiftool_fractions_apply_only_to_the_original_time(self):
        def moment(**row):
            return metadata_from_exiftool_row(row).capture_datetime
        base = datetime(2026, 12, 24, 10, 0, 1)
        self.assertEqual(moment(DateTimeOriginal="2026-12-24 10:00:01", SubSecTimeOriginal=5),
                         base.replace(microsecond=500000))
        self.assertEqual(moment(DateTimeOriginal="2026-12-24 10:00:01", SubSecTimeOriginal="05"),
                         base.replace(microsecond=50000))
        self.assertEqual(moment(SubSecDateTimeOriginal="2026:12:24 10:00:01.25+09:00", SubSecTimeOriginal=99),
                         base.replace(microsecond=250000))
        self.assertEqual(moment(DateTimeOriginal="2026-12-24 10:00:01", SubSecTimeOriginal="x"), base)
        self.assertEqual(moment(CreateDate="2026-12-24 10:00:01", SubSecTimeOriginal=5), base)

    def test_raw_exports_carry_capture_time_and_shutter_speed(self):
        source = self.root / "촬영.dng"
        write_dng(source, lens="NDEX 50mm", taken="2026:12:24 10:00:01", subsecond="42", shutter=(1, 250))
        pixels, gear = engine.decode_photo(source)
        self.assertAlmostEqual(gear.exposure, 1 / 250, places=5)
        if not gear.model:
            self.skipTest("ExifTool is not available")
        self.assertEqual((gear.taken, gear.subsecond, gear.offset), ("2026:12:24 10:00:01", "42", ""))
        for name in ("out.jpg", "out.png"):
            path = engine.export(pixels, engine.Edit(), self.root / name, gear)
            with Image.open(path) as image:
                detail = image.getexif().get_ifd(0x8769)
            self.assertEqual((detail[36867], detail[37521]), ("2026:12:24 10:00:01", "42"))
            self.assertAlmostEqual(float(detail[33434]), 1 / 250, places=5)
            self.assertNotIn(36881, detail)
        # A photo without a readable clock gets no invented date.
        plain = self.root / "plain.dng"
        write_dng(plain, lens="NDEX 50mm")
        pixels, gear = engine.decode_photo(plain)
        with Image.open(engine.export(pixels, engine.Edit(), self.root / "plain.jpg", gear)) as image:
            self.assertNotIn(36867, image.getexif().get_ifd(0x8769))

    def test_export_finished_just_before_a_crash_is_not_repeated(self):
        photos = [self.root / f"shot{i}.dng" for i in range(3)]
        for photo in photos:
            write_dng(photo)
        job = raw_journal.plan(photos, batch.Options(self.root), None)
        with raw_journal.Journal(job) as journal:
            first = batch._one(photos[0], batch.Options(self.root), batch.Event(), journal.attempt)
            journal.complete(dict(status="exported", destination=str(first)))
            # The second file is written, then the process ends before its result is logged.
            second = batch._one(photos[1], batch.Options(self.root), batch.Event(), journal.attempt)
        unwritten = raw_journal.plan([self.root / "other.dng"], batch.Options(self.root / "elsewhere"), None)
        with raw_journal.Journal(unwritten) as journal:
            journal.attempt(self.root / "elsewhere" / "other_NDEX.png")  # named, never written
        raw_journal.recover_interrupted()
        reports = report.recent_reports()
        recovered = next(r for r in reports if r.counts["exported"])
        self.assertEqual([r.counts for r in reports if r is not recovered],
                         [{"exported": 0, "failed": 0, "pending": 1}])
        self.assertEqual(recovered.counts, {"exported": 2, "failed": 0, "pending": 1})
        self.assertEqual(recovery_plan(recovered.manifest_path)[0], photos[2:])
        result = batch.run(*recovery_plan(recovered.manifest_path), previous=recovered.manifest_path)
        self.assertFalse(result.errors)
        self.assertEqual(sorted(p.name for p in self.root.glob("*.png")),
                         ["shot0_NDEX.png", "shot1_NDEX.png", "shot2_NDEX.png"])
        self.assertEqual(second.name, "shot1_NDEX.png")
        for saved in report.recent_reports():
            self.assertNotIn('"attempt"', saved.manifest_path.read_text(encoding="utf-8"))

    def _frame_project(self, folder, names):
        store = PresetStore(self.root / "presets")
        photos = []
        for name in names:
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            Image.new("RGB", (20, 10)).save(folder / name)
            photos.append(SourceItem(folder / name, 20, 10, False))
        state = WorkspaceState(photos, working_frame=store.default_frame(), output_profile=store.default_output())
        state.select(photos[1].path)
        state.set_selected_framing(.6, .3, -.2)
        return state, photos

    def test_frame_project_follows_its_photos_to_a_renamed_drive(self):
        old = self.root / "drive E" / "shoot"
        state, photos = self._frame_project(old, ["a.png", "sub/b.png"])
        project.save(old / "layout.ndexframe", state)
        moved = self.root / "drive F"
        (self.root / "drive E").rename(moved)
        loaded = project.load(moved / "shoot" / "layout.ndexframe")
        self.assertEqual(len(loaded.missing()), 2)
        found = loaded.located(moved / "shoot")
        self.assertEqual(found.missing(), [])
        self.assertEqual(found.paths, [(moved / "shoot" / "a.png").resolve(), (moved / "shoot" / "sub" / "b.png").resolve()])
        self.assertEqual(found.selected, found.paths[1])
        self.assertEqual(found.overrides[found.paths[1]].source_path, found.paths[1])
        self.assertEqual(found.overrides[found.paths[1]].photo_scale, .6)

    def test_frame_project_relocates_and_opens_without_missing_photos(self):
        old = self.root / "old"
        state, photos = self._frame_project(old, ["a.png", "sub/b.png", "sub/c.png"])
        saved = self.root / "elsewhere" / "layout.ndexframe"
        saved.parent.mkdir()
        project.save(saved, state)
        new = self.root / "new"
        old.rename(new)
        (new / "sub" / "c.png").unlink()
        loaded = project.load(saved).located(saved.parent)
        self.assertEqual(len(loaded.missing()), 3)
        self.assertIs(loaded.relocated(self.root / "elsewhere"), loaded)
        found = loaded.relocated(new)
        self.assertEqual(found.paths[:2], [new / "a.png", new / "sub" / "b.png"])
        self.assertEqual(found.missing(), [old / "sub" / "c.png"])
        # Another spelling of the folder gives the same photos, so the importer's paths still match.
        self.assertEqual(loaded.relocated(new / "sub" / "..").paths, found.paths)
        rest = found.without(found.missing())
        self.assertEqual((rest.paths, rest.selected), ([new / "a.png", new / "sub" / "b.png"], new / "sub" / "b.png"))
        self.assertIsNone(loaded.without(loaded.paths))
        # A photo that fails to load is left out as well; the layout of the others stays.
        state.replace_sources([])
        self.assertTrue(rest.apply(state, [SourceItem(new / "sub" / "b.png", 20, 10, False)]))
        self.assertEqual([s.path for s in state.sources], [new / "sub" / "b.png"])
        self.assertEqual(state.effective_framing(new / "sub" / "b.png"), (.6, .3, -.2))
        # Two missing photos with one name never collapse into the same file.
        twins, _photos = self._frame_project(self.root / "t", ["x/same.png", "y/same.png"])
        project.save(saved, twins)
        (self.root / "t" / "x" / "same.png").rename(self.root / "elsewhere" / "same.png")
        (self.root / "t" / "y" / "same.png").unlink()
        found = project.load(saved).relocated(self.root / "elsewhere")
        self.assertEqual(found.paths[0], self.root / "elsewhere" / "same.png")
        self.assertEqual(len(found.missing()), 1)


if __name__ == "__main__":
    unittest.main()
