"""Tone, HSL and preset controls sharing the window's undo and drag handling."""
from dataclasses import replace

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QInputDialog, QLabel, QMessageBox, QPushButton,
                               QSizePolicy, QSlider, QVBoxLayout, QWidget)

from ndex_common.i18n import _
from ndex_raw import color, presets


class Grading(QWidget):
    def __init__(self, window):
        super().__init__()
        self.editor = window
        col = QVBoxLayout(self)
        col.setContentsMargins(5, 10, 5, 4)
        self.dropper = QPushButton(_("White balance eyedropper"))
        self.dropper.setCheckable(True)
        self.dropper.toggled.connect(self.sampling)
        col.addWidget(self.dropper)
        note = QLabel(_("Click a neutral gray or white area in the photo."))
        note.setObjectName("note")
        note.setWordWrap(True)
        col.addWidget(note)
        self.curve = self.group(col, _("Tone curve"), (_("Shadows"), _("Midtones"), _("Highlights")), "curve")
        self.band = QComboBox()
        self.band.addItems([_("Red"), _("Yellow"), _("Green"), _("Cyan"), _("Blue"), _("Magenta")])
        self.band.currentIndexChanged.connect(self.refresh)
        col.addSpacing(10)
        col.addWidget(self.band)
        self.hsl = self.group(col, _("Color mixer"), (_("Hue"), _("Saturation"), _("Lightness")), "hsl")
        self.names = QComboBox()
        self.names.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        col.addSpacing(10)
        col.addWidget(QLabel(_("My presets")))
        col.addWidget(self.names)
        row = QHBoxLayout()
        self.use = QPushButton(_("Apply"))
        self.use.clicked.connect(self.apply_preset)
        row.addWidget(self.use)
        save = QPushButton(_("Save preset…"))
        save.clicked.connect(self.save_preset)
        row.addWidget(save)
        col.addLayout(row)
        col.addStretch()
        self.reload_names()

    def sampling(self, checked):
        self.editor.canvas.sampling = checked
        if checked and self.editor.compare.isChecked():
            self.editor.compare.click()

    def group(self, layout, label, names, field):
        header = QHBoxLayout()
        title = QLabel(label)
        title.setObjectName("group")
        header.addWidget(title, 1)
        reset = QPushButton("↺")
        reset.setToolTip(_("Reset") + " · " + label)
        reset.clicked.connect(lambda: self.change(field, None, 0))
        header.addWidget(reset)
        layout.addLayout(header)
        controls = []
        for index, name in enumerate(names):
            row = QHBoxLayout()
            text = QLabel(name)
            text.setFixedWidth(72)
            row.addWidget(text)
            slider = QSlider(Qt.Horizontal)
            slider.setRange(-100, 100)
            slider.setAccessibleName(name)
            slider.sliderPressed.connect(self.editor._start_drag)
            slider.sliderReleased.connect(self.editor._end_drag)
            slider.valueChanged.connect(lambda value, i=index: self.change(field, i, value))
            row.addWidget(slider, 1)
            value = QLabel()
            value.setFixedWidth(34)
            value.setAlignment(Qt.AlignRight)
            row.addWidget(value)
            controls.append((slider, value))
            layout.addLayout(row)
        return controls

    def change(self, field, index, value):
        edit = self.editor.edit
        band = self.band.currentIndex()
        values = list(edit.curve if field == "curve" else edit.hsl[band])
        if index is None:
            values = color.FLAT
        else:
            values[index] = value
        if field == "curve":
            self.editor.commit(replace(edit, curve=tuple(values)))
        else:
            mix = list(edit.hsl)
            mix[band] = tuple(values)
            self.editor.commit(replace(edit, hsl=tuple(mix)))

    def refresh(self):
        edit = self.editor.edit
        for controls, values in ((self.curve, edit.curve), (self.hsl, edit.hsl[self.band.currentIndex()])):
            for (slider, label), value in zip(controls, values):
                with QSignalBlocker(slider):
                    slider.setValue(value)
                label.setText(str(value))

    def reload_names(self):
        self.names.clear()
        try:
            self.names.addItems(sorted(presets.load(), key=str.casefold))
        except (ValueError, OSError) as exc:
            self.names.setToolTip(str(exc))
        self.use.setEnabled(bool(self.names.count()))

    def save_preset(self):
        name, ok = QInputDialog.getText(self, _("Save preset…"), _("Preset name"))
        if ok:
            try:
                presets.save(name, self.editor.edit)
                self.reload_names()
                self.names.setCurrentText(name.strip())
            except (ValueError, OSError) as exc:
                QMessageBox.warning(self, "NDEX RAW", str(exc))

    def apply_preset(self):
        try:
            self.editor.commit(presets.apply(self.names.currentText(), self.editor.edit))
        except (ValueError, TypeError, KeyError, OSError) as exc:
            QMessageBox.warning(self, "NDEX RAW", str(exc))
