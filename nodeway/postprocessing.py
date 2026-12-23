"""CPU-only image grading. Process QImages on workers, never QPixmaps or widgets."""

from __future__ import annotations

import logging

from PIL import Image, ImageChops, ImageEnhance, ImageFilter
from PyQt6.QtGui import QImage

from .images import decode, encode
from .model import WorkflowError

log = logging.getLogger(__name__)
MAX_PIXELS = 16_000_000


def _tonal_range(rgb, luminance, amount, dark=False):
    """Feather the selection around midgrey instead of clipping a hard range."""
    if not amount:
        return rgb

    def weight(x):
        t = max(0.0, ((255 - x if dark else x) - 90) / 165)
        return round(255 * abs(amount) * 0.68 * t * t * (3 - 2 * t))

    mask = luminance.point(weight)
    target = Image.new("RGB", rgb.size, "white" if amount > 0 else "black")
    return Image.composite(target, rgb, mask)


def _detail(rgb, strength, radius):
    """Single-exposure HDR look: compress the base and boost local detail."""
    lum = rgb.convert("L")
    base = lum.filter(ImageFilter.GaussianBlur(radius))
    local = ImageChops.subtract(lum, base, offset=128)
    detail = local.point(lambda x: 128 + (x - 128) * 0.68 * strength)
    compression = base.point(lambda x: 128 + (128 - x) * 0.48 * strength)
    offset = ImageChops.add(detail, compression, offset=-128)
    return ImageChops.add(rgb, offset.convert("RGB"), offset=-128)


def _glow(rgb, alpha, strength, radius):
    bright = rgb.convert("L").point(lambda x: max(0, x - 148) * 255 / 107 * strength)
    if alpha is not None:
        bright = ImageChops.multiply(bright, alpha)
    source = ImageChops.multiply(rgb, bright.convert("RGB"))
    halo = source.filter(ImageFilter.GaussianBlur(radius))
    return ImageChops.screen(rgb, halo)


def _grade(rgb, alpha, options):
    # Point transforms make 256-entry tables; the loops over pixels run in C.
    def gain(name):
        return options.get(name, 0) / 100.0

    brightness = gain("brightness")
    if brightness:
        target = Image.new("RGB", rgb.size, "white" if brightness > 0 else "black")
        rgb = Image.blend(rgb, target, abs(brightness))
    if gain("contrast"):
        rgb = ImageEnhance.Contrast(rgb).enhance(1.0 + gain("contrast"))
    if gain("shadows") or gain("highlights"):
        lum = rgb.convert("L")
        rgb = _tonal_range(rgb, lum, gain("shadows"), dark=True)
        rgb = _tonal_range(rgb, lum, gain("highlights"))
    if temp := gain("temperature"):
        red, green, blue = rgb.split()
        red = red.point(lambda x: x + temp * 0.68 * x * (1 - x / 255))
        blue = blue.point(lambda x: x - temp * 0.68 * x * (1 - x / 255))
        rgb = Image.merge("RGB", (red, green, blue))
    vibrance = gain("vibrance")
    hue = options.get("hue", 0)
    if hue or vibrance:
        h, s, v = rgb.convert("HSV").split()
        if hue:
            shift = round(hue * 255 / 360)
            h = h.point(lambda x: (x + shift) % 255)
        if vibrance:
            # Muted colors get a larger relative change. Neutrals stay neutral.
            s = s.point(lambda x: x + 1.6 * vibrance * x * (1 - x / 255))
        rgb = Image.merge("HSV", (h, s, v)).convert("RGB")
    if gain("saturation"):
        rgb = ImageEnhance.Color(rgb).enhance(1.0 + gain("saturation"))
    radius = max(1, min(rgb.size) / 45)
    if gain("hdr"):
        rgb = _detail(rgb, gain("hdr"), radius)
    if gain("bloom"):
        rgb = _glow(rgb, alpha, gain("bloom"), radius * 0.78)
    if gain("sharpness"):
        rgb = rgb.filter(ImageFilter.UnsharpMask(1.6, options["sharpness"] * 3, 2))
    return rgb


# Quarter-turns clockwise, as stored on the node. PIL names its transposes by
# the counter-clockwise angle, so 90° clockwise is ROTATE_270.
TURNS = {
    1: Image.Transpose.ROTATE_270,
    2: Image.Transpose.ROTATE_180,
    3: Image.Transpose.ROTATE_90,
}


def _orient(image, rotate, flip_h, flip_v):
    if flip_h:
        image = image.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    if flip_v:
        image = image.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    if rotate:
        image = image.transpose(TURNS[rotate])
    return image


def adjusted_image(
    image: QImage, options: dict, rotate: int = 0, flip_h: bool = False, flip_v: bool = False
) -> QImage:
    if image.isNull():
        raise WorkflowError("No readable image to adjust.")
    if not any(options.values()) and not rotate and not flip_h and not flip_v:
        return image
    width, height = image.width(), image.height()
    if width * height > MAX_PIXELS:
        raise WorkflowError("Postprocessing supports up to 16 MP. Resize the input down first.")
    try:
        # Straight RGBA, not premultiplied ARGB. Preserve the original alpha plane.
        rgba = image.convertToFormat(QImage.Format.Format_RGBA8888)
        if rgba.isNull():
            raise MemoryError
        raw = rgba.constBits().asstring(rgba.sizeInBytes())
        source = Image.frombytes("RGBA", (width, height), raw)
        del raw, rgba
        alpha = source.getchannel("A") if image.hasAlphaChannel() else None
        rgb = source.convert("RGB")
        del source
        rgb = _grade(rgb, alpha, options)
        # Orientation applies after grading, to the pixels and the alpha alike,
        # so a flipped or turned image keeps its transparency in place.
        rgb = _orient(rgb, rotate, flip_h, flip_v)
        if alpha is not None:
            alpha = _orient(alpha, rotate, flip_h, flip_v)
            rgb.putalpha(alpha)
            fmt = QImage.Format.Format_RGBA8888
        else:
            fmt = QImage.Format.Format_RGB888
        pixels = rgb.tobytes()
        result = QImage(pixels, rgb.width, rgb.height, rgb.width * len(rgb.getbands()), fmt).copy()
        if result.isNull():
            raise MemoryError
        return result
    except (MemoryError, OverflowError, ValueError, OSError) as exc:
        log.error("Postprocessing failed (%s) at %d × %d", type(exc).__name__, width, height)
        raise WorkflowError("Unable to adjust the image. Try a smaller input.") from None


def process_image(
    value: str, options: dict, rotate: int = 0, flip_h: bool = False, flip_v: bool = False
) -> str:
    original = decode(value)
    adjusted = adjusted_image(original, options, rotate, flip_h, flip_v)
    # A neutral grade with no orientation is a lossless bypass, including any
    # card or prompt metadata.
    if adjusted is original:
        return value
    log.info("Processed %d × %d image locally", adjusted.width(), adjusted.height())
    return encode(adjusted)
