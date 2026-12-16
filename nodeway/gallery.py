"""A bounded session gallery alongside the actual PNGs in the portable images folder."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from pathlib import Path

from PyQt6.QtCore import QObject, QRunnable, Qt, pyqtSignal
from PyQt6.QtGui import QImage

from .images import data_url, decode
from .model import MAX_BYTES, WorkflowError, uid
from .storage import directory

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

    def saved(self, value, filename, key=None):
        match = next(
            (p for p in self.temporary if p.value == value and (key is None or p.key == key)), None
        )
        if match:
            self.temporary.remove(match)
            self.labels[filename] = match.title
        self.changed.emit()

    def discard(self, key=None):
        if key is None:
            self.temporary.clear()
        else:
            self.temporary[:] = [p for p in self.temporary if p.key != key]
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
            latest = sorted(saved, key=lambda item: -item.stamp)[:SAVED_COUNT]
            self.labels = {item.key: item.title for item in latest if item.key in self.labels}
            items.extend(latest)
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
                280,
                200,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            self.bus.loaded.emit(self.batch, self.row, scaled)
        except (OSError, WorkflowError, RuntimeError):
            log.warning("Gallery could not load thumbnail")
