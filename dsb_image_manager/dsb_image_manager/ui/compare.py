"""Up to four previews sharing the same normalized center and fit-relative zoom."""
from __future__ import annotations

from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from queue import Empty, SimpleQueue
import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageChops, ImageOps, ImageStat, ImageTk

from ndex_common.i18n import _

FIT_EDGE = 2560  # Long edge of the quick preview. Every pixel is decoded only when zoomed past it.
FULL_LIMIT = 80_000_000  # Larger photos stay at the quick preview: four of them would not fit in memory.
CACHED = 12
AREA = .12  # Side of the sharpness area, as a share of the photo's shorter edge.
UNREADABLE = (ValueError, OSError, Image.DecompressionBombError)


def window(image_size, size, center, zoom):
    """Visible part of an image: left, top, width and height in its pixels, and the screen scale."""
    (iw, ih), (w, h) = image_size, size
    scale = min(w / iw, h / ih) * zoom
    cw, ch = min(iw, w / scale), min(ih, h / scale)
    left = max(0, min(iw - cw, iw * center[0] - cw / 2))
    top = max(0, min(ih - ch, ih * center[1] - ch / 2))
    return left, top, cw, ch, scale


def viewport(image, size, center, zoom):
    """Resize only visible pixels, including when a large view is zoomed in."""
    left, top, cw, ch, scale = window(image.size, size, center, zoom)
    return image.resize((max(1, round(cw * scale)), max(1, round(ch * scale))),
                        Image.Resampling.BILINEAR,
                        box=(left, top, min(image.width, left + cw), min(image.height, top + ch)))


def decode(source, edge=0):
    """The photo upright in RGB, and its full pixel size. edge=0 keeps every pixel."""
    with Image.open(source) as original:
        full = original.size
        if original.getexif().get(0x0112) in (5, 6, 7, 8):  # stored on its side
            full = full[::-1]
        if edge:
            # A JPEG is decoded at the nearest reduced size. The request must have the photo's
            # shape: thumbnail() alone, or a square request, decodes a 24 MP photo in full first.
            ratio = edge / max(original.size)
            if ratio < 1:
                original.draft("RGB", (round(original.width * ratio), round(original.height * ratio)))
                original.thumbnail((edge, edge), Image.Resampling.BILINEAR, reducing_gap=None)
        turned = ImageOps.exif_transpose(original)
    return (turned if turned.mode == "RGB" else turned.convert("RGB")), full


def sharpness(image, center):
    """Gradient energy of one square area, relative to its brightness.

    Only comparable between photos of the same size, for the same area."""
    side = min(image.width, image.height, max(32, round(min(image.size) * AREA)))
    if side < 3:
        return 0.
    left = round(max(0, min(image.width - side, image.width * center[0] - side / 2)))
    top = round(max(0, min(image.height - side, image.height * center[1] - side / 2)))
    area = image.crop((left, top, left + side, top + side)).convert("L")
    energy = 0.
    for dx, dy in ((1, 0), (0, 1)):
        step = ImageChops.difference(area.crop((dx, dy, side, side)), area.crop((0, 0, side - dx, side - dy)))
        energy += ImageStat.Stat(step).sum2[0] / (step.width * step.height)
    return energy / (ImageStat.Stat(area).mean[0] ** 2 + 1)


