"""Modal choices are collected before starting a worker."""
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFormLayout, QHBoxLayout,
                               QLabel, QPushButton, QSpinBox, QVBoxLayout)

from ndex_common.i18n import _
from ndex_raw import sync


def actions(dialog, layout, text):
    row = QHBoxLayout()
    row.addStretch()
    cancel = QPushButton(_("Cancel"))
    cancel.clicked.connect(dialog.reject)
    row.addWidget(cancel)
    apply = QPushButton(text)
    apply.setObjectName("primary")
    apply.clicked.connect(dialog.accept)
    row.addWidget(apply)
    layout.addLayout(row)


def groups(parent, count):
    dialog = QDialog(parent)
    dialog.setWindowTitle(_("Apply edits to {count} photos").format(count=count))
    layout = QVBoxLayout(dialog)
    checks = {}
    for key, label in (("exposure", _("Exposure")), ("tone", _("Contrast and tones")),
                       ("color", _("Color")),
                       ("grading", _("Tone curve and HSL")), ("profile", _("Profile")),
                       ("lens", _("Auto lens corrections")), ("detail", _("Auto detail")),
                       ("crop", _("Crop")), ("angle", _("Straighten")), ("amount", _("AI denoise strength"))):
        check = QCheckBox(label)
        check.setChecked(key in sync.DEFAULT or key in ("exposure", "tone"))
        checks[key] = check
        layout.addWidget(check)
    def check_all(value):
        for box in checks.values():
            box.setChecked(value)

    row = QHBoxLayout()
    for label, value in ((_("Select all"), True), (_("Clear selection"), False)):
        button = QPushButton(label)
        button.clicked.connect(lambda checked=False, value=value: check_all(value))
        row.addWidget(button)
    layout.addLayout(row)
    layout.addWidget(QLabel(_("Reference matches only transfer to the same camera model.")))
    actions(dialog, layout, _("Apply"))
    return [key for key, check in checks.items() if check.isChecked()] if dialog.exec() else []


class BatchDialog(QDialog):
    def __init__(self, parent, count, total):
        super().__init__(parent)
        self.setWindowTitle(_("Batch export"))
        layout = QVBoxLayout(self)
        form = QFormLayout()
        layout.addLayout(form)
        self.scope = QComboBox()
        if count:
            self.scope.addItem(_("Selected ({count})").format(count=count), "selected")
        self.scope.addItem(_("All files ({count})").format(count=total), "all")
        form.addRow(_("Photos"), self.scope)
        self.format = QComboBox()
        self.format.addItem(_("PNG · 16 bit"), "png")
        self.format.addItem(_("JPEG · 8 bit"), "jpg")
        self.format.addItem(_("Save PNG and open in Frame"), "frame")
        form.addRow(_("Format"), self.format)
        self.quality = QSpinBox()
        self.quality.setRange(1, 100)
        self.quality.setValue(97)
        self.quality.setEnabled(False)
        self.format.currentIndexChanged.connect(lambda i: self.quality.setEnabled(i == 1))
        form.addRow(_("JPEG quality"), self.quality)
        self.edge = QSpinBox()
        self.edge.setRange(0, 100000)
        self.edge.setSpecialValueText(_("Original size"))
        form.addRow(_("Long edge (px)"), self.edge)
        actions(self, layout, _("Choose output folder…"))
