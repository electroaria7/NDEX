"""Compare window: loading off the UI thread, real pixels when zoomed, four panes, sharpness and bursts."""
from __future__ import annotations

import tempfile
import threading
import tkinter as tk
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from tkinter import ttk
from unittest.mock import patch

from PIL import Image, ImageFilter

from dsb_image_manager.dsb_image_manager.ui import compare
from dsb_image_manager.dsb_image_manager.ui.compare import Comparison
from ndex_common.settings import get_section

from test_grid_view import make_app_fixture, open_app, pump


def detail(blur=0, size=(240, 160)):
    """A checkerboard: the more it is blurred, the less sharp it measures."""
    board = Image.new("L", size)
    board.putdata([255 * ((x // 4 + y // 4) % 2) for y in range(size[1]) for x in range(size[0])])
    return (board.filter(ImageFilter.GaussianBlur(blur)) if blur else board).convert("RGB")


def widgets(parent, kind):
    found = [child for child in parent.winfo_children() if isinstance(child, kind)]
    for child in parent.winfo_children():
        found += widgets(child, kind)
    return found


class CompareFunctionTests(unittest.TestCase):
    def test_sharpness_follows_blur_in_the_chosen_area_only(self):
        sharp, soft = detail(), detail(2)
        self.assertGreater(compare.sharpness(sharp, (.5, .5)), 5 * compare.sharpness(soft, (.5, .5)))
        half = sharp.copy()
        half.paste(soft.crop((0, 0, 120, 160)), (0, 0))  # only the left half is out of focus
        self.assertGreater(compare.sharpness(half, (.8, .5)), 5 * compare.sharpness(half, (.2, .5)))
        self.assertEqual(compare.sharpness(half, (5, -3)), compare.sharpness(half, (1, 0)))  # clamped to the photo
        self.assertEqual(compare.sharpness(Image.new("RGB", (2, 2)), (.5, .5)), 0)

    def test_decode_reports_the_upright_full_size_of_a_reduced_preview(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "side.jpg"
            exif = Image.Exif()
            exif[0x0112] = 6  # the camera was held upright
            detail(size=(400, 200)).save(path, exif=exif)
            preview, full = compare.decode(path, 100)
            self.assertEqual((preview.size, full, preview.mode), ((50, 100), (200, 400), "RGB"))
            self.assertEqual(compare.decode(path)[0].size, (200, 400))

    def test_viewport_and_window_agree_at_any_zoom(self):
        left, top, width, height, scale = compare.window((2400, 1600), (600, 600), (.5, .5), 4)
        self.assertEqual((left, top, width, height, scale), (900, 500, 600, 600, 1))
        self.assertEqual(compare.viewport(Image.new("RGB", (2400, 1600)), (600, 600), (.5, .5), 4).size, (600, 600))
        self.assertEqual(compare.window((2400, 1600), (600, 600), (0, 1), 4)[:2], (0, 1000))  # stays inside


class CompareWindowTests(unittest.TestCase):
    COUNT = 6
    BLUR = (1.2, 0, 2, .6, 1.6, .3)  # per photo, in list order

    def setUp(self):
        self.root, self.source, self.result = make_app_fixture(self, self.COUNT)
        self.app = open_app(self, self.source, self.result)
        self.rows = list(self.app.records)
        for row, blur in zip(self.rows, self.BLUR):
            detail(blur).save(row.display_source, quality=95)

    def open(self, count=2, candidates=None, index=0):
        view = Comparison(self.app, self.rows[0], self.rows[1:] if candidates is None else candidates, index, count)
        self.addCleanup(view.destroy)
        self.assertTrue(pump(self.app, 5, lambda: all(view.photos)))
        return view

    def test_photos_are_decoded_off_the_ui_thread_and_kept_for_the_way_back(self):
        threads, decode = [], compare.decode

        def watched(source, edge=0):
            threads.append(threading.current_thread())
            return decode(source, edge)

        with patch.object(compare, "decode", watched):
            view = self.open(index=1)
            self.assertTrue(pump(self.app, 5, lambda: not view._wanted))
            self.assertTrue(threads)
            self.assertNotIn(threading.main_thread(), threads)
            view.move(1)
            self.assertTrue(pump(self.app, 5, lambda: all(view.photos) and not view._wanted))
            seen = len(threads)
            view.move(-1)  # both photos and the neighbours are still held
            self.assertTrue(pump(self.app, 5, lambda: all(view.photos)))
            self.assertEqual(len(threads), seen)
        self.assertLessEqual(len(view._previews), compare.CACHED)

    def test_an_unreadable_photo_says_so_and_leaves_the_other_panes_working(self):
        self.rows[1].display_source.write_bytes(b"not a photo")
        self.rows[1].thumbnail_path = None
        view = Comparison(self.app, self.rows[0], self.rows[1:], 0)
        self.addCleanup(view.destroy)
        self.assertTrue(pump(self.app, 5, lambda: view.photos[0] and not view._wanted))
        pump(self.app, .1)
        self.assertIsNone(view.photos[1])
        self.assertEqual(view.panes[1].itemcget(view.panes[1].find_all()[0], "text"), compare._("No preview"))
        view.measure(1, 5, 5)  # nothing to measure there
        self.assertIsNone(view.area)

    def test_zooming_past_the_preview_loads_every_pixel_and_shows_the_real_scale(self):
        large = detail().resize((2400, 1600), Image.Resampling.NEAREST)
        for row in self.rows[:2]:
            large.save(row.display_source, quality=90)
        with patch.object(compare, "FIT_EDGE", 1200):
            view = self.open()
            self.assertEqual([image.size for image in view.images], [(1200, 800)] * 2)
            self.assertEqual(view.size(0), (2400, 1600))
            fit = min(view.panes[0].winfo_width() / 2400, view.panes[0].winfo_height() / 1600)
            self.assertLess(fit, 1)
            self.assertIn(f"{round(fit * 100)}%", view.labels[0].cget("text"))
            view.set_zoom(view.unit_zoom())
            self.assertTrue(pump(self.app, 10, lambda: [image.size for image in view.images] == [(2400, 1600)] * 2))
            pump(self.app, .1)
            for side in (0, 1):
                self.assertIn("100%", view.labels[side].cget("text"))
                self.assertEqual(view.photos[side].width(), view.panes[side].winfo_width())
            view.set_zoom(1)  # fitting again draws from the small preview, the pixels stay ready
            pump(self.app, .2)
            self.assertEqual(view.images[0].size, (1200, 800))
            self.assertEqual(set(view._details), {self.rows[0].id, self.rows[1].id})
            view.move(1)  # the reference keeps its pixels, the candidate that left gives them up
            self.assertEqual(set(view._details), {self.rows[0].id})

    def test_four_panes_hold_the_reference_and_slide_through_the_candidates(self):
        view = self.open(4)
        ids = [row.id for row in self.rows]
        self.assertEqual([view.record(side).id for side in range(4)], ids[:4])
        self.assertTrue(all(cell.winfo_ismapped() for cell in view.cells))
        view.move(1)
        self.assertTrue(pump(self.app, 5, lambda: all(view.photos)))
        self.assertEqual([view.record(side).id for side in range(4)], [ids[0], *ids[2:5]])
        view.mark(3, 5)
        view.mark(0, "Reject")
        self.assertEqual([row.rating for row in self.rows], [0, 0, 0, 0, 5, 0])
        self.assertEqual([row.pick_status for row in self.rows][:2], ["Reject", "Unrated"])
        view.arrange(2)
        pump(self.app, .2)
        self.assertEqual((view.count, len(view.photos)), (2, 2))
        self.assertEqual([cell.winfo_ismapped() for cell in view.cells], [1, 1, 0, 0])
        view.destroy()
        pair = self.open(4, self.rows[1:2])  # two photos cannot fill four panes
        self.assertEqual(pair.count, 2)
        self.assertEqual(str(pair.layout.cget("state")), "disabled")
        three = Comparison(self.app, self.rows[0], self.rows[1:3], 0, 4)
        self.addCleanup(three.destroy)
        self.assertEqual(three.count, 3)

    def test_right_click_scores_the_same_area_and_sorts_candidates_by_sharpness(self):
        view = self.open(4)
        self.assertEqual(str(view.sort.cget("state")), "disabled")
        pane = view.panes[2]
        view.measure(2, pane.winfo_width() // 2, pane.winfo_height() // 2)
        self.assertEqual([round(value, 2) for value in view.area], [.5, .5])
        self.assertTrue(pump(self.app, 10, lambda: len(view.scores) == 4))
        pump(self.app, .1)
        best = compare._("Sharpness {score}").format(score=100)
        self.assertIn(best, view.labels[1].cget("text"))  # the unblurred photo
        self.assertNotIn(best, view.labels[2].cget("text"))
        self.assertTrue(all(pane.find_withtag("all")[-1:] for pane in view.panes))  # the area is outlined
        view.rank()
        self.assertTrue(pump(self.app, 10, lambda: not view.sorting))
        order = sorted(range(1, self.COUNT), key=lambda i: self.BLUR[i])
        self.assertEqual([row.id for row in view.candidates], [self.rows[i].id for i in order])
        self.assertEqual((view.reference.id, view.index), (self.rows[0].id, 0))
        self.assertTrue(pump(self.app, 5, lambda: all(view.photos)))
        self.assertIn(best, view.labels[1].cget("text"))
        view.measure(0, 0, 0)  # outside the picture: the area stays
        self.assertEqual([round(value, 2) for value in view.area], [.5, .5])

    def test_burst_list_follows_the_gap_and_opens_the_burst_side_by_side(self):
        start = datetime(2026, 12, 24, 10, 0, 0, 250000)
        # 0–2: 0.2 s apart; 3: 0.8 s later; 4, 5: far away and 2 s apart.
        for row, offset in zip(self.rows, (0, .2, .4, 1.2, 60, 62)):
            row.capture_datetime = start + timedelta(seconds=offset)
        self.app.compare_bursts()
        dialog = next(w for w in self.app.winfo_children() if isinstance(w, tk.Toplevel))
        self.addCleanup(lambda: dialog.winfo_exists() and dialog.destroy())
        listing, choice = widgets(dialog, ttk.Treeview)[0], widgets(dialog, ttk.Combobox)[0]
        counts = lambda: [listing.set(item, "count") for item in listing.get_children()]  # noqa: E731
        self.assertEqual(counts(), ["4"])  # one second by default
        self.assertEqual(listing.set("0", "time"), "2026-12-24 10:00:00.25")  # hundredths tell shots apart
        choice.set(compare._("{seconds} s").format(seconds="0.3"))
        choice.event_generate("<<ComboboxSelected>>")
        pump(self.app, .1)
        self.assertEqual(counts(), ["3"])
        self.assertEqual(get_section("image_manager")["burst_gap"], .3)
        choice.set(compare._("{seconds} s").format(seconds="2"))
        choice.event_generate("<<ComboboxSelected>>")
        pump(self.app, .1)
        self.assertEqual(counts(), ["4", "2"])
        listing.selection_set("0")
        widgets(dialog, ttk.Button)[0].invoke()
        self.assertFalse(dialog.winfo_exists())
        view = next(w for w in self.app.winfo_children() if isinstance(w, Comparison))
        self.addCleanup(view.destroy)
        self.assertEqual((view.count, [view.record(side).id for side in range(4)]),
                         (4, [row.id for row in self.rows[:4]]))


if __name__ == "__main__":
    unittest.main()
