"""A bounded session gallery alongside the actual PNGs in the portable images folder."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import QObject, QRunnable, QSize, Qt, QThreadPool, QUrl, pyqtSignal
from PyQt6.QtGui import (
    QDesktopServices,
    QIcon,
    QImage,
    QKeySequence,
    QPixmap,
    QShortcut,
)
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QListView,
    QListWidget,
    QListWidgetItem,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from . import dialogs
from .images import MAX_PNG_BYTES, copy_pixels, data_url, decode, save_images
from .metadata import read_metadata
from .model import MAX_BYTES, WorkflowError, uid
from .storage import directory
from .visuals import button, icon, label

log = logging.getLogger(__name__)
TEMP_COUNT = 36
TEMP_BYTES = 64 * 1024 * 1024
SAVED_COUNT = 120


@dataclass(eq=False)
class Picture:
    key: str
    title: str
    stamp: float
    value: str = ""
    path: Path | None = None

    def load(self):
        if self.value:
            return self.value
        path = self.path
        if not path or path.is_symlink() or path.resolve() != path or not path.is_file():
            raise WorkflowError("File no longer available. Refresh the gallery.")
        with path.open("rb") as source:
            raw = source.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise WorkflowError("This PNG exceeds 16 MiB.")
        return data_url(raw)


class Gallery(QObject):
    changed = pyqtSignal()

    def __init__(self, owner):
        super().__init__(owner)
        self.root = owner.store.root
        self.temporary = []
        self.labels = {}

    def record(self, rendered, values):
        files = {
            v["image"]: v["filename"] for v in values.values() if "filename" in v and v.get("image")
        }
        for title, value in rendered:
            if value in files:
                self.labels[files[value]] = title
            else:
                self.temporary.insert(0, Picture(uid(), title, time.time(), value))
        while (
            len(self.temporary) > TEMP_COUNT
            or sum(len(p.value) for p in self.temporary) > TEMP_BYTES
        ):
            self.temporary.pop()
        if files or rendered:
            self.changed.emit()

    def saved(self, value, filename):
        match = next((p for p in self.temporary if p.value == value), None)
        if match:
            self.temporary.remove(match)
            self.labels[filename] = match.title
        self.changed.emit()

    def discard(self):
        self.temporary.clear()
        self.changed.emit()

    def entries(self, mode=0):
        items = [] if mode == 2 else self.temporary.copy()
        if mode != 1:
            folder = directory(self.root, "images")
            saved = []
            for path in folder.glob("NodeWay-*.png"):
                try:
                    if path.is_symlink() or not path.is_file():
                        continue
                    saved.append(
                        Picture(
                            path.name,
                            self.labels.get(path.name, "Saved PNG"),
                            path.stat().st_mtime,
                            path=path,
                        )
                    )
                except OSError:
                    log.warning("Gallery skipped an unavailable file")
            items.extend(sorted(saved, key=lambda item: -item.stamp)[:SAVED_COUNT])
        return sorted(items, key=lambda item: -item.stamp)


class Thumbnails(QObject):
    loaded = pyqtSignal(int, int, QImage)


class LoadThumbnail(QRunnable):
    def __init__(self, picture, signals, batch, row):
        super().__init__()
        self.picture, self.bus, self.batch, self.row = picture, signals, batch, row

    def run(self):
        try:
            image = decode(self.picture.load())
            scaled = image.scaled(
                116,
                90,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            self.bus.loaded.emit(self.batch, self.row, scaled)
        except (OSError, WorkflowError, RuntimeError):
            log.warning("Gallery could not load thumbnail")


class GalleryDialog(QDialog):
    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self.source = owner.gallery
        self.setWindowTitle("Gallery / NodeWay")
        screen = self.screen().availableGeometry()
        self.resize(min(1000, screen.width() - 36), min(680, owner.height(), screen.height() - 78))
        self.batch = 0
        self.bus = Thumbnails(self)
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(2)
        self.bus.loaded.connect(self.loaded)
        self.value = ""
        self.pixmap = QPixmap()
        body = QVBoxLayout(self)
        body.setContentsMargins(14, 14, 14, 14)
        body.setSpacing(12)
        top = QHBoxLayout()
        top.addWidget(label("Recent images", name="subhead"))
        self.filter = QComboBox()
        self.filter.addItems(["All images", "Temporary", "Saved"])
        self.filter.currentIndexChanged.connect(self.refresh)
        top.addWidget(self.filter)
        self.count = label(name="hint")
        top.addWidget(self.count)
        top.addStretch()
        self.clear = button(
            "Clear temporary",
            callback=self.source.discard,
            tip="Forget session thumbnails. No saved files are deleted.",
        )
        top.addWidget(self.clear)
        top.addWidget(button(symbol="folder", callback=self.open_folder, tip="Open images folder"))
        top.addWidget(button(symbol="retry", callback=self.refresh, tip="Refresh saved images"))
        body.addLayout(top)
        row = QHBoxLayout()
        row.setSpacing(12)
        self.grid = QListWidget()
        self.grid.setObjectName("gallery")
        self.grid.setViewMode(QListView.ViewMode.IconMode)
        self.grid.setResizeMode(QListView.ResizeMode.Adjust)
        self.grid.setMovement(QListView.Movement.Static)
        self.grid.setIconSize(QSize(116, 90))
        self.grid.setGridSize(QSize(136, 128))
        # Placeholder and loaded icons have different intrinsic sizes.
        self.grid.setUniformItemSizes(False)
        self.grid.setMinimumWidth(290)
        self.grid.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.grid.currentItemChanged.connect(self.select)
        self.grid.itemDoubleClicked.connect(lambda: self.action("full"))
        row.addWidget(self.grid, 5)
        right = QWidget()
        side = QVBoxLayout(right)
        side.setContentsMargins(0, 0, 0, 0)
        self.preview = label()
        self.preview.setStyleSheet(
            "background:#151515; border:1px solid #414141; border-radius:5px; padding:4px;"
        )
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.preview.setWordWrap(True)
        self.preview.setMinimumSize(220, 114)
        side.addWidget(self.preview, 1)
        self.info = label(name="hint")
        self.info.setWordWrap(True)
        self.info.setMinimumHeight(37)
        side.addWidget(self.info)
        row.addWidget(right, 6)
        body.addLayout(row, 1)
        controls = QHBoxLayout()
        self.actions = {}
        for key, title, symbol in (
            ("full", "Full screen", "fit"),
            ("copy", "Copy", "copy"),
            ("save", "Save PNG", "save"),
            ("metadata", "Metadata", "read_metadata"),
            ("use", "Use as input", "plus"),
        ):
            action = button(title, symbol, lambda k=key: self.action(k))
            self.actions[key] = action
            controls.addWidget(action)
        controls.addStretch()
        controls.addWidget(button("Close", callback=self.reject))
        body.addLayout(controls)
        QShortcut(QKeySequence.StandardKey.Copy, self).activated.connect(
            lambda: self.action("copy")
        )
        self.source.changed.connect(self.refresh)

    def open_folder(self):
        try:
            path = directory(self.source.root, "images")
            if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
                self.info.setText("Open images/ beside nw.py to find your files.")
        except (OSError, WorkflowError):
            self.info.setText("Cannot open images/.")
            log.exception("Could not open images directory")

    def refresh(self):
        if not self.isVisible():
            return
        current = self.grid.currentItem()
        selected = current.picture.key if current else None
        self.batch += 1
        self.pool.clear()
        self.grid.clear()
        self.clear.setEnabled(bool(self.source.temporary))
        try:
            entries = self.source.entries(self.filter.currentIndex())
        except (OSError, WorkflowError):
            self.select(None)
            self.info.setText("Could not open images/. Check permissions.")
            log.exception("Gallery scan failed")
            return
        self.count.setText(f"{len(entries)} total")
        if not entries:
            self.select(None)
            return
        target = 0
        self.grid.blockSignals(True)
        for i, picture in enumerate(entries):
            status = "Saved" if picture.path else "Temp"
            stamp = datetime.fromtimestamp(picture.stamp).strftime("%H:%M")
            item = QListWidgetItem(icon("image"), f"{status}  {stamp}")
            item.picture = picture
            item.setToolTip(picture.path.name if picture.path else picture.title)
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.grid.addItem(item)
            if picture.key == selected:
                target = i
            self.pool.start(LoadThumbnail(picture, self.bus, self.batch, i))
        self.grid.setCurrentRow(target)
        self.grid.blockSignals(False)
        self.select(self.grid.currentItem())

    def loaded(self, batch, row, image):
        if batch == self.batch and self.grid.item(row):
            self.grid.item(row).setIcon(QIcon(QPixmap.fromImage(image)))

    def select(self, item):
        self.pixmap = QPixmap()
        self.value = ""
        self.preview.setText("No images here yet. Run an image request or save a preview.")
        self.info.setText("Temporary images stay in memory for this session only.")
        if item:
            try:
                picture = item.picture
                value = picture.load()
                self.pixmap = QPixmap.fromImage(decode(value))
                self.value = value
                stamp = datetime.fromtimestamp(picture.stamp).strftime("%d %b, %H:%M:%S")
                status = picture.path.name if picture.path else "Temporary / not saved"
                self.info.setText(
                    f"{picture.title[:32]}   {self.pixmap.width()} x {self.pixmap.height()}   {stamp}\n{status}"
                )
                self.scale_preview()
            except (OSError, WorkflowError):
                self.preview.setText("Unavailable image")
                self.info.setText("Could not open image. Check the file or refresh the gallery.")
                log.warning("Gallery could not open selection")
        for key, action in self.actions.items():
            action.setEnabled(bool(self.value) and not (key == "save" and item.picture.path))

    def action(self, key):
        item, value = self.grid.currentItem(), self.value
        if not item or not value:
            return
        try:
            if key == "copy":
                copy_pixels(QApplication.clipboard(), value)
                self.info.setText(f"Copied {self.pixmap.width()} x {self.pixmap.height()} pixels")
            elif key == "full":
                dialogs.fullscreen(self, value)
            elif key == "save":
                name = save_images(self.source.root, {"image": value})["image"]
                self.source.saved(value, name)
                self.info.setText("Saved to images/" + name)
            elif key == "metadata":
                self.owner.inspect_metadata(read_metadata(value))
            elif key == "use":
                if len(value.partition(",")[2]) > (MAX_PNG_BYTES // 3) * 4:
                    raise WorkflowError("Too large to embed. Import with Resize down enabled.")
                if self.owner.add_picture(value):
                    self.hide()
        except WorkflowError as exc:
            log.warning("Gallery: %s", exc)
            self.info.setText(str(exc))
        except OSError:
            log.exception("Gallery save failed")
            self.info.setText("Could not save image. Check permissions and disk space.")

    def scale_preview(self):
        if not self.pixmap.isNull():
            self.preview.setPixmap(
                self.pixmap.scaled(
                    self.preview.size() - QSize(12, 12),
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.scale_preview()

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()

    def hideEvent(self, event):
        self.batch += 1
        self.pool.clear()
        self.grid.clear()
        self.select(None)
        super().hideEvent(event)
