"""Thread-safe image processing; QPixmaps belong only to the interface."""

from __future__ import annotations

import base64
import math
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import QBuffer, QByteArray, QIODevice, QSaveFile, Qt
from PyQt6.QtGui import QImage

from .model import RESIZE_DEFAULTS, WorkflowError, uid
from .storage import directory

MAX_PNG_BYTES = 8_999_970
FORMATS = {f"data:image/{fmt};base64": fmt for fmt in ("jpeg", "gif", "png", "webp")}


def scaled_size(width: int, height: int, node: dict) -> tuple[int, int]:
    """The chosen value is an upper bound. Never crop, pad, or upscale."""
    if min(width, height) < 1:
        raise WorkflowError("No readable image was found.")
    if not node.get("resize"):
        return width, height
    settings = {**RESIZE_DEFAULTS, **node}
    mode = settings["resizeMode"]
    if mode == "megapixels":
        budget = round(settings["resizeMP"] * 1_000_000)
        if width * height <= budget:
            return width, height
        scale = math.sqrt(budget / (width * height))
        w, h = max(1, round(width * scale)), max(1, round(height * scale))
        # Use whole pixels without going above the budget by rounding up both sides.
        if w * h > budget:
            if w >= h:
                w = budget // h
            else:
                h = budget // w
        return w, h
    side = (max if mode == "longest" else min)(width, height)
    scale = min(1.0, settings["resizePixels"] / side)
    return max(1, round(width * scale)), max(1, round(height * scale))


def fit_image(image: QImage, node: dict) -> QImage:
    w, h = scaled_size(image.width(), image.height(), node)
    if (w, h) == (image.width(), image.height()):
        return image
    # The two integer dimensions were calculated together above. Do not round twice.
    result = image.scaled(
        w, h, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation
    )
    if result.isNull():
        raise WorkflowError("Could not resize the image. Try a smaller file.")
    return result


def _unpack(data: str) -> tuple[QImage, bytes, str]:
    try:
        header, encoded = data.split(",", 1)
        raw = base64.b64decode(encoded, validate=True)
        fmt = FORMATS[header]
    except (ValueError, TypeError, KeyError, AttributeError):
        raise WorkflowError("Invalid embedded image. Choose a new file.") from None
    image = QImage.fromData(raw, fmt)
    if image.isNull():
        raise WorkflowError("Could not read the image. Choose another file.")
    return image, raw, fmt


def decode(data: str) -> QImage:
    return _unpack(data)[0]


def encode(image: QImage) -> str:
    if image.isNull():
        raise WorkflowError("No readable image was found.")
    buf = QByteArray()
    stream = QBuffer(buf)
    if not stream.open(QIODevice.OpenModeFlag.WriteOnly) or not image.save(stream, "PNG"):
        raise WorkflowError("Could not encode a PNG image.")
    stream.close()
    if len(buf) > MAX_PNG_BYTES:
        raise WorkflowError("Image exceeds 9 MB as PNG. Enable Resize down or lower its target.")
    return "data:image/png;base64," + bytes(buf.toBase64()).decode("ascii")


def input_value(node: dict) -> str:
    # Keep the source embedded in the graph; only the outgoing value changes.
    data = node.get("image", "")
    if not data or not node.get("resize"):
        return data
    original = decode(data)
    scaled = fit_image(original, node)
    return data if scaled is original else encode(scaled)


def save_images(root: Path, outputs: dict[str, str], *, cards=()) -> dict[str, str]:
    """Publish PNGs as a final step. Never derive paths from a node label."""
    saved = {}
    folder = directory(root, "images")
    try:
        for key, value in outputs.items():
            image, raw, fmt = _unpack(value)
            prefix = "ST-card" if key in cards else "NodeWay"
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            filename = f"{prefix}-{stamp}-{uid()[:10]}.png"
            dest = QSaveFile(str(folder / filename))
            if not dest.open(QIODevice.OpenModeFlag.WriteOnly):
                raise WorkflowError("Cannot write to images/. Check folder permissions.")
            # Preserve the exact validated PNG bytes. Re-encoding via Qt can silently
            # turn SillyTavern tEXt chunks into incompatible compressed metadata.
            written = dest.write(raw) == len(raw) if fmt == "png" else image.save(dest, "PNG")
            if not written or not dest.commit():
                dest.cancelWriting()
                raise WorkflowError("Could not save the PNG. Check available disk space.")
            saved[key] = filename
        return saved
    except Exception:
        for filename in saved.values():
            (folder / filename).unlink(missing_ok=True)
        raise
