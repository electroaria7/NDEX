"""Preview surface. Crop coordinates are fractions of the upright, levelled image."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen
from PySide6.QtWidgets import QWidget

from ndex_common.i18n import _


def clamp(value, lower=0.0, upper=1.0):
    return max(lower, min(upper, value))


def fit_crop(aspect: float, source_aspect: float):
    ratio = aspect / source_aspect
    w, h = min(1, ratio), min(1, 1 / ratio)
    return ((1 - w)/2, (1 - h)/2, w, h)


def drag_crop(start, corner, dx, dy, locked):
    x, y, w, h = start
    if not corner:
        return (clamp(x + dx, 0, 1-w), clamp(y + dy, 0, 1-h), w, h)
    west, north = "w" in corner, "n" in corner
    ax, ay = (x+w if west else x), (y+h if north else y)
    max_w, max_h = (ax if west else 1-ax), (ay if north else 1-ay)
    cw = clamp(w + (-dx if west else dx), .04, max_w)
    ch = clamp(h + (-dy if north else dy), .04, max_h)
    if locked:
        ratio = w/h
        cw = clamp(cw if abs(dx) > abs(dy*ratio) else ch*ratio,
                   max(.04, .04*ratio), min(max_w, max_h*ratio))
        ch = cw/ratio
    return (max(0, ax-cw) if west else ax, max(0, ay-ch) if north else ay, cw, ch)


class Canvas(QWidget):
    choose = Signal()
    cropped = Signal(tuple)
    levelled = Signal(float)
    sampled = Signal(float, float)
    sampling = False
    drawn = Signal(str, tuple)

    def __init__(self):
        super().__init__()
        self.after = QImage()
        self.before = QImage()
        self.message = ""
        self.crop = (0, 0, 1, 1)
        self.cropping = self.locked = self.leveling = False
        self.divider = .5
        self.native = False
        self.stroke = []
        self.tool = None
        self.pan = QPointF()
        self.panning = False
        self.anchor = None
        self.setMinimumSize(260, 220)
        self.setMouseTracking(True)

    def area(self):
        if self.after.isNull():
            return QRectF()
        if self.native:
            scale = self.devicePixelRatioF()
            w, h = self.after.width()/scale, self.after.height()/scale
            dx, dy = max(0, (w-self.width())/2), max(0, (h-self.height())/2)
            self.pan = QPointF(clamp(self.pan.x(), -dx, dx), clamp(self.pan.y(), -dy, dy))
            x = (self.width()-w)/2 + self.pan.x()
            y = (self.height()-h)/2 + self.pan.y()
            return QRectF(round(x*scale)/scale, round(y*scale)/scale, w, h)
        available = self.rect().adjusted(22, 14, -22, -14)
        size = self.after.size().scaled(available.size(), Qt.KeepAspectRatio)
        box = QRectF(0, 0, size.width(), size.height())
        box.moveCenter(QRectF(available).center())
        return box

    def crop_box(self):
        box = self.area()
        x, y, w, h = self.crop
        return QRectF(box.left()+x*box.width(), box.top()+y*box.height(), w*box.width(), h*box.height())

    def corners(self):
        box = self.crop_box()
        return {"nw": box.topLeft(), "ne": box.topRight(), "sw": box.bottomLeft(), "se": box.bottomRight()}

    def corner_at(self, point):
        return next((k for k, p in self.corners().items() if (p-point).manhattanLength() < 22), "")

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#101113"))
        if self.after.isNull():
            p.setPen(QColor("#e6e7eb"))
            font = p.font()
            font.setPixelSize(18)
            font.setBold(True)
            p.setFont(font)
            p.drawText(self.rect().adjusted(20, 0, -20, -40), Qt.AlignCenter | Qt.TextWordWrap,
                       self.message or _("Open a RAW file or drop it here"))
            if not self.message:
                p.setPen(QColor("#a9abb3"))
                font.setPixelSize(13)
                font.setBold(False)
                p.setFont(font)
                p.drawText(self.rect().translated(0, 23), Qt.AlignCenter, "CR3   CR2   ARW   NEF   DNG   ·   Ctrl + O")
            p.end()
            return
        box = self.area()
        p.setRenderHint(QPainter.SmoothPixmapTransform, not self.native)
        p.drawImage(box, self.after)
        if self.cropping:
            self.draw_crop(p, box)
        elif not self.before.isNull():
            visible = box.intersected(QRectF(self.rect()))
            x = visible.left() + self.divider * visible.width()
            p.save()
            p.setClipRect(QRectF(box.left(), box.top(), x-box.left(), box.height()))
            p.drawImage(box, self.before)
            p.restore()
            p.setPen(QPen(Qt.white, 2))
            p.drawLine(QPointF(x, box.top()), QPointF(x, box.bottom()))
            p.setRenderHint(QPainter.Antialiasing)
            p.setBrush(Qt.white)
            p.drawEllipse(QPointF(x, visible.center().y()), 15, 15)
            p.setPen(Qt.black)
            p.drawText(QRectF(x-15, visible.center().y()-15, 30, 30), Qt.AlignCenter, "‹  ›")
            tags = []
            if self.divider > 0:
                tags.append((visible.left()+12, _("Before")))
            if self.divider < 1:
                tags.append((visible.right()-72, _("After")))
            for left, name in tags:
                tag = QRectF(left, visible.top()+12, 60, 25)
                p.fillRect(tag, QColor(15, 16, 20, 205))
                p.setPen(Qt.white)
                p.drawText(tag, Qt.AlignCenter, name)
        if self.stroke:
            p.setClipRect(box)
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(QPen(QColor("#ff9b64"), 2))
            first, last = self.stroke[0], self.stroke[-1]
            if self.tool == "radial":
                radius = math.hypot(last.x()-first.x(), last.y()-first.y())
                p.drawEllipse(first, radius, radius)
            elif self.tool == "linear":
                p.drawLine(first, last)
            else:
                p.drawPolyline(self.stroke)
            p.drawEllipse(first, 4, 4)
        p.end()

    def draw_crop(self, painter, box):
        crop = self.crop_box()
        painter.setClipRect(box)
        shade = QColor(0, 0, 0, 165)
        for region in (QRectF(box.topLeft(), QPointF(box.right(), crop.top())),
                       QRectF(QPointF(box.left(), crop.bottom()), box.bottomRight()),
                       QRectF(QPointF(box.left(), crop.top()), crop.bottomLeft()),
                       QRectF(crop.topRight(), QPointF(box.right(), crop.bottom()))):
            painter.fillRect(region, shade)
        painter.setPen(QPen(Qt.white, 2))
        painter.drawRect(crop)
        painter.setPen(QColor(255, 255, 255, 140))
        for i in (1/3, 2/3):
            x, y = crop.x()+i*crop.width(), crop.y()+i*crop.height()
            painter.drawLine(QPointF(x, crop.top()), QPointF(x, crop.bottom()))
            painter.drawLine(QPointF(crop.left(), y), QPointF(crop.right(), y))
        for corner in self.corners().values():
            painter.fillRect(QRectF(corner.x()-6, corner.y()-6, 12, 12), Qt.white)
        if self.leveling and self.anchor is not None:
            painter.setPen(QPen(QColor("#ff783b"), 3))
            painter.drawLine(self.anchor, self.tip)

    def mouseDoubleClickEvent(self, event):
        if not self.before.isNull() and not self.cropping and not self.tool:
            self.divider = .5
            self.update()
            event.accept()
        else:
            super().mouseDoubleClickEvent(event)

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        if self.after.isNull():
            if not self.message:
                self.choose.emit()
            return
        pt = event.position()
        if not self.area().contains(pt):
            return
        if self.tool and not (self.native and event.modifiers() & Qt.AltModifier):
            self.stroke = [pt]
            self.update()
            return
        if self.sampling:
            box = self.area()
            self.sampled.emit((pt.x()-box.x())/box.width(), (pt.y()-box.y())/box.height())
            return
        visible = self.area().intersected(QRectF(self.rect()))
        divider = visible.left() + self.divider * visible.width()
        self.panning = self.native and (self.before.isNull() or abs(pt.x()-divider) > 15)
        self.start_pan = self.pan
        self.corner = self.corner_at(pt)
        if self.cropping and not self.leveling and not self.corner and not self.crop_box().contains(pt):
            return
        self.anchor = self.tip = pt
        self.start_crop = self.crop
        self.mouseMoveEvent(event)

    def mouseMoveEvent(self, event):
        pos = event.position()
        if self.stroke:
            if (pos-self.stroke[-1]).manhattanLength() >= 2:
                self.stroke.append(pos)
                self.update()
            return
        if self.anchor is None:
            cursor = Qt.ArrowCursor
            if self.sampling or self.tool:
                cursor = Qt.CrossCursor
            elif self.native:
                cursor = Qt.OpenHandCursor
            elif self.cropping:
                corner = self.corner_at(pos)
                if self.leveling:
                    cursor = Qt.CrossCursor
                elif corner:
                    cursor = Qt.SizeFDiagCursor if corner in ("nw", "se") else Qt.SizeBDiagCursor
                elif self.crop_box().contains(pos):
                    cursor = Qt.SizeAllCursor
            elif not self.before.isNull():
                cursor = Qt.SplitHCursor
            self.setCursor(cursor)
            return
        self.tip = pos
        box = self.area()
        if self.panning:
            self.pan = self.start_pan + (pos - self.anchor)
            self.setCursor(Qt.ClosedHandCursor)
        elif self.cropping and not self.leveling:
            delta = pos - self.anchor
            self.crop = drag_crop(self.start_crop, self.corner, delta.x()/box.width(),
                                  delta.y()/box.height(), self.locked)
        elif not self.cropping and not self.before.isNull():
            box = box.intersected(QRectF(self.rect()))
            self.divider = clamp((pos.x()-box.left())/box.width())
        self.update()

    def mouseReleaseEvent(self, event):
        if self.stroke:
            self.mouseMoveEvent(event)
            points, self.stroke = self.stroke, []
            if self.tool != "brush":
                if (points[-1]-points[0]).manhattanLength() < 4:
                    self.update()
                    return
                points = [points[0], points[-1]]
            box = self.area()
            self.drawn.emit(self.tool, tuple((clamp((p.x()-box.x())/box.width()),
                                              clamp((p.y()-box.y())/box.height())) for p in points))
            self.update()
            return
        if self.anchor is None:
            return
        self.mouseMoveEvent(event)
        delta = self.tip - self.anchor
        self.anchor = None
        self.panning = False
        if self.cropping and self.leveling:
            if delta.manhattanLength() > 6:
                angle = math.degrees(math.atan2(delta.y(), delta.x()))
                self.levelled.emit(round(angle/90)*90 - angle)
        elif self.cropping:
            self.cropped.emit(self.crop)
        self.update()
