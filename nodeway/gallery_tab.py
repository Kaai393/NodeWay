"""Recent images tab. Only full image data, never thumbnail pixels, leaves the tab."""

from __future__ import annotations

import logging
from collections import OrderedDict
from datetime import datetime

from PyQt6.QtCore import QSize, Qt, QThreadPool, QUrl, pyqtSignal
from PyQt6.QtGui import (
    QColor,
    QDesktopServices,
    QIcon,
    QKeySequence,
    QPixmap,
    QShortcut,
)
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListView,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from . import dialogs
from .gallery import LoadThumbnail, Thumbnails
from .images import MAX_PNG_BYTES, copy_pixels, decode, save_images
from .metadata import read_metadata
from .model import WorkflowError
from .storage import directory
from .visuals import ACCENT, button, icon, label

log = logging.getLogger(__name__)


class ThumbnailGrid(QListWidget):
    def resizeEvent(self, event):
        super().resizeEvent(event)
        # Reserve a scrollbar even before the first thumbnail arrives: loading the
        # last row must not kick the entire grid between two column counts.
        available = max(108, self.width() - 23)
        columns = max(1, (available + 44) // 152)
        tile = available // columns
        size = QSize(tile - 16, min(128, tile - 16))
        if self.iconSize() != size:
            self.setIconSize(size)
            self.setGridSize(QSize(tile, size.height() + 39))


class Preview(QLabel):
    activated = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.full = QPixmap()
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setWordWrap(True)
        self.setMinimumSize(130, 78)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.setStyleSheet(
            "background:#151515; border:1px solid #444; border-top-color:#111; "
            "color:#c4c4c4; border-radius:6px; padding:6px;"
        )
        self.setToolTip("Double-click to view at full size")
        self.setTextFormat(Qt.TextFormat.PlainText)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.scale()

    def scale(self):
        if not self.full.isNull():
            self.setPixmap(
                self.full.scaled(
                    self.size() - QSize(16, 16),
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )

    def mouseDoubleClickEvent(self, event):
        if not self.full.isNull():
            self.activated.emit()
        event.accept()


def timestamp(picture):
    try:
        return datetime.fromtimestamp(picture.stamp).strftime("%d %b %Y, %H:%M")
    except (OverflowError, ValueError, OSError):
        return "Unknown date"


class GalleryTab(QWidget):
    def __init__(self, owner):
        super().__init__()
        self.owner, self.source = owner, owner.gallery
        self.batch = 0
        self.remembered = None
        self.value = ""
        self.entries = []
        self.thumbs = OrderedDict()
        self.bus = Thumbnails(self)
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(2)
        self.bus.loaded.connect(self.loaded)
        self.setObjectName("lite")
        body = QVBoxLayout(self)
        body.setSpacing(10)
        top = QHBoxLayout()
        top.addWidget(label("Recent images", name="subhead"))
        self.count = label(name="muted")
        top.addWidget(self.count)
        top.addStretch()
        self.clear = button(
            "Clear temporary",
            "delete",
            self.clear_temporary,
            tip="Clear temporary images from Gallery. Saved files are kept.",
        )
        top.addWidget(self.clear)
        top.addWidget(button(symbol="folder", callback=self.open_folder, tip="Open images folder"))
        top.addWidget(button(symbol="retry", callback=self.refresh, tip="Refresh saved images"))
        body.addLayout(top)
        filters = QHBoxLayout()
        self.filter = QComboBox()
        self.filter.setAccessibleName("Image storage")
        self.filter.addItems(["All images", "Temporary", "Saved"])
        self.filter.currentIndexChanged.connect(self.render_grid)
        filters.addWidget(self.filter)
        self.search = QLineEdit()
        self.search.addAction(icon("search", "#adadad"), QLineEdit.ActionPosition.LeadingPosition)
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText("Find a node, date or file…")
        self.search.setMinimumWidth(56)
        self.search.textChanged.connect(self.render_grid)
        self.search.returnPressed.connect(self.focus_grid)
        filters.addWidget(self.search, 1)
        self.prev = button(symbol="prev", callback=lambda: self.step(-1), tip="Previous image")
        self.next = button(symbol="next", callback=lambda: self.step(1), tip="Next image")
        filters.addWidget(self.prev)
        filters.addWidget(self.next)
        body.addLayout(filters)
        row = QHBoxLayout()
        row.setSpacing(12)
        self.grid = ThumbnailGrid()
        self.grid.setObjectName("gallery")
        self.grid.setViewMode(QListView.ViewMode.IconMode)
        self.grid.setResizeMode(QListView.ResizeMode.Adjust)
        self.grid.setMovement(QListView.Movement.Static)
        self.grid.setUniformItemSizes(False)
        self.grid.setMinimumWidth(132)
        self.grid.setVerticalScrollMode(QListView.ScrollMode.ScrollPerPixel)
        self.grid.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.grid.currentItemChanged.connect(self.select)
        self.grid.itemActivated.connect(lambda: self.action("full"))
        row.addWidget(self.grid, 5)
        right = QVBoxLayout()
        self.preview = Preview()
        self.preview.activated.connect(lambda: self.action("full"))
        right.addWidget(self.preview, 1)
        self.info = label(name="hint")
        self.info.setMinimumWidth(10)
        self.info.setFixedHeight(42)
        self.info.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        right.addWidget(self.info)
        row.addLayout(right, 7)
        body.addLayout(row, 1)
        controls = QHBoxLayout()
        controls.setSpacing(6)
        self.actions = {}
        for key, title, symbol in (
            ("full", "Full screen", "fit"),
            ("copy", "Copy", "copy"),
            ("save", "Save PNG", "save"),
            ("metadata", "Metadata", "read_metadata"),
            ("use", "Use as input", "plus"),
            ("forget", "Forget", "delete"),
        ):
            if key == "forget":
                controls.addStretch()
            b = button(
                title,
                symbol,
                lambda k=key: self.action(k),
                tip="Remove from temporary gallery" if key == "forget" else title,
                color=ACCENT if key == "use" else "#dedede",
            )
            self.actions[key] = b
            controls.addWidget(b)
        body.addLayout(controls)
        self.copy_shortcut = QShortcut(QKeySequence.StandardKey.Copy, self)
        self.copy_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.copy_shortcut.activated.connect(lambda: self.action("copy"))
        self.source.changed.connect(self.refresh)
        self.select(None)

    def focus_grid(self):
        self.grid.setFocus()
        if self.grid.count():
            self.grid.setCurrentRow(0)

    def find(self):
        self.search.setFocus()
        self.search.selectAll()

    def clear_temporary(self):
        if (
            self.source.temporary
            and QMessageBox.question(
                self,
                "Clear temporary images",
                "Remove all temporary images from Gallery? This cannot be undone. Saved files are kept.",
            )
            == QMessageBox.StandardButton.Yes
        ):
            self.source.discard()

    def open_folder(self):
        try:
            path = directory(self.source.root, "images")
            if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
                self.info.setText("Open images/ beside nw.py to find your files.")
        except (OSError, WorkflowError):
            self.info.setText("Cannot open images/.")
            log.exception("Could not open images directory")

    def step(self, delta):
        pos = self.grid.currentRow() + delta
        if 0 <= pos < self.grid.count():
            self.grid.setCurrentRow(pos)
            self.grid.scrollToItem(self.grid.currentItem())

    def refresh(self):
        if not self.isVisible():
            return
        self.clear.setEnabled(bool(self.source.temporary))
        try:
            self.entries = self.source.entries()
        except (OSError, WorkflowError):
            self.entries = self.source.temporary.copy()
            self.owner.notify("Could not open images/. Showing temporary images only.", True)
            log.exception("Gallery scan failed")
        present = {(p.key, p.stamp) for p in self.entries}
        for key in list(self.thumbs):
            if key not in present:
                self.thumbs.pop(key)
        self.render_grid()

    def render_grid(self):
        if not self.isVisible():
            return
        self.batch += 1
        self.pool.clear()
        self.grid.blockSignals(True)
        self.grid.clear()
        mode = self.filter.currentIndex()
        query = self.search.text().strip().casefold()
        target = 0
        for picture in self.entries:
            if mode and mode != (2 if picture.path else 1):
                continue
            stamp = timestamp(picture)
            title = picture.title + ("\n" + picture.path.name if picture.path else "")
            if query and query not in (title + " " + stamp).casefold():
                continue
            row = self.grid.count()
            if self.remembered == picture.key:
                target = row
            cache_key = (picture.key, picture.stamp)
            cached = self.thumbs.get(cache_key)
            status = "Saved" if picture.path else "Temp"
            item = QListWidgetItem(cached or icon("image"), f"{status}  ·  {stamp[-5:]}")
            item.picture = picture
            item.setToolTip(title + "\n" + stamp)
            item.setForeground(QColor("#a6dfcc" if picture.path else "#ffba81"))
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.grid.addItem(item)
            if not cached:
                self.pool.start(LoadThumbnail(picture, self.bus, self.batch, row))
        self.grid.blockSignals(False)
        self.count.setText(f"  {self.grid.count()} / {len(self.entries)}")
        if self.grid.count():
            self.grid.setCurrentRow(target)
            self.grid.scrollToItem(self.grid.currentItem())
        else:
            self.select(None)

    def loaded(self, batch, row, image):
        if batch != self.batch or not self.grid.item(row):
            return
        item = self.grid.item(row)
        thumbnail = QIcon(QPixmap.fromImage(image))
        self.thumbs[(item.picture.key, item.picture.stamp)] = thumbnail
        while len(self.thumbs) > 72:
            self.thumbs.popitem(last=False)
        item.setIcon(thumbnail)

    def select(self, item):
        self.preview.full = QPixmap()
        self.value = ""
        self.preview.setText(
            "No matching images."
            if self.entries
            else "No images yet. Run an image request or save a preview."
        )
        self.info.setText("Temporary images stay in memory\nfor this session only.")
        self.info.setToolTip("")
        if item:
            picture = item.picture
            self.remembered = picture.key
            try:
                value = picture.load()
                full = QPixmap.fromImage(decode(value))
                self.preview.full, self.value = full, value
                status = picture.path.name if picture.path else "Temporary · not saved"
                description = f"{picture.title}   ·   {full.width()} × {full.height()}   ·   {timestamp(picture)}"
                self.info.setText(
                    f"{full.width()} × {full.height()}   ·   {picture.title}\n{status}"
                )
                self.info.setToolTip(description + "\n" + status)
                self.preview.scale()
            except (OSError, WorkflowError, RuntimeError):
                self.preview.setText("Unavailable image")
                self.info.setText("Check the file or refresh Gallery.")
                log.warning("Gallery could not open selection")
        for key, action in self.actions.items():
            action.setEnabled(
                bool(self.value) and (key not in ("forget", "save") or not item.picture.path)
            )
        row = self.grid.currentRow()
        self.prev.setEnabled(row > 0)
        self.next.setEnabled(0 <= row < self.grid.count() - 1)

    def action(self, key):
        item, value = self.grid.currentItem(), self.value
        if not item or not value or not self.actions[key].isEnabled():
            return
        picture = item.picture
        try:
            if key == "copy":
                copy_pixels(QApplication.clipboard(), value)
                self.owner.notify(
                    f"Copied {self.preview.full.width()} × {self.preview.full.height()} pixels"
                )
            elif key == "full":
                dialogs.fullscreen(self, value)
            elif key == "save":
                name = save_images(self.source.root, {"image": value})["image"]
                self.remembered = name
                self.source.saved(value, name, picture.key)
                self.owner.notify("Saved to images/" + name)
            elif key == "metadata":
                self.owner.inspect_metadata(read_metadata(value))
            elif key == "forget":
                self.source.discard(picture.key)
            elif key == "use":
                if len(value.partition(",")[2]) > (MAX_PNG_BYTES // 3) * 4:
                    raise WorkflowError("Too large to embed. Import with Resize down enabled.")
                self.owner.add_picture(value)
        except WorkflowError as exc:
            self.owner.notify(str(exc), True)
        except OSError:
            log.exception("Gallery save failed")
            self.owner.notify("Could not save image. Check permissions and disk space.", True)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        narrow, tiny = self.width() < 790, self.width() < 570
        margin = 9 if narrow else 18
        self.layout().setContentsMargins(margin, margin, margin, margin)
        self.layout().setSpacing(7 if narrow else 12)
        self.clear.setText("" if tiny else "  Clear temporary")
        for key, control in self.actions.items():
            compact = narrow and (tiny or key not in ("use", "save"))
            control.setText("" if compact else "  " + control.accessibleName())
            control.setStyleSheet("padding:6px 9px;" if narrow else "")

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()

    def hideEvent(self, event):
        self.batch += 1
        self.pool.clear()
        self.grid.clear()
        self.entries = []
        self.thumbs.clear()
        self.select(None)
        super().hideEvent(event)
