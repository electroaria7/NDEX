"""Interactive RAW development. Only the current photograph stays in memory."""

from __future__ import annotations

from concurrent.futures import CancelledError, ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from threading import Event

from PySide6.QtCore import QPointF, Qt, QTimer, QSignalBlocker
from PySide6.QtGui import QIcon, QImage, QShortcut
from PySide6.QtWidgets import (
    QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QMainWindow, QMessageBox,
    QMenu, QPushButton, QScrollArea, QSizePolicy, QSlider, QTabWidget, QVBoxLayout, QWidget,
)

from ndex_common import performance, session, workflow
from ndex_common.branding import APP_ICON_64, get_branding_asset_path
from ndex_common.i18n import _
from ndex_common.launch import launch_app
from ndex_common.osenv import any_case
from ndex_common.raw_formats import RAW_EXTENSIONS
from ndex_raw import batch, detail, dialogs, engine, inspection, optics, sync
from ndex_raw.filmstrip import Filmstrip
from ndex_raw.canvas import Canvas, clamp, fit_crop
from ndex_raw.engine import Edit
from ndex_raw.equipment import Equipment
from ndex_raw.grading import Grading
from ndex_raw.local import Local
from ndex_raw.inspect_detail import DetailDialog
from ndex_raw.recipes import (
    camera_profile_path, equipment_default, initial_edit, profile_only, recipe_path, save_default, save_recipe,
)

RAW_FILTER = any_case("RAW (" + " ".join("*" + ext for ext in sorted(RAW_EXTENSIONS)) + ")")
COLOR_KEYS = ("warmth", "tint", "saturation")
LIGHT_KEYS = ("exposure", "contrast", "highlights", "shadows", "whites", "blacks")


def _load(path):
    recipe = recipe_path(path)
    original, equipment = engine.decode_photo(path)
    if recipe_path(path) != recipe:
        raise OSError(_("The RAW changed while decoding. Please reopen it."))
    small = engine.preview_source(original, performance.current.edge)
    noise = detail.measure(original, equipment.iso)

    def preview(pixels):
        scale = max(pixels.shape[:2]) / max(original.shape[:2])
        return _Preview(pixels, equipment.optics, noise.at_scale(scale))

    return original, preview(small), preview(engine.preview_source(small, 800)), recipe, equipment


def _load_ai(path, identity, iso, progress):
    if recipe_path(path) != identity:
        raise OSError(_("The RAW changed while decoding. Please reopen it."))
    result = engine.decode_ai(path, iso, progress)
    if recipe_path(path) != identity:
        raise OSError(_("The RAW changed while decoding. Please reopen it."))
    small = replace(result, pixels=engine.preview_source(result.pixels, performance.current.edge))
    return result, small, replace(result, pixels=engine.preview_source(small.pixels, 800))


def equipment_summary(info: Equipment) -> str:
    model = info.model
    if info.make and not model.casefold().startswith(info.make.split()[0].casefold()):
        model = f"{info.make} {model}".strip()
    parts = [model or _("Camera unidentified"), info.lens_model or _("Lens unidentified")]
    if info.focal_length:
        parts.append(f"{info.focal_length:g} mm")
    if info.aperture:
        parts.append(f"f/{info.aperture:g}")
    return "   ·   ".join(parts)


class _Preview:
    """Cache lens and detail corrections separately while dragging tone controls."""

    def __init__(self, pixels, lens, noise=None):
        self.pixels = pixels
        self.lens = lens
        self.noise = noise or detail.measure(pixels)
        self.neural = None
        self.key = self.corrected = None
        self.detail_key = self.filtered = None

    def render(self, edit, compare, warnings=None, overlay=None):
        key = edit.lens_settings, edit.ai_denoise, edit.ai_amount if edit.ai_denoise else None
        if self.key != key:
            source = engine.source_pixels(self.pixels, edit, self.neural)
            self.corrected = optics.correct(source, self.lens, *edit.lens_settings)
            self.key = key
            self.detail_key = None
        if self.detail_key != (edit.standard_denoise, edit.sharpen):
            self.filtered = detail.apply(self.corrected, denoise=edit.standard_denoise, sharpen=edit.sharpen,
                                         noise=self.noise)
            self.detail_key = (edit.standard_denoise, edit.sharpen)
        pixels = engine.render_corrected(self.filtered, edit, lens=self.lens)
        before = QImage()
        if compare:
            # The unprocessed side keeps only the user's crop and angle.
            original = Edit(angle=edit.angle, crop=edit.crop)
            before = engine.as_qimage(engine.render_corrected(self.pixels, original))
        if warnings is None:
            return engine.as_qimage(pixels), before
        context = (overlay, self.pixels.shape, edit, self.lens) if overlay else None
        after, counts = inspection.inspect_pixels(pixels, *warnings, context)
        return after, before, counts


def _button(text, callback, *, toggle=False):
    button = QPushButton(text.replace("&", "&&"))
    button.setCheckable(toggle)
    button.clicked.connect(callback)
    button.setCursor(Qt.PointingHandCursor)
    return button