class Comparison(tk.Toplevel):
    def __init__(self, parent, reference, candidates, index, count=2):
        super().__init__(parent)
        self.title(_("Compare photos"))
        self.geometry(f"{min(1380, self.winfo_screenwidth()-70)}x{min(860, self.winfo_screenheight()-100)}")
        self.transient(parent)
        self.owner = parent
        self.reference = reference
        self.candidates = candidates
        self.index = index
        self.count = 0
        self.zoom = 1
        self.center = (.5, .5)
        self.pending = None
        self.images, self.photos = [], []
        self.area = None  # normalized center of the sharpness area
        self.scores = {}
        self.sorting = False
        self._previews = OrderedDict()  # photo id -> (quick preview, full size), or None when unreadable
        self._details = {}  # photo id -> every pixel, only for photos on screen
        self._failed = set()
        self._wanted = set()
        self._results = SimpleQueue()
        self._pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="compare")
        self._poll = None
        toolbar = ttk.Frame(self, padding=8)
        toolbar.pack(fill="x")
        ttk.Button(toolbar, text="‹", width=4, command=lambda: self.move(-1)).pack(side="left")
        self.counter = ttk.Label(toolbar, anchor="center", width=12)
        self.counter.pack(side="left")
        ttk.Button(toolbar, text="›", width=4, command=lambda: self.move(1)).pack(side="left")
        ttk.Button(toolbar, text=_("Fit"), command=lambda: self.set_zoom(1)).pack(side="left", padx=(8, 0))
        ttk.Button(toolbar, text="100%", command=lambda: self.set_zoom(self.unit_zoom())).pack(side="left", padx=(4, 8))
        self.layout = ttk.Button(toolbar, command=lambda: self.arrange(2 if self.count > 2 else 4))
        self.layout.pack(side="left")
        self.sort = ttk.Button(toolbar, text=_("Sort by sharpness"), command=self.rank, state="disabled")
        self.sort.pack(side="left", padx=8)
        self.note = ttk.Label(toolbar)
        self.note.pack(side="left")
        ttk.Button(toolbar, text=_("Close"), command=self.destroy).pack(side="right")
        ttk.Label(self, padding=(8, 0, 8, 6), text=_(
            "Wheel to zoom · drag to pan · ←/→ change candidate · right-click a detail to compare its sharpness"
        )).pack(fill="x")
        self.body = tk.Frame(self, bg="#444853")
        self.body.pack(fill="both", expand=True)
        self.cells, self.labels, self.panes = [], [], []
        for slot in range(4):
            cell = tk.Frame(self.body, bg="#444853")
            cell.rowconfigure(1, weight=1)
            cell.columnconfigure(0, weight=1)
            title = tk.Label(cell, bg="#282c33", fg="#f4f5f7", width=1, pady=8)
            title.grid(row=0, column=0, sticky="ew")
            pane = tk.Canvas(cell, bg="#16191e", highlightthickness=0, width=1, height=1)
            pane.grid(row=1, column=0, sticky="nsew")
            pane.bind("<Configure>", self.schedule)
            pane.bind("<MouseWheel>", lambda e: self.zoom_by(1 if e.delta > 0 else -1))
            pane.bind("<Button-4>", lambda e: self.zoom_by(1))
            pane.bind("<Button-5>", lambda e: self.zoom_by(-1))
            pane.bind("<ButtonPress-1>", lambda e: setattr(self, "drag", (e.x, e.y, self.center)))
            pane.bind("<B1-Motion>", self.pan)
            pane.bind("<Double-Button-1>", lambda e: self.set_zoom(1 if self.zoom > 1 else self.unit_zoom()))
            pane.bind("<Button-3>", lambda e, i=slot: self.measure(i, e.x, e.y))
            controls = ttk.Frame(cell, padding=6)
            controls.grid(row=2, column=0, sticky="ew")
            for key, label in (("Pick", _("Pick")), ("Reject", _("Reject")), ("Unrated", _("Clear"))):
                ttk.Button(controls, text=label, width=7,
                           command=lambda i=slot, k=key: self.mark(i, k)).pack(side="left")
            for rating in range(6):
                ttk.Button(controls, width=3, text=str(rating),
                           command=lambda i=slot, k=rating: self.mark(i, k)).pack(side="left")
            self.cells.append(cell)
            self.labels.append(title)
            self.panes.append(pane)
        self.bind("<Escape>", lambda e: self.destroy())
        self.bind("<Left>", lambda e: self.move(-1))
        self.bind("<Right>", lambda e: self.move(1))
        self.bind("<plus>", lambda e: self.zoom_by(1))
        self.bind("<minus>", lambda e: self.zoom_by(-1))
        self.arrange(count)
        self.grab_set()
        self.focus_set()

    def record(self, side):
        """The reference in the first pane, then consecutive candidates."""
        return self.candidates[(self.index + side - 1) % len(self.candidates)] if side else self.reference

    def arrange(self, count):
        """Show two panes side by side or four in a square, never more than there are photos."""
        self.count = max(2, min(count, 4, 1 + len(self.candidates)))
        rows = 2 if self.count > 2 else 1
        for slot, cell in enumerate(self.cells):
            cell.grid_forget()
            if slot < self.count:
                cell.grid(row=slot // 2 if rows > 1 else 0, column=slot % 2, sticky="nsew",
                          padx=(slot % 2, 0), pady=(slot // 2 if rows > 1 else 0, 0))
        for line in range(2):
            self.body.columnconfigure(line, weight=1, uniform="pair")
            self.body.rowconfigure(line, weight=int(line < rows), uniform="row" if line < rows else "")
        self.layout.configure(text=_("Show 2") if self.count > 2 else _("Show 4"),
                              state="normal" if len(self.candidates) > 1 else "disabled")
        self.show()

    def show(self):
        """Point every pane at its photo; the pixels arrive from the loader."""
        self.images, self.photos = [None] * self.count, [None] * self.count
        shown = {self.record(side).id for side in range(self.count)}
        self._details = {key: image for key, image in self._details.items() if key in shown}
        self.counter.configure(text=f"{self.index % len(self.candidates) + 1} / {len(self.candidates)}")
        for side in range(self.count):
            self.request(self.record(side))
        for step in (self.count - 1, -1):  # the neighbours are the likeliest next photos
            self.request(self.candidates[(self.index + step) % len(self.candidates)])
        if self.area:
            for side in range(self.count):
                self.score(self.record(side))
        self.schedule()

    def mark(self, side, value):
        record = self.record(side)
        if not self.owner.tree.exists(str(record.id)):
            return
        self.owner._restore_selection(record.id)
        if isinstance(value, int):
            self.owner.set_rating(value, advance=False)
        else:
            self.owner.set_pick(value, advance=False)
        self.schedule()

    # ---- loading: decode off the UI thread, hand the results back through a queue ----

    def request(self, record, full=False):
        key = ("image", record.id, full)
        if key in self._wanted or (record.id in (self._details if full else self._previews)):
            return
        self._wanted.add(key)
        self._pool.submit(self._load, key, record, 0 if full else FIT_EDGE)
        self._watch()

    def _load(self, key, record, edge):
        result = None
        for source in (record.display_source, record.thumbnail_path):
            if not source:
                continue
            try:
                result = decode(source, edge)
                break
            except UNREADABLE:
                continue
        self._results.put((key, result))

    def score(self, record):
        key = ("score", record.id, self.area)
        if self.area is None or record.id in self.scores or key in self._wanted:
            return
        self._wanted.add(key)
        self._pool.submit(self._measure, key, record, self._details.get(record.id))
        self._watch()

    def _measure(self, key, record, image):
        value = 0.
        for source in (record.display_source, record.thumbnail_path):
            if image is not None or not source:
                continue
            try:
                with Image.open(source) as probe:
                    edge = 0 if probe.width * probe.height <= FULL_LIMIT else FIT_EDGE
                image = decode(source, edge)[0]
            except UNREADABLE:
                continue
        if image is not None:
            value = sharpness(image, key[2])
        self._results.put((key, value))

    def _watch(self):
        if self._poll is None:
            self._poll = self.after(15, self._drain)

    def _drain(self):
        self._poll = None
        shown = {self.record(side).id for side in range(self.count)}
        changed = False
        try:
            while True:
                key, value = self._results.get_nowait()
                self._wanted.discard(key)
                kind, photo, detail = key
                if kind == "score":
                    if detail == self.area:
                        self.scores[photo] = value
                        changed = True
                elif not detail:
                    self._previews[photo] = value
                    changed |= photo in shown
                elif value is None:
                    self._failed.add(photo)
                elif photo in shown:
                    self._details[photo] = value[0]
                    changed = True
        except Empty:
            pass
        for key in [key for key in self._previews if key not in shown][:max(0, len(self._previews) - CACHED)]:
            del self._previews[key]
        if changed:
            self._ranked()
            self.schedule()
        if self._wanted:
            self._watch()

    # ---- view ----

    def size(self, side):
        """Full pixel size of a pane's photo, once its preview has arrived."""
        entry = self._previews.get(self.record(side).id)
        return entry[1] if entry else None

    def unit_zoom(self):
        """Zoom at which one pixel of the reference photo covers one screen pixel."""
        full = self.size(0)
        if not full:
            return 2
        return max(1, 1 / min(self.panes[0].winfo_width() / full[0], self.panes[0].winfo_height() / full[1]))

    def move(self, delta):
        self.index = (self.index + delta) % len(self.candidates)
        self.show()

    def zoom_by(self, direction):
        self.set_zoom(self.zoom * (1.25 ** direction))

    def set_zoom(self, value):
        self.zoom = max(1, min(max(12, 2 * self.unit_zoom()), value))
        if self.zoom == 1:
            self.center = (.5, .5)
        self.schedule()

    def pan(self, event):
        side = self.panes.index(event.widget)
        full = self.size(side) if side < self.count else None
        if not full or self.zoom == 1 or not hasattr(self, "drag"):
            return
        x, y, (cx, cy) = self.drag
        scale = self.zoom * min(event.widget.winfo_width() / full[0], event.widget.winfo_height() / full[1])
        self.center = (max(0, min(1, cx + (x-event.x) / (scale*full[0]))),
                       max(0, min(1, cy + (y-event.y) / (scale*full[1]))))
        self.schedule()

    def measure(self, side, x, y):
        """Compare the detail at a pane position: the same area of every photo on screen."""
        full = self.size(side) if side < self.count else None
        if not full:
            return
        w, h = self.panes[side].winfo_width(), self.panes[side].winfo_height()
        left, top, cw, ch, scale = window(full, (w, h), self.center, self.zoom)
        px = left + (x - (w - cw * scale) / 2) / scale
        py = top + (y - (h - ch * scale) / 2) / scale
        if not (0 <= px <= full[0] and 0 <= py <= full[1]):
            return
        self.area = (px / full[0], py / full[1])
        self.scores = {}
        self.sorting = False
        self.sort.configure(state="normal" if len(self.candidates) > 1 else "disabled")
        for pane in range(self.count):
            self.score(self.record(pane))
        self.schedule()

    def rank(self):
        """Measure every photo of this comparison, then put the sharpest candidates first."""
        if self.area is None:
            return
        self.sorting = True
        for record in (self.reference, *self.candidates):
            self.score(record)
        self._ranked()

    def _ranked(self):
        if not self.sorting:
            return
        rows = (self.reference, *self.candidates)
        done = sum(row.id in self.scores for row in rows)
        if done < len(rows):
            self.note.configure(text=_("Measuring sharpness… {done} of {total}").format(done=done, total=len(rows)))
            return
        self.sorting = False
        self.candidates = sorted(self.candidates, key=lambda row: -self.scores[row.id])
        self.index = 0
        self.show()

    def schedule(self, event=None):
        if self.pending is None:
            self.pending = self.after(20, self.render)

    def render(self):
        self.pending = None
        best = max(self.scores.values(), default=0)
        if not self.sorting:
            self.note.configure(text=f"×{self.zoom:.2f}")
        for side in range(self.count):
            pane, record = self.panes[side], self.record(side)
            w, h = pane.winfo_width(), pane.winfo_height()
            pane.delete("all")
            title = [_("Candidate") if side else _("Reference"), record.display_name,
                     f"{record.pick_glyph}  {'★'*record.rating}".strip()]
            entry = self._previews.get(record.id)
            if entry:
                self._previews.move_to_end(record.id)
                preview, full = entry
                left, top, cw, ch, scale = window(full, (w, h), self.center, self.zoom)
                image = preview
                if preview.width < full[0] and scale * full[0] > preview.width + 1:
                    # The reduced preview would be enlarged: draw from every pixel instead.
                    image = self._details.get(record.id, preview)
                    if image is preview and full[0] * full[1] <= FULL_LIMIT and record.id not in self._failed:
                        self.request(record, full=True)
                title.append(f"{round(scale * 100)}%")
                if getattr(record, "proxy_status", "") == "embedded_preview":
                    title.append(_("embedded preview"))
                if best and record.id in self.scores:
                    title.append(_("Sharpness {score}").format(score=round(100 * self.scores[record.id] / best)))
                self.images[side] = image
                self.photos[side] = ImageTk.PhotoImage(viewport(image, (w, h), self.center, self.zoom), master=self)
                pane.create_image(w//2, h//2, image=self.photos[side])
                if self.area:
                    half = min(full) * AREA / 2 * scale
                    x = (w - cw * scale) / 2 + (full[0] * self.area[0] - left) * scale
                    y = (h - ch * scale) / 2 + (full[1] * self.area[1] - top) * scale
                    pane.create_rectangle(x - half, y - half, x + half, y + half, outline="#ffd24a", width=2)
            else:
                waiting = record.id not in self._previews
                pane.create_text(w//2, h//2, fill="white", text=_("Loading…") if waiting else _("No preview"))
            self.labels[side].configure(text="   ·   ".join(part for part in title if part))

    def destroy(self):
        for job in (self.pending, self._poll):
            if job is not None:
                self.after_cancel(job)
        self.pending = self._poll = None
        self._pool.shutdown(wait=False, cancel_futures=True)
        self._previews.clear()
        self._details.clear()
        self.images.clear()
        self.photos.clear()
        super().destroy()
