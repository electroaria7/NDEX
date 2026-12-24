"""Local adjustments panel. One completed gesture is one undo step."""
from dataclasses import replace

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QPushButton, QSlider, QVBoxLayout, QWidget

from ndex_common.i18n import _
from ndex_raw import masks


class Local(QWidget):
    def __init__(self, editor):
        super().__init__()
        self.editor = editor
        col = QVBoxLayout(self)
        col.setContentsMargins(5, 12, 5, 4)
        self.kind = QComboBox()
        self.labels = {"linear": _("Linear gradient"), "radial": _("Radial gradient"), "brush": _("Brush")}
        for key, label in self.labels.items():
            self.kind.addItem(label, key)
        col.addWidget(self.kind)
        self.kind.currentIndexChanged.connect(self.tool)
        note = QLabel(_("Drag on the photo to add a mask. Hold Alt to pan at 100%."))
        note.setObjectName("note")
        note.setWordWrap(True)
        col.addWidget(note)
        self.list = QComboBox()
        self.list.setPlaceholderText(_("No masks"))
        self.list.currentIndexChanged.connect(self.selected)
        col.addWidget(self.list)
        actions = QHBoxLayout()
        self.show_mask = QPushButton(_("Overlay"))
        self.show_mask.setCheckable(True)
        self.show_mask.clicked.connect(editor.request_preview)
        self.remove = QPushButton(_("Delete mask"))
        self.remove.clicked.connect(self.delete)
        actions.addWidget(self.show_mask)
        actions.addWidget(self.remove)
        col.addLayout(actions)
        self.controls = {}
        for field, label, low, high in (
                ("exposure", _("Exposure"), -80, 80), ("warmth", _("Warmth"), -100, 100),
                ("saturation", _("Saturation"), -100, 100), ("feather", _("Feather"), 1, 100),
                ("radius", _("Brush size"), 1, 50)):
            row = QHBoxLayout()
            title = QLabel(label)
            title.setFixedWidth(72)
            row.addWidget(title)
            slider = QSlider(Qt.Horizontal)
            slider.setAccessibleName(label)
            slider.setRange(low, high)
            slider.sliderPressed.connect(editor._start_drag)
            slider.sliderReleased.connect(editor._end_drag)
            slider.valueChanged.connect(lambda v, field=field: self.adjust(field, v))
            row.addWidget(slider, 1)
            text = QLabel()
            text.setFixedWidth(36)
            row.addWidget(text)
            col.addLayout(row)
            self.controls[field] = slider, text
        col.addStretch()
        editor.canvas.drawn.connect(self.add)

    def tool(self):
        canvas = self.editor.canvas
        canvas.stroke = []
        canvas.tool = self.kind.currentData() if self.editor.tabs.currentWidget() is self else None
        canvas.update()

    def selected(self):
        self.refresh()
        self.editor.request_preview()

    def refresh(self):
        layers = self.editor.edit.masks
        if self.list.count() != len(layers):
            with QSignalBlocker(self.list):
                self.list.clear()
                for i, mask in enumerate(layers):
                    self.list.addItem(f"{i+1} · {self.labels[mask.kind]}")
                self.list.setCurrentIndex(len(layers)-1)
        index = self.list.currentIndex()
        current = layers[index] if index >= 0 else None
        self.remove.setEnabled(bool(current))
        self.show_mask.setEnabled(bool(current))
        for field, (slider, text) in self.controls.items():
            active = (current is not None and (field != "radius" or current.kind == "brush")
                      and (field != "feather" or current.kind != "linear"))
            slider.setEnabled(active)
            value = getattr(current, field) if active else 0
            with QSignalBlocker(slider):
                slider.setValue(round(value * (20 if field == "exposure" else 1)))
            text.setText(f"{value:g}" if active else "—")

    def add(self, kind, points):
        edit = self.editor.edit
        shape = self.editor.original.shape if self.editor.canvas.native else self.editor.small.pixels.shape
        layer = masks.from_canvas(shape, edit, kind, points)
        self.editor.commit(replace(edit, masks=edit.masks + (layer,)))

    def delete(self):
        edit = self.editor.edit
        i = self.list.currentIndex()
        self.editor.commit(replace(edit, masks=edit.masks[:i] + edit.masks[i+1:]))

    def adjust(self, field, value):
        edit = self.editor.edit
        layers = list(edit.masks)
        i = self.list.currentIndex()
        layers[i] = replace(layers[i], **{field: value/20 if field == "exposure" else value})
        self.editor.commit(replace(edit, masks=tuple(layers)))