def _label(text, name=""):
    result = QLabel(text)
    result.setObjectName(name)
    return result


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("NDEX RAW")
        self.resize(1280, 810)
        self.setMinimumSize(804, 538)
        self.setWindowIcon(QIcon(str(get_branding_asset_path(APP_ICON_64))))
        self.setAcceptDrops(True)
        self.setStyleSheet(STYLE)
        self.paths = []
        self.index = -1
        self.raw_handoff = None
        self.original = self.small = self.quick = self.recipe = None
        self.neural = None
        self.cancel_ai = Event()
        self.ai_progress = None
        self.edit = self.saved = Edit()
        self.equipment = Equipment()
        self.recent = None
        self.past, self.future = [], []
        self.out_dir = None
        self.clipboard = None
        self.sync_history = []
        self.job_progress = self.summary = None
        self.sliders, self.values = {}, {}
        self.drag_start = None
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="raw")
        self.task = None
        self.pending = False
        self.serial = 0
        self.closing = False
        self.autosave = QTimer(self, singleShot=True, interval=650)
        self.autosave.timeout.connect(self.persist)
        self.poll = QTimer(self, interval=20)
        self.poll.timeout.connect(self._poll)
        self._build()
        self._sync()
        self._enable()

    def _build(self):
        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.top = QFrame()
        self.top.setObjectName("top")
        bar = QHBoxLayout(self.top)
        bar.setContentsMargins(18, 11, 18, 11)
        bar.setSpacing(9)
        bar.addWidget(_label("NDEX", "brand"))
        bar.addWidget(_label("RAW", "accent"))
        bar.addSpacing(15)
        self.open_files = _button(_("Open RAW files"), self.choose_files)
        self.open_folder = _button(_("Open RAW folder"), self.choose_folder)
        bar.addWidget(self.open_files)
        bar.addWidget(self.open_folder)
        self.archive_menu = QPushButton(_("Edits"))
        menu = QMenu(self.archive_menu)
        menu.addAction(_("Back up edits and profiles…"), lambda: self.archive_dialog(False))
        menu.addAction(_("Restore missing edits…"), lambda: self.archive_dialog(True))
        self.archive_menu.setMenu(menu)
        bar.addWidget(self.archive_menu)
        bar.addStretch()
        self.batch_button = _button(_("Batch export"), self.batch_dialog)
        bar.addWidget(self.batch_button)
        self.export_button = _button(_("Export master"), self.save_dialog)
        self.export_button.setObjectName("primary")
        bar.addWidget(self.export_button)
        layout.addWidget(self.top)

        body = QHBoxLayout()
        body.setSpacing(0)
        layout.addLayout(body, 1)
        desk = QVBoxLayout()
        desk.setSpacing(0)
        body.addLayout(desk, 1)
        tools = QHBoxLayout()
        tools.setContentsMargins(14, 10, 14, 0)
        tools.setSpacing(6)
        desk.addLayout(tools)
        self.prev = _button("‹", lambda: self.step(-1))
        self.next = _button("›", lambda: self.step(1))
        self.files = QComboBox()
        self.files.setMinimumWidth(86)
        self.files.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.files.activated.connect(self.select)
        tools.addWidget(self.prev)
        tools.addWidget(self.files, 1)
        tools.addWidget(self.next)
        tools.addSpacing(10)
        self.undo = _button("↶", lambda: self.restore(True))
        self.undo.setToolTip(_("Undo RAW edit (Ctrl+Z)"))
        self.redo = _button("↷", lambda: self.restore(False))
        self.redo.setToolTip(_("Redo RAW edit (Ctrl+Y)"))
        self.compare = _button(_("Before / after"), self.compare_clicked, toggle=True)
        self.compare.setToolTip(_("Y · Drag to compare. Shift+Y cycles before, after and split. Double-click to center."))
        self.reset = _button(_("Reset all"), lambda: self.reset_crop(all_edits=True))
        for control in (self.undo, self.redo, self.compare, self.reset):
            tools.addWidget(control)
        self.canvas = Canvas()
        self.canvas.choose.connect(self.choose_files)
        self.canvas.cropped.connect(lambda area: self.commit(replace(self.edit, crop=area)))
        self.canvas.levelled.connect(self.straighten)
        desk.addWidget(self.canvas, 1)
        self.equipment_label = _label("", "equipment")
        self.equipment_label.setTextFormat(Qt.PlainText)
        self.equipment_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.equipment_label.hide()
        desk.addWidget(self.equipment_label)
        self.status = _label(_("Open a RAW file to begin."), "status")
        self.status.setTextFormat(Qt.PlainText)
        self.status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        status_row = QHBoxLayout()
        status_row.addWidget(self.status, 1)
        self.cancel_button = _button(_("Cancel"), self.cancel_ai.set)
        self.cancel_button.hide()
        status_row.addWidget(self.cancel_button)
        desk.addLayout(status_row)

        strip_bar = QHBoxLayout()
        strip_bar.setContentsMargins(12, 4, 12, 4)
        strip_bar.setSpacing(5)
        self.rating = QComboBox()
        self.rating.addItem(_("All ratings"))
        for n in range(1, 6):
            self.rating.addItem(_("★ {n} and up").format(n=n))
        self.strip = Filmstrip(self)
        self.rating.currentIndexChanged.connect(self.strip.refilter)
        strip_bar.addWidget(self.rating)
        self.selection_label = _label("", "note")
        self.selection_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.strip.itemSelectionChanged.connect(self.selection_changed)
        strip_bar.addWidget(self.selection_label, 1)
        self.copy_button = _button(_("Copy edits"), self.copy_edits)
        self.paste_button = _button(_("Paste"), lambda: self.transfer(False))
        self.sync_button = _button(_("Sync"), lambda: self.transfer(True))
        self.revert_button = _button("↶", self.revert_sync)
        self.revert_button.setToolTip(_("Undo last sync or paste"))
        for control in (self.copy_button, self.paste_button, self.sync_button, self.revert_button):
            strip_bar.addWidget(control)
        desk.addLayout(strip_bar)
        desk.addWidget(self.strip)

        panel = QFrame()
        panel.setObjectName("panel")
        panel.setFixedWidth(302)
        body.addWidget(panel)
        right = QVBoxLayout(panel)
        right.setContentsMargins(12, 14, 12, 14)
        right.setSpacing(10)
        self.histogram = inspection.Histogram()
        self.histogram.setToolTip(_("RGB histogram · current image before clipping warnings"))
        right.addWidget(self.histogram)
        inspect_row = QHBoxLayout()
        self.zoom = _button(_("100%"), self.toggle_zoom, toggle=True)
        self.zoom.setToolTip(_("Native pixels · drag to pan"))
        self.show_dark = _button(_("Shadows"), self.request_preview, toggle=True)
        self.show_light = _button(_("Highlights"), self.request_preview, toggle=True)
        self.show_dark.setToolTip(_("Blue · a channel reaches 0"))
        self.show_light.setToolTip(_("Red · a channel reaches 255"))
        for button in (self.zoom, self.show_dark, self.show_light):
            button.setObjectName("lensToggle")
            inspect_row.addWidget(button, 1)
        right.addLayout(inspect_row)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        right.addWidget(scroll, 1)
        self.tabs = QTabWidget()
        self.tabs.addTab(self._adjustments(), _("Basic edits"))
        self.tabs.addTab(self._crop_panel(), _("Crop"))
        self.grading = Grading(self)
        self.tabs.addTab(self.grading, _("Color"))
        self.local = Local(self)
        self.tabs.addTab(self.local, _("Masks"))
        self.canvas.sampled.connect(self.sample)
        self.tabs.currentChanged.connect(self.change_mode)
        scroll.setWidget(self.tabs)
        self.frame = _button(_("Save PNG and open in Frame"), lambda: self.save_dialog(True))
        right.addWidget(self.frame)
        for key, fn in (("Ctrl+O", self.choose_files), ("Ctrl+E", self.export_button.click),
                        ("Ctrl+C", self.copy_button.click), ("Ctrl+V", self.paste_button.click),
                        ("Ctrl+Z", self.undo.click), ("Ctrl+Y", self.redo.click),
                        ("Shift+Y", self.cycle_compare),
                        ("Z", self.zoom.click), ("Y", self.compare.click), ("R", self.switch_crop),
                        ("Left", self.prev.click), ("Right", self.next.click)):
            QShortcut(key, self, activated=fn)

    def _adjustments(self):
        page = QWidget()
        col = QVBoxLayout(page)
        col.setContentsMargins(5, 14, 5, 4)
        col.setSpacing(6)
        profile_row = QHBoxLayout()
        profile_row.addWidget(_label(_("Profile"), "group"))
        self.profile = QComboBox()
        self.profile.setAccessibleName(_("Profile"))
        self.profile.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.profile.addItem(_("NDEX Neutral"), "neutral")
        self.profile.addItem(_("LR style"), "standard")
        self.profile.activated.connect(self.apply_profile)
        profile_row.addWidget(self.profile, 1)
        col.addLayout(profile_row)
        defaults_row = QHBoxLayout()
        self.profile_source = _label("", "note")
        defaults_row.addWidget(self.profile_source, 1)
        self.defaults = QPushButton(_("Defaults"))
        menu = QMenu(self.defaults)
        self.lens_action = menu.addAction(_("Use this profile for this camera and lens"))
        self.lens_action.triggered.connect(lambda: self.set_default(True))
        self.camera_action = menu.addAction(_("Use this profile for this camera"))
        self.camera_action.triggered.connect(lambda: self.set_default(False))
        menu.addSeparator()
        self.follow_camera = menu.addAction(_("Remove this lens override"))
        self.follow_camera.triggered.connect(self.clear_lens_default)
        self.use_default = menu.addAction(_("Apply automatic profile to this photo"))
        self.use_default.triggered.connect(self.apply_default)
        self.defaults.setMenu(menu)
        defaults_row.addWidget(self.defaults)
        col.addLayout(defaults_row)
        self.match_button = _button(_("Match Lightroom export…"), self.choose_reference)
        self.match_button.setToolTip(_("Choose an uncropped sRGB export of this same RAW."))
        col.addWidget(self.match_button)
        col.addSpacing(5)
        lens_row = QHBoxLayout()
        lens_row.addWidget(_label(_("Auto lens corrections"), "group"))
        lens_row.addStretch()
        self.lens_source = _label("", "note")
        lens_row.addWidget(self.lens_source)
        col.addLayout(lens_row)
        self.lens_buttons = self._switches(col, (
            ("distortion", _("Distortion")), ("vignetting", _("Vignetting")),
            ("chromatic_aberration", _("Lateral CA")), ("axial_aberration", _("Axial CA"))))
        col.addSpacing(5)
        detail_row = QHBoxLayout()
        detail_row.addWidget(_label(_("Auto detail"), "group"))
        detail_row.addStretch()
        self.detail_source = _label("", "note")
        detail_row.addWidget(self.detail_source)
        col.addLayout(detail_row)
        self.detail_buttons = self._switches(col, (
            ("denoise", _("Noise reduction")), ("sharpen", _("Sharpening"))))
        self.detail_buttons["denoise"].setToolTip(
            _("Reduce luminance and color noise based on this photo and its ISO."))
        self.detail_buttons["sharpen"].setToolTip(
            _("Sharpen edges while protecting smooth areas and limiting halos."))
        ai_row = QHBoxLayout()
        ai_row.setSpacing(4)
        self.ai_button = _button(_("AI denoise"), self.toggle_ai, toggle=True)
        self.ai_button.setObjectName("lensToggle")
        self.ai_compare = _button(_("Compare 100%"), self.inspect_ai)
        self.ai_compare.setObjectName("lensToggle")
        ai_row.addWidget(self.ai_button, 1)
        ai_row.addWidget(self.ai_compare, 1)
        col.addLayout(ai_row)
        self.ai_controls = QWidget()
        strength = QHBoxLayout(self.ai_controls)
        strength.setContentsMargins(0, 0, 0, 0)
        self.ai_slider = QSlider(Qt.Horizontal)
        self.ai_slider.setRange(0, 100)
        self.ai_slider.setAccessibleName(_("AI denoise strength"))
        self.ai_slider.sliderPressed.connect(self._start_drag)
        self.ai_slider.sliderReleased.connect(self._end_drag)
        self.ai_slider.valueChanged.connect(lambda value: self.commit(replace(self.edit, ai_amount=value)))
        self.ai_value = _label("", "note")
        self.ai_auto = _button(_("Auto"), self.auto_strength, toggle=True)
        self.ai_auto.setObjectName("lensToggle")
        self.ai_auto.setMinimumWidth(45)
        strength.addWidget(_label(_("Amount"), "note"))
        strength.addWidget(self.ai_slider, 1)
        strength.addWidget(self.ai_value)
        strength.addWidget(self.ai_auto)
        col.addWidget(self.ai_controls)
        col.addSpacing(5)
        col.addWidget(_label(_("Presets"), "group"))
        presets = QHBoxLayout()
        presets.setSpacing(4)
        for name, preset in (
            (_("Neutral"), Edit()), (_("Vivid"), Edit(exposure=.15, contrast=16, saturation=20, highlights=-24)),
            (_("Film"), Edit(contrast=-10, blacks=25, highlights=-35, saturation=-18, warmth=12)),
            (_("B&W"), Edit(saturation=-100, contrast=22)),
        ):
            button = _button(name, lambda checked, v=preset: self.commit(replace(
                v, angle=self.edit.angle, crop=self.edit.crop, masks=self.edit.masks,
                distortion=self.edit.distortion, vignetting=self.edit.vignetting,
                chromatic_aberration=self.edit.chromatic_aberration,
                axial_aberration=self.edit.axial_aberration,
                denoise=self.edit.denoise, sharpen=self.edit.sharpen,
                ai_denoise=self.edit.ai_denoise, ai_amount=self.edit.ai_amount,
                profile=self.edit.profile, calibration=self.edit.calibration)))
            button.setObjectName("preset")
            presets.addWidget(button)
        col.addLayout(presets)
        self._group(col, _("Light"), LIGHT_KEYS, (
            _("Exposure"), _("Contrast"), _("Highlights"), _("Shadows"), _("Whites"), _("Blacks")))
        self._group(col, _("Color"), COLOR_KEYS, (_("Warmth"), _("Tint"), _("Saturation")))
        note = _label(_("Temperature and tint are relative to camera white balance."), "note")
        note.setWordWrap(True)
        col.addWidget(note)
        col.addStretch()
        return page

    def _switches(self, col, corrections):
        # One row layout per pair: a grid was squeezed when a taller font was used.
        row = None
        buttons = {}
        for index, (key, name) in enumerate(corrections):
            button = _button(name, lambda checked, k=key: self.commit(replace(self.edit, **{k: checked})),
                             toggle=True)
            button.setObjectName("lensToggle")
            button.setAccessibleName(name)
            buttons[key] = button
            if index % 2 == 0:
                row = QHBoxLayout()
                row.setSpacing(4)
                col.addLayout(row)
            row.addWidget(button, 1)
        return buttons

    def _group(self, col, title, keys, labels):
        col.addSpacing(8)
        row = QHBoxLayout()
        row.addWidget(_label(title, "group"))
        row.addStretch()
        reset = _button("↺", lambda: self.commit(replace(self.edit, **dict.fromkeys(keys, 0))))
        reset.setToolTip(title + " · " + _("Reset"))
        row.addWidget(reset)
        col.addLayout(row)
        for key, label in zip(keys, labels):
            self._slider(col, key, label)

    def _slider(self, col, key, label):
        row = QHBoxLayout()
        row.setSpacing(7)
        name = _label(label)
        name.setFixedWidth(73)
        row.addWidget(name)
        slider = QSlider(Qt.Horizontal)
        slider.setObjectName(key)
        slider.setAccessibleName(label)
        slider.setMinimumHeight(26)
        limit = {"exposure": 80, "angle": 450}.get(key, 100)
        slider.setRange(-limit, limit)
        slider.sliderPressed.connect(self._start_drag)
        slider.sliderReleased.connect(self._end_drag)
        slider.valueChanged.connect(lambda value: self.slide(key, value))
        self.sliders[key] = slider
        row.addWidget(slider, 1)
        value = _label("", "value")
        value.setFixedWidth(44)
        value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.values[key] = value
        row.addWidget(value)
        col.addLayout(row)

    def _crop_panel(self):
        page = QWidget()
        col = QVBoxLayout(page)
        col.setContentsMargins(6, 15, 6, 6)
        col.setSpacing(10)
        col.addWidget(_label(_("Aspect ratio"), "group"))
        self.ratios = QComboBox()
        self.ratios.addItem(_("Free crop"), None)
        self.ratios.addItem(_("Original ratio"), 0)
        for a, b in ((3, 2), (4, 5), (1, 1), (16, 9), (9, 16), (2, 3), (5, 4), (3, 4)):
            self.ratios.addItem(f"{a}:{b}", a/b)
        self.ratios.activated.connect(self.apply_ratio)
        col.addWidget(self.ratios)
        note = _label(_("Drag a corner to resize. Drag inside the grid to move the crop."), "note")
        note.setWordWrap(True)
        col.addWidget(note)
        col.addSpacing(10)
        col.addWidget(_label(_("Straighten"), "group"))
        self._slider(col, "angle", _("Angle"))
        self.level = _button(_("Draw a level line"), self.toggle_level, toggle=True)
        col.addWidget(self.level)
        note = _label(_("Trace a horizontal or vertical edge on the photo."), "note")
        note.setWordWrap(True)
        col.addWidget(note)
        col.addWidget(_button(_("Reset crop and angle"), self.reset_crop))
        col.addStretch()
        col.addWidget(_button(_("Apply crop"), lambda: self.tabs.setCurrentIndex(0)))
        return page

    def _enable(self):
        busy = self.task and self.task[0] != "preview"
        self.cancel_button.setVisible(bool(self.task and self.task[0] in ("ai", "batch", "sync")))
        available = self.original is not None and not busy and not self.closing
        for control in (self.open_files, self.open_folder, self.archive_menu, self.files, self.strip, self.rating):
            control.setEnabled(not busy and not self.closing)
        self.prev.setEnabled(self.files.isEnabled() and self.index > 0)
        self.next.setEnabled(self.files.isEnabled() and self.index + 1 < len(self.paths))
        for control in (self.tabs, self.export_button, self.frame, self.reset, self.compare,
                        self.zoom, self.show_dark, self.show_light):
            control.setEnabled(available)
        self.batch_button.setEnabled(bool(self.paths) and self.files.isEnabled())
        self.copy_button.setEnabled(available)
        self.revert_button.setEnabled(bool(self.sync_history) and self.files.isEnabled())
        self.selection_changed()
        self.canvas.setEnabled(not busy and not self.closing)
        self.undo.setEnabled(available and bool(self.past))
        self.redo.setEnabled(available and bool(self.future))

    def _sync(self):
        loaded = self.original is not None
        self.detail_source.setText(f"ISO {self.equipment.iso}" if loaded and self.equipment.iso
                                   else _("Image analysis") if loaded else "")
        for key, button in self.detail_buttons.items():
            allowed = loaded and (key != "denoise" or not self.edit.ai_denoise)
            button.setEnabled(allowed)
            button.setChecked(allowed and getattr(self.edit, key))
            button.setText(("✓ " if button.isChecked() else "") + button.accessibleName())
        active = self.edit.ai_denoise and self.neural is not None
        self.ai_button.setEnabled(loaded and self.equipment.bayer)
        self.ai_button.setChecked(active)
        self.ai_button.setText(("✓ " if active else "") + _("AI denoise"))
        self.ai_button.setToolTip(_("Run the local AI model on the sensor data. Replaces regular noise reduction.")
                                  if self.equipment.bayer else _("AI denoise requires a Bayer RAW file."))
        self.ai_compare.setEnabled(active)
        self.ai_controls.setVisible(active)
        if active:
            automatic = self.edit.ai_amount is None
            amount = self.neural.amount if automatic else self.edit.ai_amount
            with QSignalBlocker(self.ai_slider):
                self.ai_slider.setValue(amount)
            self.ai_value.setText(str(amount))
            self.ai_auto.setChecked(automatic)
        sources = []
        for key, button in self.lens_buttons.items():
            if key == "axial_aberration":
                available = self.original is not None
                hint = _("Detect purple and green fringes near focus transitions. No lens profile required.")
            else:
                source = getattr(self.equipment.optics, key + "_source")
                available = bool(source)
                if source and source not in sources:
                    sources.append(source)
                hint = source or _("No matching calibration for this photo.")
                if key == "chromatic_aberration":
                    hint = source or _("No usable profile or no shift needed.")
                    hint = _("Correct lateral chromatic aberration along high-contrast edges.") + "\n" + hint
            button.setEnabled(available)
            button.setChecked(available and getattr(self.edit, key))
            button.setText(("✓ " if button.isChecked() else "") + button.accessibleName())
            button.setToolTip(hint)
        self.lens_source.setText(" + ".join(sources) or (_("Image analysis") if self.original is not None else ""))
        with QSignalBlocker(self.profile):
            if self.profile.count() == 3 and not self.recent:
                self.profile.removeItem(2)
            if self.profile.count() == 2 and self.recent:
                self.profile.addItem(_("Reference match"), "reference")
            self.profile.setCurrentIndex(self.profile.findData(self.edit.profile))
        self.grading.refresh()
        self.local.refresh()
        self.canvas.crop = self.edit.crop
        self.canvas.update()
        for key, slider in self.sliders.items():
            value = getattr(self.edit, key)
            with QSignalBlocker(slider):
                slider.setValue(round(value * {"exposure": 20, "angle": 10}.get(key, 1)))
            text = f"{value:+.2f}" if key == "exposure" else f"{value:+.1f}°" if key == "angle" else f"{value:+g}"
            self.values[key].setText(text if value else "0")
        self._enable()

    def toggle_ai(self, checked):
        if checked and self.neural is None:
            self.ai_button.setChecked(False)
            self._start_ai()
        else:
            self.commit(replace(self.edit, ai_denoise=checked))

    def auto_strength(self):
        self.ai_auto.setChecked(True)
        self.commit(replace(self.edit, ai_amount=None))

    def _start_ai(self):
        self.cancel_ai.clear()
        self.ai_progress = None
        self.status.setText(_("Preparing AI denoise…"))
        self._submit("ai", _load_ai, self.paths[self.index], self.identity, self.equipment.iso, self._progress)

    def _progress(self, done, total, device):
        if self.cancel_ai.is_set():
            raise CancelledError()
        self.ai_progress = (device, round(100 * done / total))

    def _ai_ready(self, result):
        if self.cancel_ai.is_set():
            raise CancelledError()
        if result[0].pixels.shape != self.original.shape:
            raise ValueError(_("The RAW changed while decoding. Please reopen it."))
        self.neural, self.small.neural, self.quick.neural = result
        if self.neural.device:
            self.status.setText(_("AI denoise complete · {device}").format(device=self.neural.device))
        else:
            self.status.setText(_("No measurable sensor noise. The image is unchanged."))
        if self.edit.ai_denoise:  # Restoring a saved edit does not create undo history.
            self._sync()
            self.request_preview()
        else:
            self.commit(replace(self.edit, ai_denoise=True))

    def inspect_ai(self):
        if self.neural is not None and self.edit.ai_denoise:
            dialog = DetailDialog(self.original, self.neural, self.edit, self)
            if dialog.exec():
                self.commit(replace(self.edit, ai_amount=dialog.amount))
            dialog.deleteLater()

    def _start_drag(self):
        self.drag_start = self.edit

    def _end_drag(self):
        if self.drag_start is not None and self.drag_start != self.edit:
            self.past.append(self.drag_start)
            self.future.clear()
        self.drag_start = None
        self._enable()
        self.request_preview()

    def slide(self, key, value):
        factor = {"exposure": 20, "angle": 10}.get(key, 1)
        self.commit(replace(self.edit, **{key: value/factor}))

    def commit(self, edit):
        if edit == self.edit:
            return
        if self.drag_start is None:
            self.past.append(self.edit)
            self.future.clear()
        self._change(edit)

    def _change(self, edit):
        if profile_only(edit) != profile_only(self.edit):
            self.profile_source.setText(_("Photo override"))
        self.edit = edit
        if edit.calibration:
            self.recent = edit.calibration
        self._sync()
        self.autosave.start()
        self.request_preview()

    def restore(self, backward):
        source, target = (self.past, self.future) if backward else (self.future, self.past)
        if source:
            target.append(self.edit)
            self.ratios.setCurrentIndex(0)
            self.canvas.locked = False
            self._change(source.pop())

    def persist(self):
        self.autosave.stop()
        if self.recipe is None or self.edit == self.saved:
            return
        try:
            save_recipe(self.recipe, self.edit)
            self.saved = self.edit
            for n, identity in self.strip.loaded.items():
                if identity == self.recipe:
                    self.strip.refresh(n)
        except OSError as exc:
            QMessageBox.warning(self, "NDEX RAW", _("Could not save local edits.") + f"\n{exc}")

    def sample(self, x, y):
        self.grading.dropper.setChecked(False)
        if self.task:
            self.status.setText(_("Wait for the preview and sample again."))
            return
        self._submit("sample", engine.sample_wb, self.small.pixels, self.edit, self.equipment.optics,
                     self.small.noise, self.small.neural, x, y)

    def toggle_zoom(self):
        self.canvas.pan = QPointF()
        if self.zoom.isChecked() and self.canvas.cropping:
            self.tabs.setCurrentIndex(0)
        else:
            self.request_preview()

    def change_mode(self, index):
        self.grading.dropper.setChecked(False)
        self.local.tool()
        if index == 1:
            self.zoom.setChecked(False)
        self.level.setChecked(False)
        self.canvas.leveling = False
        self.canvas.cropping = index == 1
        if index:
            self.compare.setChecked(False)
            self.canvas.before = QImage()
        self.request_preview()

    def switch_crop(self):
        if self.tabs.isEnabled():
            self.tabs.setCurrentIndex(0 if self.tabs.currentIndex() == 1 else 1)

    def cycle_compare(self):
        if not self.compare.isEnabled():
            return
        if not self.compare.isChecked():
            self.compare.click()
            self.canvas.divider = 1.
        else:
            self.canvas.divider = {1.: 0., 0.: .5}.get(self.canvas.divider, 1.)
        self.canvas.update()

    def compare_clicked(self):
        self.tabs.setCurrentIndex(0)
        self.request_preview()

    def toggle_level(self, checked):
        self.canvas.leveling = checked

    def straighten(self, delta):
        self.level.setChecked(False)
        self.canvas.leveling = False
        self.commit(replace(self.edit, angle=round(clamp(self.edit.angle+delta, -45, 45), 1)))

    def apply_ratio(self, index):
        ratio = self.ratios.itemData(index)
        self.canvas.locked = ratio is not None
        if ratio is not None:
            height, width = self.original.shape[:2]
            self.commit(replace(self.edit, crop=fit_crop(ratio or width/height, width/height)))

    def reset_crop(self, *, all_edits=False):
        self.ratios.setCurrentIndex(0)
        self.canvas.locked = self.canvas.leveling = False
        self.level.setChecked(False)
        self.commit(Edit() if all_edits else replace(self.edit, crop=Edit().crop, angle=0))

    def apply_profile(self, index):
        profile = self.profile.itemData(index)
        calibration = self.recent if profile == "reference" else None
        self.commit(replace(self.edit, profile=profile, calibration=calibration))

    def show_origin(self, scope):
        self.profile_source.setText({
            "lens": _("Auto · camera + lens"),
            "camera": _("Auto · camera"),
            "legacy": _("Auto · sensor"),
            "photo": _("Saved photo edit"),
        }.get(scope, _("NDEX default")))

    def set_default(self, lens):
        key = self.equipment.lens_key if lens else self.equipment.camera_key
        if not key:
            return
        try:
            save_default(key, self.edit)
        except OSError as exc:
            QMessageBox.warning(self, "NDEX RAW", _("Could not save the camera profile.") + f"\n{exc}")
            return
        self.profile_source.setText(_("Saved · camera + lens") if lens else _("Saved · camera"))
        if lens:
            self.follow_camera.setEnabled(True)

    def clear_lens_default(self):
        if self.equipment.lens_key:
            try:
                camera_profile_path(self.equipment.lens_key).unlink(missing_ok=True)
            except OSError as exc:
                QMessageBox.warning(self, "NDEX RAW", str(exc))
                return
            self.follow_camera.setEnabled(False)
            self.status.setText(_("Lens override removed. Saved photo edits are unchanged."))

    def apply_default(self):
        default, scope = equipment_default(self.equipment)
        self.commit(replace(self.edit, profile=default.profile, calibration=default.calibration))
        self.show_origin(scope)

    def choose_reference(self):
        name, _filter = QFileDialog.getOpenFileName(
            self, _("Choose an uncropped sRGB export of this same RAW."), str(self.paths[self.index].parent),
            any_case("RGB (*.jpg *.jpeg *.png *.tif *.tiff)"))
        if name:
            self.status.setText(_("Matching tone and color…"))
            self._submit("match", engine.match_reference, self.small.pixels, Path(name),
                         self.equipment.optics, self.edit, self.small.noise, self.small.neural)

    def matched(self, calibration, before, after):
        self.commit(replace(self.edit, profile="reference", calibration=calibration))
        self.status.setText(_("Profile check · mean RGB error (0–255)   {before:.1f} → {after:.1f}").format(
            before=before, after=after))
        if self.equipment.camera_key:
            self.set_default(bool(self.equipment.lens_key))
        else:
            self.profile_source.setText(_("This photo only"))

    def choose_files(self):
        if not self.open_files.isEnabled():
            return
        names, _filter = QFileDialog.getOpenFileNames(self, _("Open RAW files"), "", RAW_FILTER)
        if names:
            self.open_paths([Path(name) for name in names])

    def choose_folder(self):
        folder = QFileDialog.getExistingDirectory(self, _("Open RAW folder"))
        if folder:
            self.open_paths([Path(folder)])

    def dragEnterEvent(self, event):
        if self.open_files.isEnabled() and event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        if self.open_files.isEnabled():
            self.open_paths([Path(url.toLocalFile()) for url in event.mimeData().urls() if url.isLocalFile()])

    def open_paths(self, paths, handoff=None):
        try:
            sources = batch.sources(paths)
        except OSError as exc:
            QMessageBox.warning(self, "NDEX RAW", str(exc))
            return
        if not sources:
            QMessageBox.warning(self, "NDEX RAW", _("No supported RAW files in this selection."))
            return
        self.persist()
        if self.edit != self.saved:
            return
        self.raw_handoff = handoff
        self.paths = list(sources)
        self.rating.setCurrentIndex(0)
        self.strip.populate(self.paths)
        self.files.clear()
        for index, path in enumerate(self.paths):
            self.files.addItem(f"{index+1} / {len(self.paths)}    {path.name}")
        self.select(0)

    def step(self, delta):
        index = self.index + delta
        while 0 <= index < len(self.paths):
            if not self.strip.isRowHidden(index):
                self.select(index)
                break
            index += delta

    def select(self, index, keep=False):
        self.persist()
        if self.edit != self.saved:
            self.files.setCurrentIndex(self.index)
            return
        if not keep and not self.strip.isRowHidden(index):
            self.strip.clearSelection()
            self.strip.setCurrentRow(index)
            self.strip.item(index).setSelected(True)
            self.strip.scrollToItem(self.strip.item(index))
        self.index = index
        self.files.setCurrentIndex(index)
        path = self.paths[index]
        self.files.setToolTip(str(path))
        self.original = self.small = self.quick = self.recipe = None
        self.neural = None
        self.past.clear()
        self.future.clear()
        self.drag_start = None
        self.edit = self.saved = Edit()
        self.compare.setChecked(False)
        self.tabs.setCurrentIndex(0)
        self.canvas.locked = False
        self.ratios.setCurrentIndex(0)
        self.canvas.after = self.canvas.before = QImage()
        self.zoom.setChecked(False)
        self.canvas.native = False
        self.histogram.counts = None
        self.histogram.update()
        self.canvas.anchor = None
        self.equipment, self.recent = Equipment(), None
        self.equipment_label.hide()
        self.profile_source.clear()
        self.canvas.message = _("Developing RAW…")
        self.status.setText(path.name)
        self._sync()
        self._submit("load", _load, path)

    def selection_changed(self):
        selected = self.strip.selected_paths()
        self.selection_label.setText(_("{count} selected").format(count=len(selected)))
        self.paste_button.setEnabled(bool(self.clipboard and selected) and self.files.isEnabled())
        self.sync_button.setEnabled(self.copy_button.isEnabled() and any(
            path != self.paths[self.index] for path in selected))

    def copy_edits(self):
        self.clipboard = self.edit, self.equipment.camera_key
        self.status.setText(_("Edits copied"))
        self.selection_changed()

    def transfer(self, current):
        targets = self.strip.selected_paths()
        if current:
            targets = [path for path in targets if path != self.paths[self.index]]
        groups = dialogs.groups(self, len(targets))
        if groups:
            edit, camera = (self.edit, self.equipment.camera_key) if current else self.clipboard
            self.start_job("sync", sync.apply, targets, edit, groups, camera, self.cancel_ai, self.job_update)

    def revert_sync(self):
        self.start_job("revert", sync.undo, self.sync_history[-1])

    def archive_dialog(self, restore):
        from ndex_raw import archive

        self.persist()
        if self.edit != self.saved:
            return
        if restore:
            name, _filter = QFileDialog.getOpenFileName(self, _("Restore missing edits…"), "", "ZIP (*.zip)")
            if name and QMessageBox.question(self, "NDEX RAW", _(
                    "Restore missing edits and profiles? Existing edits will be kept. Reopen photos to refresh."
            )) != QMessageBox.Yes:
                return
        else:
            name, _filter = QFileDialog.getSaveFileName(self, _("Back up edits and profiles…"),
                                                         "NDEX-RAW.zip", "ZIP (*.zip)",
                                                         options=QFileDialog.DontConfirmOverwrite)
        if name:
            self.status.setText(_("Processing…"))
            self._submit("archive", archive.restore if restore else archive.backup, Path(name))

    def batch_dialog(self):
        paths = self.strip.selected_paths()
        dialog = dialogs.BatchDialog(self, len(paths), len(self.paths))
        if not dialog.exec():
            return
        folder = QFileDialog.getExistingDirectory(self, _("Choose output folder…"),
                                                   str(self.out_dir or self.paths[self.index].parent))
        if folder:
            self.out_dir = Path(folder)
            fmt = dialog.format.currentData()
            options = batch.Options(self.out_dir, "jpg" if fmt == "jpg" else "png",
                                    dialog.quality.value(), dialog.edge.value(), fmt == "frame")
            targets = paths if dialog.scope.currentData() == "selected" else self.paths
            from ndex_raw.recovery import confirm_export

            if confirm_export(self, targets, options):
                self.start_job("batch", batch.run, targets, options, self.cancel_ai, self.job_update)

    def job_update(self, index, total, name):
        self.job_progress = f"{index} / {total}{self.job_clock.suffix(index - 1, total)}   ·   {name}"

    def start_job(self, kind, fn, *args):
        self.persist()
        if self.edit != self.saved:
            return
        self.cancel_ai.clear()
        from ndex_common.progress import Progress

        self.job_clock = Progress()
        self.job_progress = _("Processing…")
        if kind == "batch":
            # Release current sensor, AI and preview caches before decoding the next file.
            self.original = self.neural = self.small = self.quick = None
        self._submit(kind, fn, *args)

    def job_finished(self, kind, result):
        if kind == "batch":
            errors = result.errors
            count = len(result.outputs)
        else:
            changes, errors = result
            count = len(changes)
            if kind == "revert":
                count = len(self.sync_history.pop()) - count
            if changes:
                self.sync_history.append(changes)
            self.strip.refilter()
        summary = _("Completed · {count}").format(count=count)
        if self.cancel_ai.is_set():
            summary = _("Canceled") + " · " + summary
        if errors and not self.closing:
            message = QMessageBox(self)
            message.setWindowTitle("NDEX RAW")
            message.setTextFormat(Qt.PlainText)
            message.setText(summary + "\n" + _("Issues · {count}").format(count=len(errors)) + "\n" + errors[0])
            message.setDetailedText("\n".join(errors))
            message.exec()
        if not self.closing:
            self.summary = summary
            self.select(self.index, keep=True)

    def save_dialog(self, frame=False):
        if not self.export_button.isEnabled():
            return
        path = self.paths[self.index]
        base = (self.out_dir or path.parent) / (path.stem + "_NDEX")
        filters = "PNG 16-bit (*.png)"
        if not frame:
            filters += ";;JPEG 8-bit (*.jpg *.jpeg)"
        name, selected = QFileDialog.getSaveFileName(
            self, _("Export master"), str(base), filters, options=QFileDialog.DontConfirmOverwrite)
        if not name:
            return
        destination = Path(name)
        if not destination.suffix:
            destination = destination.with_suffix(".jpg" if selected.startswith("JPEG") else ".png")
        if destination.exists() or (frame and destination.suffix.lower() != ".png"):
            QMessageBox.warning(self, "NDEX RAW", _("Choose a new filename. Frame requires PNG."))
            return
        self.save_to(destination, frame)

    def save_to(self, destination, frame=False):
        self.persist()
        self.status.setText(_("Rendering full resolution…"))
        self._submit("frame" if frame else "export", engine.export, self.original, self.edit, destination,
                     self.equipment, self.neural)

    def exported(self, result, frame):
        path = self.paths[self.index]
        self.out_dir = result.parent
        self.status.setText(_("Saved") + "  ·  " + str(result))
        self.status.setToolTip(str(result))
        workflow.record_job(app="raw", type="export", source=str(path.parent), destination=str(result.parent),
                            folders={"source": str(path.parent)}, counts={"exported": 1},
                            items=[{"path": str(path), "status": "exported", "destination": str(result)}])
        if frame:
            if not batch.open_frame([result], launch_app):
                QMessageBox.warning(self, "NDEX RAW", _("Master saved. Open it in NDEX Frame manually.") + f"\n{result}")

    def request_preview(self):
        if self.small is not None:
            self.serial += 1
            self.pending = True
            if self.task is None:
                self._start_preview()

    def _start_preview(self):
        edit = replace(self.edit, crop=Edit().crop) if self.canvas.cropping else self.edit
        warnings = self.show_dark.isChecked(), self.show_light.isChecked()
        overlay = None
        if self.canvas.tool and self.local.show_mask.isChecked() and edit.masks:
            overlay = edit.masks[self.local.list.currentIndex()]
        if self.zoom.isChecked():
            if self.drag_start is not None:
                return  # Coalesce slider input until release at native size.
            self.status.setText(_("Rendering full resolution…"))
            self._submit("preview", inspection.native, self.original, edit, self.equipment, self.neural,
                         self.compare.isChecked(), warnings, overlay)
            return
        preview = self.quick if self.drag_start is not None else self.small
        self._submit("preview", preview.render, edit, self.compare.isChecked(), warnings, overlay)

    def _submit(self, kind, fn, *args):
        # A new load/export supersedes a running preview. The single worker runs
        # them in order, without queueing every intermediate slider movement.
        self.pending = False
        self.task = kind, self.serial, self.executor.submit(fn, *args)
        self._enable()
        self.poll.start()

    def _poll(self):
        kind, serial, future = self.task
        if not future.done():
            if kind in ("batch", "sync", "revert") and not self.closing:
                self.status.setText(self.job_progress)
            if kind == "ai" and self.ai_progress and not self.closing:
                device, percent = self.ai_progress
                self.status.setText(_("AI denoise · {device} · {percent}%").format(device=device, percent=percent))
            return
        self.poll.stop()
        self.task = None
        self._enable()
        try:
            result = future.result()
            if kind == "load":
                self.loaded(*result)
            elif kind == "ai":
                self._ai_ready(result)
            elif kind in ("batch", "sync", "revert"):
                self.job_finished(kind, result)
            elif kind == "archive":
                self.status.setText(_("Processed {count} edits · skipped {skipped}").format(
                    count=result[0], skipped=result[1]))
            elif kind == "sample":
                self.commit(replace(self.edit, warmth=result[0], tint=result[1]))
            elif kind == "match":
                self.matched(*result)
            elif kind == "preview":
                if serial == self.serial or (self.drag_start is not None and not self.zoom.isChecked()):
                    self.canvas.after, self.canvas.before, self.histogram.counts = result
                    self.histogram.update()
                    self.canvas.native = self.zoom.isChecked()
                    if self.status.text() == _("Rendering full resolution…"):
                        self.status.setText(_("Native pixels · drag to pan") if self.canvas.native
                                            else self.paths[self.index].name)
                    self.canvas.message = ""
                    if self.summary:
                        self.status.setText(self.summary)
                        self.summary = None
                    self.canvas.update()
            else:
                self.exported(result, kind == "frame")
        except Exception as exc:
            if kind == "batch" and not self.closing:
                self.select(self.index, keep=True)
            if kind == "ai":
                if self.edit.ai_denoise:
                    # A failed/cancelled reopen must not overwrite the saved AI recipe.
                    self.edit = self.saved = replace(self.edit, ai_denoise=False)
                self._sync()
                if not self.closing:
                    self.request_preview()
            if kind == "load":
                self.canvas.message = _("Cannot decode this RAW. Check the file and camera support.")
                self.canvas.update()
            self.status.setText(_("AI denoise canceled.") if isinstance(exc, CancelledError) else str(exc))
            if not self.closing and not isinstance(exc, CancelledError):
                QMessageBox.warning(self, "NDEX RAW", str(exc) if kind == "archive" else f"{self.paths[self.index].name}\n{exc}")
        if kind in ("frame", "export", "match") and not self.closing and self.task is None:
            self.request_preview()
        if self.closing:
            self.close()
        elif self.pending and self.task is None:
            self._start_preview()

    def loaded(self, linear, small, quick, recipe, equipment):
        self.original, self.small, self.quick = linear, small, quick
        self.identity = recipe
        self.recipe = recipe
        self.equipment = equipment
        info = equipment_summary(equipment)
        self.equipment_label.setText(info)
        self.equipment_label.setToolTip(info)
        self.equipment_label.show()
        self.defaults.setEnabled(bool(equipment.camera_key or equipment.legacy_key))
        self.lens_action.setEnabled(bool(equipment.lens_key))
        self.camera_action.setEnabled(bool(equipment.camera_key))
        self.follow_camera.setEnabled(bool(equipment.lens_key and camera_profile_path(equipment.lens_key).is_file()))
        try:
            self.edit, scope, self.recent = initial_edit(recipe, equipment)
            self.saved = self.edit
            self.show_origin(scope)
        except (OSError, ValueError, TypeError) as exc:
            self.recipe = None  # Preserve an unreadable recipe instead of replacing it.
            QMessageBox.warning(self, "NDEX RAW", _("Local edits unavailable. Autosave is disabled.") + f"\n{exc}")
        height, width = linear.shape[:2]
        self.status.setText(f"{width:,} × {height:,}   ·   Linear RGB 16-bit   /   float32   ·   sRGB")
        self.status.setToolTip("")
        self._sync()
        if not self.closing:
            if self.edit.ai_denoise:
                self._start_ai()
            else:
                self.request_preview()
        try:
            session.remember("raw", folders={"source": str(self.paths[self.index].parent)},
                             context={"raw_handoff": str(self.raw_handoff or "")})
        except OSError:
            pass

    def closeEvent(self, event):
        if self.task:
            self.closing = True
            self.cancel_ai.set()
            self.centralWidget().setEnabled(False)
            self.status.setText(_("Waiting for the current task…"))
            event.ignore()
            return
        self.persist()
        if self.edit != self.saved:
            self.closing = False
            self.centralWidget().setEnabled(True)
            self._enable()
            event.ignore()
            return
        self.strip.timer.stop()
        self.executor.shutdown(wait=False, cancel_futures=True)
        event.accept()


