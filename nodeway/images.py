"""Thread-safe image processing; QPixmaps belong only to the interface."""

from __future__ import annotations

import base64
import math
import struct
import zlib
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import QBuffer, QByteArray, QIODevice, QMimeData, QSaveFile, Qt
from PyQt6.QtGui import QImage, QImageReader

from .model import MAX_BYTES, RESIZE_DEFAULTS, WorkflowError, uid
from .storage import directory

MAX_PNG_BYTES = 8_999_970
FORMATS = {f"data:image/{fmt};base64": fmt for fmt in ("jpeg", "gif", "png", "webp")}
PNG = b"\x89PNG\r\n\x1a\n"
PREFIX = "data:image/png;base64,"


def png_chunks(raw: bytes):
    """Yield checked PNG records, including the framing needed for lossless edits."""
    if len(raw) > MAX_BYTES or not raw.startswith(PNG):
        raise WorkflowError("Choose a valid PNG of at most 16 MiB.")
    offset = len(PNG)
    seen_pixels = False
    for i in range(65536):
        if offset + 12 > len(raw):
            break
        length, kind = struct.unpack_from(">I4s", raw, offset)
        end = offset + 12 + length
        if end > len(raw) or (i == 0 and (kind != b"IHDR" or length != 13)):
            break
        expected = struct.unpack_from(">I", raw, end - 4)[0]
        if zlib.crc32(memoryview(raw)[offset + 4 : end - 4]) != expected:
            raise WorkflowError("PNG checksum mismatch. Choose an intact file.")
        yield kind, raw[offset:end]
        if kind == b"IDAT":
            seen_pixels = True
        if kind == b"IEND":
            if seen_pixels and not length:
                return
            break
        offset = end
    raise WorkflowError("The PNG is damaged or incomplete.")


def data_url(raw, fmt="png"):
    return f"data:image/{fmt};base64," + base64.b64encode(raw).decode("ascii")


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


def image_bytes(data: str) -> tuple[bytes, str]:
    try:
        header, encoded = data.split(",", 1)
        return base64.b64decode(encoded, validate=True), FORMATS[header]
    except (ValueError, TypeError, KeyError, AttributeError):
        raise WorkflowError("Invalid embedded image. Choose a new file.") from None


def _unpack(data: str) -> tuple[QImage, bytes, str]:
    raw, fmt = image_bytes(data)
    buffer = QBuffer()
    buffer.setData(raw)
    buffer.open(QIODevice.OpenModeFlag.ReadOnly)
    reader = QImageReader(buffer, fmt.encode("ascii"))
    reader.setAutoTransform(True)
    image = reader.read()
    if image.isNull():
        raise WorkflowError("Could not read the image. Choose another file.")
    return image, raw, fmt


def decode(data: str) -> QImage:
    return _unpack(data)[0]


def png_bytes(image: QImage) -> bytes:
    if image.isNull():
        raise WorkflowError("No readable image was found.")
    buf = QByteArray()
    stream = QBuffer(buf)
    if not stream.open(QIODevice.OpenModeFlag.WriteOnly) or not image.save(stream, "PNG"):
        raise WorkflowError("Could not encode a PNG image.")
    stream.close()
    return bytes(buf)


def encode(image: QImage) -> str:
    raw = png_bytes(image)
    if len(raw) > MAX_PNG_BYTES:
        raise WorkflowError("Image exceeds 9 MB as PNG. Enable Resize down or lower its target.")
    return data_url(raw)


def pixel_png(data: str) -> bytes:
    """Keep original PNG samples, palette and alpha. Other static formats become PNG."""
    image, raw, fmt = _unpack(data)
    if fmt != "png":
        raw = png_bytes(image)
    return PNG + b"".join(
        record
        for kind, record in png_chunks(raw)
        if kind in (b"IHDR", b"PLTE", b"tRNS", b"IDAT", b"IEND")
    )


def copy_pixels(clipboard, data):
    # Never use the scaled label pixmap, or pass through hidden source text.
    if data.startswith(PREFIX):
        raw = pixel_png(data)
        image = QImage.fromData(raw, "PNG")
    else:
        # Large JPEGs can exceed the embedded PNG budget at native resolution.
        # Copy only the pixel buffer, not the source's profiles or text records.
        source = decode(data).convertToFormat(QImage.Format.Format_RGBA8888)
        image = QImage(
            source.constBits(),
            source.width(),
            source.height(),
            source.bytesPerLine(),
            source.format(),
        ).copy()
        raw = png_bytes(image)
    mime = QMimeData()
    mime.setImageData(image)
    mime.setData("image/png", raw)
    clipboard.setMimeData(mime)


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
