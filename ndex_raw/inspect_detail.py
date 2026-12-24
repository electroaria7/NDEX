"""Native pixel inspection of the AI pass before optics and sharpening."""
from dataclasses import replace

from PySide6.QtCore import Qt, QSignalBlocker, QPointF
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QSlider, QVBoxLayout, QWidget

from ndex_common.i18n import _
from ndex_raw import ai, engine


class Pair(QWidget):
    """Pan both samples in sensor output coordinates; only develop the visible regions."""

    def __init__(self, original, neural, edit):
        super().__init__()
        self.original = original
        self.neural = neural
        self.edit = replace(edit, crop=engine.Edit().crop, angle=0, masks=())
        self.amount = edit.ai_amount
        h, w = original.shape[:2]
        x, y, cw, ch = edit.crop
        self.center = QPointF((x + cw/2) * w, (y + ch/2) * h)
        self.anchor = None
        self.setMinimumSize(360, 220)
        self.setCursor(Qt.OpenHandCursor)

    def region(self):
        h, w = self.original.shape[:2]
        ratio = self.devicePixelRatioF()
        width = min(w, round((self.width()//2 - 1) * ratio))
        height = min(h, round(self.height() * ratio))
        x = max(0, min(w-width, round(self.center.x() - width/2)))
        y = max(0, min(h-height, round(self.center.y() - height/2)))
        return slice(y, y+height), slice(x, x+width)

    def paintEvent(self, event):
        region = self.region()
        before = self.original[region]
        amount = self.neural.amount if self.amount is None else self.amount
        after = ai.mix(before, self.neural.pixels[region], amount)
        ratio = self.devicePixelRatioF()
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#101113"))
        for i, data in enumerate((before, after)):
            image = engine.as_qimage(engine.render_corrected(data, self.edit))
            image.setDevicePixelRatio(ratio)
            x = self.width() * (.25 + .5*i) - image.width() / (2*ratio)
            y = (self.height() - image.height() / ratio) / 2
            painter.drawImage(QPointF(round(x * ratio)/ratio, round(y * ratio)/ratio), image)
        painter.end()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            ys, xs = self.region()
            self.center = QPointF((xs.start + xs.stop)/2, (ys.start + ys.stop)/2)
            self.anchor = event.position()
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        if self.anchor is not None:
            self.center += (self.anchor - event.position()) * self.devicePixelRatioF()
            self.anchor = event.position()
            self.update()

    def mouseReleaseEvent(self, event):
        self.anchor = None
        self.setCursor(Qt.OpenHandCursor)


class DetailDialog(QDialog):
    def __init__(self, original, neural, edit, parent):
        super().__init__(parent)
        self.setWindowTitle(_("AI denoise · 100%"))
        self.setStyleSheet("QDialog { background: #191a1e; color: #e8e8eb; }")
        self.resize(980, 600)
        col = QVBoxLayout(self)
        labels = QHBoxLayout()
        for text in (_("Before"), _("AI denoise")):
            labels.addWidget(QLabel(text), 1, Qt.AlignCenter)
        col.addLayout(labels)
        self.pair = Pair(original, neural, edit)
        col.addWidget(self.pair, 1)
        note = QLabel(_("Drag to pan both views. Shown before lens corrections, sharpening and crop."))
        note.setObjectName("note")
        note.setWordWrap(True)
        col.addWidget(note)
        row = QHBoxLayout()
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0, 100)
        self.slider.setAccessibleName(_("AI denoise strength"))
        self.slider.valueChanged.connect(self.set_amount)
        self.value = QLabel()
        self.auto = QPushButton(_("Auto"))
        self.auto.setCheckable(True)
        self.auto.clicked.connect(lambda: self.set_amount(None))
        cancel = QPushButton(_("Cancel"))
        cancel.clicked.connect(self.reject)
        apply = QPushButton(_("Apply"))
        apply.setObjectName("primary")
        apply.clicked.connect(self.accept)
        apply.setDefault(True)
        row.addWidget(QLabel(_("Amount")))
        row.addWidget(self.slider, 1)
        for control in (self.value, self.auto, cancel, apply):
            row.addWidget(control)
        col.addLayout(row)
        self.set_amount(edit.ai_amount)

    @property
    def amount(self):
        return self.pair.amount

    def set_amount(self, amount):
        self.pair.amount = amount
        self.auto.setChecked(amount is None)
        value = self.pair.neural.amount if amount is None else amount
        with QSignalBlocker(self.slider):
            self.slider.setValue(value)
        self.value.setText(str(value))
        self.pair.update()