STYLE = """
QWidget { background: #101113; color: #eeeef1; font: 13px 'Segoe UI', 'Malgun Gothic', 'Noto Sans', 'Noto Sans CJK KR'; }
QFrame#top, QFrame#panel, QFrame#panel QWidget { background: #1c1d21; }
QFrame#top { border-bottom: 1px solid #303136; }
QFrame#panel { border-left: 1px solid #303136; }
QLabel { background: transparent; }
QLabel#brand, QLabel#accent { background: transparent; font-size: 19px; font-weight: 750; }
QLabel#accent { color: #ff7739; }
QLabel#group { font-size: 14px; font-weight: 700; }
QLabel#status { background: #191a1e; color: #afb2ba; padding: 10px 20px; }
QLabel#equipment { background: #191a1e; color: #dddfe4; padding: 9px 20px 0; }
QMenu { background: #26272c; border: 1px solid #414249; padding: 4px; }
QMenu::item { padding: 8px 12px; }
QMenu::item:selected { background: #454650; }
QMenu::item:disabled { color: #90919a; }
QLabel#note { font-size: 12px; color: #aaaeb7; }
QLabel#value { font-size: 12px; color: #d3d4dc; }
QPushButton, QComboBox, QFrame#panel QPushButton, QFrame#panel QComboBox {
    padding: 6px 10px; border-radius: 6px; border: 1px solid #38393f; background: #26272c;
}
QPushButton:hover, QFrame#panel QPushButton:hover { background: #37383e; }
QPushButton:checked, QFrame#panel QPushButton:checked { background: #422e25; color: #ff935c; }
QPushButton#primary { background: #ff783b; color: #201107; font-weight: 700; padding: 8px 16px; }
QPushButton#primary:hover { background: #ff9865; }
QFrame#panel QPushButton#preset { padding: 6px 3px; font-size: 12px; }
QFrame#panel QPushButton#lensToggle { padding: 6px 1px; min-height: 16px; font-size: 12px; }
QComboBox QAbstractItemView { background: #26272c; selection-background-color: #454650; }
QPushButton:disabled, QPushButton#primary:disabled, QFrame#panel QPushButton:disabled,
QFrame#panel QLabel:disabled { color: #888990; background: #1c1d21; }
QTabWidget::pane { border: none; }
QTabBar::tab { padding: 9px 2px; min-width: 54px; color: #bcbfc8; background: #131417; }
QTabBar::tab:selected { background: #34353b; color: #ff9362; font-weight: 650; }
QSlider::groove:horizontal { height: 4px; border-radius: 2px; background: #50535c; }
QSlider::handle:horizontal { margin: -5px 0; width: 14px; border-radius: 7px; background: #f1f1f4; }
QSlider::handle:horizontal:hover { background: #ff7739; }
QSlider#warmth::groove:horizontal { background: qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #468dff,stop:1 #ffaa44); }
QSlider#tint::groove:horizontal { background: qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #4ace87,stop:1 #ce59c4); }
QSlider#saturation::groove:horizontal { background: qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #c4c4ce,stop:0.3 #ff6965,stop:0.6 #fadb7a,stop:0.8 #4bb288,stop:1 #7171ff); }
"""
