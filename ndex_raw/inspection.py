"""Display-only overlays. Compute RGB distributions before painting warnings."""
import numpy as np
from PySide6.QtCore import QPointF
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath
from PySide6.QtWidgets import QWidget

from ndex_raw import engine, masks


def inspect_pixels(pixels, shadows=False, highlights=False, overlay=None):
    counts = np.zeros((3, 256), dtype=np.int64)
    for y in range(0, len(pixels), 256):
        region = pixels[y:y+256]
        for c in range(3):
            counts[c] += np.bincount(region[..., c].ravel(), minlength=256)
        if overlay:
            amount = masks.weights(*overlay, y, len(region))[..., None] * .55
            region[:] = region*(1-amount) + np.array([255, 65, 95], np.float32)*amount
        elif shadows or highlights:
            dark = np.min(region, axis=2) == 0 if shadows else None
            bright = np.max(region, axis=2) == 255 if highlights else None
            if shadows:
                region[dark] = (36, 101, 255)
            if highlights:
                region[bright] = (255, 46, 61)
    return engine.as_qimage(pixels), counts


def native(linear, edit, gear, neural, compare, warnings, overlay=None):
    pixels = engine.render(linear, edit, lens=gear.optics, iso=gear.iso, neural=neural)
    context = (overlay, linear.shape, edit, gear.optics) if overlay else None
    after, counts = inspect_pixels(pixels, *warnings, context)
    del pixels
    before = QImage()
    if compare:
        original = engine.Edit(crop=edit.crop, angle=edit.angle)
        before = engine.as_qimage(engine.render_corrected(linear, original))
    return after, before, counts


class Histogram(QWidget):
    counts = None

    def __init__(self):
        super().__init__()
        self.setFixedHeight(78)

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#131417"))
        w, h = self.width(), self.height()
        p.setPen(QColor("#303136"))
        for i in (1, 2, 3):
            p.drawLine(i*w//4, 0, i*w//4, h)
        if self.counts is not None:
            curves = np.sqrt(self.counts)
            curves *= (h-5) / max(1, curves.max())
            p.setRenderHint(QPainter.Antialiasing)
            p.setCompositionMode(QPainter.CompositionMode_Plus)
            for curve, color in zip(curves, ("#ff455a", "#47db7f", "#498bff")):
                shape = QPainterPath(QPointF(0, h))
                for i, height in enumerate(curve):
                    shape.lineTo(i*(w-1)/255, h-height)
                shape.lineTo(w-1, h)
                ink = QColor(color)
                ink.setAlpha(100)
                p.fillPath(shape, ink)
                ink.setAlpha(185)
                p.setPen(ink)
                p.drawPath(shape)
        p.end()
