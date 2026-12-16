"""Recent images tab. Only full image data, never thumbnail pixels, leaves the tab."""

from __future__ import annotations

import logging
from collections import OrderedDict
from datetime import datetime

from PyQt6.QtCore import QRect, QRectF, QSize, Qt, QThreadPool, QUrl, pyqtSignal
from PyQt6.QtGui import (
    QColor,
    QDesktopServices,
    QIcon,
    QKeySequence,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QShortcut,
)
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QBoxLayout,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListView,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QSizePolicy,
    QStyle,
    QStyledItemDelegate,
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


class ThumbnailTile(QStyledItemDelegate):
    """Equal-size contact sheet. Center-crop thumbnails only, never the source."""

    def sizeHint(self, option, index):
        return self.parent().gridSize()

    def paint(self, painter, option, index):
        picture = self.parent().item(index.row()).picture
        selected = option.state & QStyle.StateFlag.State_Selected
        hovered = option.state & QStyle.StateFlag.State_MouseOver
        panel = option.rect.adjusted(4, 4, -4, -4)
        if panel.width() < 40:
            return
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.setPen(
            QPen(
                QColor(ACCENT if selected else "#777777" if hovered else "#454545"),
                1.5 if selected else 1,
            )
        )
        painter.setBrush(QColor("#493627" if selected else "#393939" if hovered else "#2b2b2b"))
        painter.drawRoundedRect(panel, 5, 5)
        image = panel.adjusted(5, 5, -5, -44)
        renderer = index.data(Qt.ItemDataRole.DecorationRole)
        if renderer and image.height() > 0:
            px = renderer.pixmap(280, 200)
            if not px.isNull():
                painter.save()
                clip = QPainterPath()
                clip.addRoundedRect(QRectF(image), 3, 3)
                painter.setClipPath(clip)
                scale = max(image.width() / px.width(), image.height() / px.height())
                rect = QRect(0, 0, round(px.width() * scale), round(px.height() * scale))
                rect.moveCenter(image.center())
                painter.drawPixmap(rect, px)
                painter.restore()
        left, y, width = panel.left() + 7, image.bottom() + 4, panel.width() - 14
        fm = painter.fontMetrics()
        short = fm.elidedText(picture.title, Qt.TextElideMode.ElideRight, width)
        painter.setPen(QColor("#ffffff" if selected else "#eaeaea"))
        painter.drawText(left, y, width, 18, Qt.AlignmentFlag.AlignCenter, short)
        painter.setPen(QColor("#90dfc9" if picture.path else "#ffb07a"))
        status = "Saved" if picture.path else "Temp"
        line = f"{status}  ·  {timestamp(picture)[-5:]}"
        painter.drawText(left, y + 17, width, 17, Qt.AlignmentFlag.AlignCenter, line)
        painter.restore()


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
            self.setGridSize(QSize(tile, min(122, round(size.height() * 0.84)) + 56))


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
        self.pinned = None
        self.pinned_value = ""
        self.oldest = False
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
        self.compare = button(
            "Compare",
            "compare",
            self.pin,
            tip="Pin this preview, then select another image to compare",
        )
        self.compare.setCheckable(True)
        top.addWidget(self.compare)
        self.sort = button(
            symbol="sort", callback=self.toggle_sort, tip="Newest first · Click for oldest first"
        )
        top.addWidget(self.sort)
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
        self.search.setPlaceholderText("Node, task #, date or file…")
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
        self.grid.setItemDelegate(ThumbnailTile(self.grid))
        self.grid.setUniformItemSizes(True)
        self.grid.setMouseTracking(True)
        self.grid.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.grid.setAccessibleName(
            "Recent images · Ctrl or Shift to select several temporary images"
        )
        self.grid.itemSelectionChanged.connect(self.selection_changed)
        self.grid.setMinimumWidth(132)
        self.grid.setVerticalScrollMode(QListView.ScrollMode.ScrollPerPixel)
        self.grid.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.grid.currentItemChanged.connect(self.select)
        self.grid.itemActivated.connect(lambda: self.action("full"))
        row.addWidget(self.grid, 5)
        right = QVBoxLayout()
        self.pair = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.pair.setSpacing(5)
        self.reference = Preview()
        self.reference.activated.connect(self.open_pinned)
        self.reference.hide()
        self.preview = Preview()
        self.preview.activated.connect(lambda: self.action("full"))
        self.pair.addWidget(self.reference, 1)
        self.pair.addWidget(self.preview, 1)
        right.addLayout(self.pair, 1)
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

    def show_task(self, number):
        self.filter.setCurrentIndex(0)
        self.search.setText(f"#{number}")
        self.focus_grid()

    def toggle_sort(self):
        self.oldest = not self.oldest
        self.sort.setIcon(
            icon("sort_asc" if self.oldest else "sort", ACCENT if self.oldest else "#dedede")
        )
        self.sort.setToolTip(
            "Oldest first · Click for newest first"
            if self.oldest
            else "Newest first · Click for oldest first"
        )
        self.render_grid()

    def open_pinned(self):
        if self.pinned_value:
            dialogs.fullscreen(self, self.pinned_value)

    def pin(self):
        item = self.grid.currentItem()
        if self.compare.isChecked() and item and self.value:
            self.pinned = item.picture.key
            self.pinned_value = self.value
            self.reference.full = QPixmap(self.preview.full)
            self.reference.setToolTip(
                "Pinned · " + item.picture.title + " · Double-click for full size"
            )
            self.reference.show()
            self.reference.scale()
            self.compare.setText("" if self.width() < 685 else "  Unpin")
            self.compare.setIcon(icon("compare", ACCENT))
            self.compare.setToolTip("Remove the pinned preview")
            if self.grid.count() > 1:
                self.step(1 if self.grid.currentRow() < self.grid.count() - 1 else -1)
        else:
            self.unpin()

    def unpin(self):
        self.reference.hide()
        self.reference.full = QPixmap()
        self.reference.clear()
        self.pinned = None
        self.pinned_value = ""
        self.compare.setChecked(False)
        self.compare.setEnabled(bool(self.value))
        self.compare.setText("" if self.width() < 685 else "  Compare")
        self.compare.setIcon(icon("compare"))
        self.compare.setToolTip("Pin this preview, then select another image to compare")

    def selected_temporary(self):
        return [it.picture for it in self.grid.selectedItems() if not it.picture.path]

    def selection_changed(self):
        count = len(self.selected_temporary())
        for name in ("save", "forget"):
            b = self.actions[name]
            b.setEnabled(bool(count))
            verb = "Save PNG" if name == "save" else "Forget"
            text = verb + (f" ({count})" if count > 1 else "")
            b.setToolTip(text + " · Temporary images only · Ctrl/Shift for multiple")
            compact = self.width() < 790 and (self.width() < 570 or name == "forget")
            b.setText("" if compact else "  " + text)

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
        if self.pinned and not any(key == self.pinned for key, _ in present):
            self.unpin()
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
        for picture in reversed(self.entries) if self.oldest else self.entries:
            if mode and mode != (2 if picture.path else 1):
                continue
            stamp = timestamp(picture)
            title = picture.title + ("\n" + picture.path.name if picture.path else "")
            if picture.task is not None:
                title = f"#{picture.task} · {title}"
            if query.startswith("#") and query[1:].isdigit():
                if query != f"#{picture.task}":
                    continue
            elif query and query not in (title + " " + stamp).casefold():
                continue
            row = self.grid.count()
            if self.remembered == picture.key:
                target = row
            cache_key = (picture.key, picture.stamp)
            cached = self.thumbs.get(cache_key)
            status = "Saved" if picture.path else "Temp"
            item = QListWidgetItem(
                cached or icon("image"), f"{picture.title}\n{status}  ·  {stamp[-5:]}"
            )
            item.picture = picture
            item.setToolTip(title + "\n" + stamp)
            item.setForeground(QColor("#a6dfcc" if picture.path else "#ffba81"))
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.grid.addItem(item)
            if not cached:
                self.pool.start(LoadThumbnail(picture, self.bus, self.batch, row))
        self.grid.blockSignals(False)
        self.count.setText(f"  {self.grid.count()} / {len(self.entries)}")
        self.count.setToolTip(
            "Ctrl or Shift selects multiple images. Only temporary images can be saved or forgotten."
        )
        if self.grid.count():
            self.grid.setCurrentRow(target)
            self.grid.scrollToItem(self.grid.currentItem())
        else:
            self.select(None)
        self.selection_changed()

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
                task = f"#{picture.task}  ·  " if picture.task else ""
                self.info.setText(
                    f"{task}{full.width()} × {full.height()}   ·   {picture.title}\n{status}"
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
        self.compare.setEnabled(bool(self.value or self.pinned))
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
                selected = self.selected_temporary()
                if not selected:
                    return
                files = save_images(self.source.root, {p.key: p.value for p in selected})
                self.remembered = files.get(picture.key, picture.key)
                if self.pinned in files:
                    self.pinned = files[self.pinned]
                self.source.saved_batch(files)
                self.owner.notify(
                    "Saved to images/" + self.remembered
                    if len(files) == 1
                    else f"Saved {len(files)} PNGs to images/"
                )
            elif key == "metadata":
                self.owner.inspect_metadata(read_metadata(value))
            elif key == "forget":
                self.source.discard([p.key for p in self.selected_temporary()])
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
        self.clear.setText("" if self.width() < 750 else "  Clear temporary")
        self.count.setVisible(self.width() >= 520)
        self.compare.setText(
            "" if self.width() < 685 else "  Unpin" if self.pinned else "  Compare"
        )
        self.pair.setDirection(
            QBoxLayout.Direction.TopToBottom
            if self.width() < 820
            else QBoxLayout.Direction.LeftToRight
        )
        for key, control in self.actions.items():
            compact = narrow and (tiny or key not in ("use", "save"))
            control.setText("" if compact else "  " + control.accessibleName())
            control.setStyleSheet("padding:6px 9px;" if narrow else "")
        self.selection_changed()

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()

    def hideEvent(self, event):
        self.batch += 1
        self.pool.clear()
        self.grid.clear()
        self.entries = []
        self.thumbs.clear()
        self.unpin()
        self.select(None)
        super().hideEvent(event)
