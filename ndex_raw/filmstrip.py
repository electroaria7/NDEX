"""Small, read-only catalogue. One outstanding worker request, visible photos first."""
from collections import OrderedDict, deque
from xml.etree import ElementTree

import rawpy
from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QIcon, QImage, QPixmap, QTransform
from PySide6.QtWidgets import QListWidget, QListWidgetItem

from ndex_common import performance, xmp
from ndex_common.i18n import _
from ndex_raw import engine, recipes


def flags(path):
    try:
        root = ElementTree.parse(xmp.sidecar_path_for(path))
        values = {}
        for element in root.iter():
            values.update(element.attrib)
            if element.text:
                values[element.tag] = element.text.strip()
        labels = {v.text for v in root.iter(f"{{{xmp.RDF_NS}}}li")}
        labels.add(values.get(f"{{{xmp.XMP_NS}}}Label"))
        rating = max(0, min(5, int(values.get(f"{{{xmp.XMP_NS}}}Rating", 0))))
        return rating, bool(labels & {"NDEX Pick", "NDEX Selected"})
    except (OSError, ValueError, ElementTree.ParseError, LookupError):
        return 0, False


def thumbnail(path):
    recipe = recipes.recipe_path(path)
    image = QImage()
    try:
        with rawpy.imread(str(path)) as raw:
            try:
                thumb = raw.extract_thumb()
                if thumb.format == rawpy.ThumbFormat.JPEG:
                    image = QImage.fromData(thumb.data)
                else:
                    image = engine.as_qimage(thumb.data)
            except rawpy.LibRawError:
                pass
            if image.isNull():
                image = engine.as_qimage(raw.postprocess(half_size=True, use_camera_wb=True))
            else:
                angle = {3: 180, 5: -90, 6: 90}.get(raw.sizes.flip, 0)
                sideways = (image.width() > image.height()) == (raw.sizes.width > raw.sizes.height)
                if angle and (angle == 180 or sideways):
                    image = image.transformed(QTransform().rotate(angle))
    except Exception:
        pass  # Thumbnail failure must not prevent opening the original.
    factor = 2 if performance.current.fine else 1
    return recipe, image.scaled(156*factor, 100*factor, Qt.KeepAspectRatio, Qt.SmoothTransformation)


class Filmstrip(QListWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.setViewMode(QListWidget.IconMode)
        self.setFlow(QListWidget.LeftToRight)
        self.setWrapping(False)
        self.setMovement(QListWidget.Static)
        self.setSelectionMode(QListWidget.ExtendedSelection)
        self.setHorizontalScrollMode(QListWidget.ScrollPerPixel)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setIconSize(QSize(80, 48))
        self.setGridSize(QSize(102, 74))
        self.setFixedHeight(95)
        self.setUniformItemSizes(True)
        self.setStyleSheet("""QListWidget {border:none; background:#191a1e;}
            QListWidget::item {border:1px solid #303136; border-radius:5px; color:#ffc785;}
            QListWidget::item:selected {background:#472f23; border:1px solid #ff783b;}""")
        self.clicked.connect(self.activate_photo)
        self.timer = QTimer(self, interval=35)
        self.timer.timeout.connect(self.tick)
        self.horizontalScrollBar().valueChanged.connect(self.schedule)
        self.job = None
        self.paths = []

    def schedule(self):
        self.timer.start()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.schedule()

    def activate_photo(self, index):
        if len(self.selectedItems()) == 1 and self.item(index.row()).isSelected():
            if index.row() != self.window.index:
                self.window.select(index.row())

    def populate(self, paths):
        self.clear()
        self.paths = paths
        self.loaded = {}
        self.icons = OrderedDict()
        self.icon_bytes = 0
        self.ratings = {}
        self.waiting = deque(range(len(paths)))
        for n, path in enumerate(paths):
            item = QListWidgetItem(str(n + 1))
            item.setToolTip(str(path))
            item.setSizeHint(QSize(98, 72))
            self.addItem(item)
        self.schedule()

    def selected_paths(self):
        return [self.paths[i.row()] for i in sorted(self.selectedIndexes(), key=lambda i: i.row())
                if not self.isRowHidden(i.row())]

    def refresh(self, n):
        item = self.item(n)
        rating, pick = self.ratings.get(n, (0, False))
        recipe = self.loaded.get(n)
        edited = bool(recipe and recipe.is_file())
        item.setText(f"{n+1} " + ("✓ " if pick else "") + (f"★{rating} " if rating else "") + ("●" if edited else ""))
        item.setToolTip(str(self.paths[n]) + (" · " + _("Edited") if edited else ""))
        hidden = rating < self.window.rating.currentIndex()
        if hidden:
            item.setSelected(False)
        if item.isHidden() != hidden:
            item.setHidden(hidden)

    def refilter(self):
        for n in range(len(self.paths)):
            self.refresh(n)
        self.schedule()

    def tick(self):
        if self.window.closing or not self.paths:
            self.timer.stop()
            return
        if self.job:
            paths, rows, kind, future = self.job
            if not future.done():
                return
            self.job = None
            if paths is self.paths:
                if kind == "flags":
                    for n, pair in zip(rows, future.result()):
                        self.ratings[n] = pair
                        self.refresh(n)
                else:
                    n = rows[0]
                    self.loaded[n] = None
                    if not future.exception():
                        recipe, image = future.result()
                        self.loaded[n] = recipe
                        if not image.isNull():
                            pixmap = QPixmap.fromImage(image)
                            self.item(n).setIcon(QIcon(pixmap))
                            self.icons[n] = pixmap.width() * pixmap.height() * 4
                            self.icon_bytes += self.icons[n]
                            while self.icon_bytes > performance.current.memory_bytes and len(self.icons) > 1:
                                old, size = self.icons.popitem(last=False)
                                self.icon_bytes -= size
                                self.item(old).setIcon(QIcon())
                                self.loaded.pop(old, None)
                    self.refresh(n)
        if self.window.task and self.window.task[0] != "preview":
            return
        submit = self.window.executor.submit
        # Grid cells have fixed widths, including when a rating filter hides rows.
        left = self.horizontalScrollBar().value() // self.gridSize().width()
        visible = self.viewport().width() // self.gridSize().width() + 2
        margin = 2 if performance.current.prefetch else 0
        for n in self.visible_rows[max(0, left-margin):left+visible+margin]:
            if n in self.icons:
                self.icons.move_to_end(n)
            if n in self.ratings and n not in self.loaded:
                self.job = self.paths, [n], "thumb", submit(thumbnail, self.paths[n])
                return
        if self.waiting:
            rows = [self.waiting.popleft() for _ in range(min(32, len(self.waiting)))]
            self.job = self.paths, rows, "flags", submit(_read_flags, [self.paths[n] for n in rows])
            return
        self.timer.stop()

    @property
    def visible_rows(self):
        if not self.window.rating.currentIndex():
            return range(len(self.paths))
        return [n for n in range(len(self.paths)) if not self.isRowHidden(n)]


def _read_flags(paths):
    return [flags(path) for path in paths]
