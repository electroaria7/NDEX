"""Two previews sharing the same normalized center and fit-relative zoom."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageOps, ImageTk

from ndex_common.i18n import _


def viewport(image, size, center, zoom):
    """Resize only visible pixels, including when a large view is zoomed in."""
    w, h = size
    scale = min(w / image.width, h / image.height) * zoom
    cw, ch = min(image.width, w / scale), min(image.height, h / scale)
    left = max(0, min(image.width - cw, image.width * center[0] - cw / 2))
    top = max(0, min(image.height - ch, image.height * center[1] - ch / 2))
    return image.resize((max(1, round(cw * scale)), max(1, round(ch * scale))),
                        Image.Resampling.BILINEAR,
                        box=(left, top, min(image.width, left + cw), min(image.height, top + ch)))


class Comparison(tk.Toplevel):
    def __init__(self, parent, reference, candidates, index):
        super().__init__(parent)
        self.title(_("Compare photos"))
        self.geometry(f"{min(1380, self.winfo_screenwidth()-70)}x{min(860, self.winfo_screenheight()-100)}")
        self.transient(parent)
        self.owner = parent
        self.reference = reference
        self.candidates = candidates
        self.index = index
        self.zoom = 1
        self.center = (.5, .5)
        self.pending = None
        self.images = [None, None]
        self.photos = [None, None]
        self.labels, self.panes = [], []
        toolbar = ttk.Frame(self, padding=8)
        toolbar.pack(fill="x")
        ttk.Button(toolbar, text="‹", width=4, command=lambda: self.move(-1)).pack(side="left")
        self.counter = ttk.Label(toolbar, anchor="center", width=12)
        self.counter.pack(side="left")
        ttk.Button(toolbar, text="›", width=4, command=lambda: self.move(1)).pack(side="left")
        ttk.Button(toolbar, text=_("Fit both"), command=lambda: self.set_zoom(1)).pack(side="left", padx=8)
        self.scale_label = ttk.Label(toolbar)
        self.scale_label.pack(side="left")
        ttk.Button(toolbar, text=_("Close"), command=self.destroy).pack(side="right")
        ttk.Label(toolbar, text=_("Wheel to zoom · drag to pan · ←/→ change candidate")).pack(side="right", padx=8)
        body = tk.Frame(self, bg="#444853")
        body.pack(fill="both", expand=True)
        body.rowconfigure(1, weight=1)
        for side in range(2):
            body.columnconfigure(side, weight=1, uniform="pair")
            title = tk.Label(body, bg="#282c33", fg="#f4f5f7", width=1, pady=8)
            title.grid(row=0, column=side, sticky="ew")
            pane = tk.Canvas(body, bg="#16191e", highlightthickness=0, width=1, height=1)
            pane.grid(row=1, column=side, sticky="nsew", padx=(side, 0))
            pane.bind("<Configure>", self.schedule)
            pane.bind("<MouseWheel>", lambda e: self.zoom_by(1 if e.delta > 0 else -1))
            pane.bind("<Button-4>", lambda e: self.zoom_by(1))
            pane.bind("<Button-5>", lambda e: self.zoom_by(-1))
            pane.bind("<ButtonPress-1>", lambda e: setattr(self, "drag", (e.x, e.y, self.center)))
            pane.bind("<B1-Motion>", self.pan)
            pane.bind("<Double-Button-1>", lambda e: self.set_zoom(1 if self.zoom > 1 else 2))
            self.labels.append(title)
            self.panes.append(pane)
            controls = ttk.Frame(body, padding=6)
            controls.grid(row=2, column=side, sticky="ew")
            for key, label in (("Pick", _("Pick")), ("Reject", _("Reject")), ("Unrated", _("Clear"))):
                ttk.Button(controls, text=label, width=7,
                           command=lambda i=side, k=key: self.mark(i, k)).pack(side="left")
            for rating in range(6):
                ttk.Button(controls, width=3, text=str(rating),
                           command=lambda i=side, k=rating: self.mark(i, k)).pack(side="left")
        self.bind("<Escape>", lambda e: self.destroy())
        self.bind("<Left>", lambda e: self.move(-1))
        self.bind("<Right>", lambda e: self.move(1))
        self.bind("<plus>", lambda e: self.zoom_by(1))
        self.bind("<minus>", lambda e: self.zoom_by(-1))
        self.load(0)
        self.move(0)
        self.grab_set()
        self.focus_set()

    def record(self, side):
        return self.candidates[self.index] if side else self.reference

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

    def load(self, side):
        record = self.record(side)
        self.images[side] = None
        for source in (record.display_source, record.thumbnail_path):
            if not source:
                continue
            try:
                with Image.open(source) as original:
                    original.thumbnail((4096, 4096))
                    self.images[side] = ImageOps.exif_transpose(original).convert("RGB")
                break
            except (ValueError, OSError, Image.DecompressionBombError):
                continue

    def move(self, delta):
        self.index = (self.index + delta) % len(self.candidates)
        self.counter.configure(text=f"{self.index + 1} / {len(self.candidates)}")
        self.load(1)
        self.schedule()

    def zoom_by(self, direction):
        self.set_zoom(self.zoom * (1.25 ** direction))

    def set_zoom(self, value):
        self.zoom = max(1, min(12, value))
        if self.zoom == 1:
            self.center = (.5, .5)
        self.schedule()

    def pan(self, event):
        image = self.images[self.panes.index(event.widget)]
        if image is None or self.zoom == 1 or not hasattr(self, "drag"):
            return
        x, y, (cx, cy) = self.drag
        scale = self.zoom * min(event.widget.winfo_width() / image.width, event.widget.winfo_height() / image.height)
        self.center = (max(0, min(1, cx + (x-event.x) / (scale*image.width))),
                       max(0, min(1, cy + (y-event.y) / (scale*image.height))))
        self.schedule()

    def schedule(self, event=None):
        if self.pending is None:
            self.pending = self.after(20, self.render)

    def render(self):
        self.pending = None
        self.scale_label.configure(text=f"×{self.zoom:.2f}")
        for side, pane in enumerate(self.panes):
            record = self.record(side)
            label = _("Candidate") if side else _("Reference")
            self.labels[side].configure(text=f"{label}   ·   {record.display_name}   {record.pick_glyph}  {'★'*record.rating}")
            w, h = pane.winfo_width(), pane.winfo_height()
            pane.delete("all")
            if self.images[side] is None:
                pane.create_text(w//2, h//2, text=_("No preview"), fill="white")
                continue
            crop = viewport(self.images[side], (w, h), self.center, self.zoom)
            self.photos[side] = ImageTk.PhotoImage(crop, master=self)
            pane.create_image(w//2, h//2, image=self.photos[side])

    def destroy(self):
        if self.pending is not None:
            self.after_cancel(self.pending)
        self.images.clear()
        self.photos.clear()
        super().destroy()
