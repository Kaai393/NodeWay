"""Plain image metadata only. Never load a graph or follow paths found in an image."""

from __future__ import annotations

import json
import re
import struct
import zlib
from io import BytesIO

from PIL import ExifTags, Image

from .images import MAX_PNG_BYTES, data_url, image_bytes, pixel_png
from .model import WorkflowError

TEXT_LIMIT = 2_000_000


def strip_metadata(value: str) -> str:
    raw = pixel_png(value)
    if len(raw) > MAX_PNG_BYTES:
        raise WorkflowError("Clean PNG exceeds 9 MB. Resize the input first.")
    return data_url(raw)


def write_parameters(value, payload, generation):
    """Embed an Automatic1111 parameters record, never a provider response or key."""
    raw = pixel_png(value)
    width, height = struct.unpack_from(">II", raw, 16)
    positive, _, negative = payload["prompt"].partition("###")
    settings = payload["params"]
    seed = generation.get("seed", settings.get("seed", "unknown"))
    model = generation.get("model") or payload["models"][0]
    text = (
        f"{positive}\nNegative prompt: {negative}\nSteps: {settings['steps']}, "
        f"Sampler: {settings['sampler_name']}, Schedule type: {settings['scheduler']}, "
        f"CFG scale: {settings['cfg_scale']:g}, Seed: {seed}, Size: {width}x{height}, Model: {model}"
    )
    if settings.get("loras"):
        text += ", LoRA: " + json.dumps(settings["loras"], ensure_ascii=False)
    if "\0" in text or len(text) > TEXT_LIMIT:
        raise WorkflowError("Generation metadata is too long or contains a NUL character.")
    try:
        record = b"tEXtparameters\0" + text.encode("latin-1")
    except UnicodeEncodeError:
        record = b"iTXtparameters\0\0\0\0\0" + text.encode("utf-8")
    chunk = struct.pack(">I", len(record) - 4) + record + struct.pack(">I", zlib.crc32(record))
    if len(raw) + len(chunk) > MAX_PNG_BYTES:
        raise WorkflowError("PNG with metadata exceeds 9 MB. Choose a smaller size.")
    # Immediately after IHDR, so even readers that stop at IDAT find the text.
    return data_url(raw[:33] + chunk + raw[33:])


def _comment(value):
    if not isinstance(value, bytes):
        return str(value)
    if value.startswith(b"UNICODE\0"):
        raw = value[8:]
        encoding = "utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-16-be"
        return raw.decode(encoding, "replace").rstrip("\0")
    return value.removeprefix(b"ASCII\0\0\0").decode("utf-8", "replace").rstrip("\0")


def _fields(raw):
    fields = {}
    size = 0

    def add(name, value):
        nonlocal size
        size += len(name) + len(value) + 4
        if size > TEXT_LIMIT:
            raise WorkflowError("Image metadata exceeds two million characters.")
        fields[name] = value.replace("\0", "").replace("\r\n", "\n")

    try:
        with Image.open(BytesIO(raw), formats=("PNG", "WEBP", "JPEG", "GIF")) as image:
            if image.width * image.height > 40_000_000:
                raise WorkflowError("Image is too large for metadata inspection.")
            # Pillow also finds compressed and international PNG text after IDAT.
            for name, value in getattr(image, "text", {}).items():
                add(name, value)
            for name in ("comment", "xmp"):
                if name in image.info:
                    add(name, _comment(image.info[name]))
            exif = image.getexif()
            tags = dict(exif)
            if 0x8769 in exif:
                tags.update(exif.get_ifd(0x8769))
            for tag, value in tags.items():
                name = ExifTags.TAGS.get(tag, f"EXIF {tag}")
                if isinstance(value, bytes) and name != "UserComment":
                    value = f"[{len(value)} bytes]"
                add(name, _comment(value))
            if image.info.get("icc_profile"):
                add("ICC profile", f"[{len(image.info['icc_profile'])} bytes]")
    except WorkflowError:
        raise
    except (
        OSError,
        ValueError,
        TypeError,
        SyntaxError,
        KeyError,
        IndexError,
        OverflowError,
        Image.DecompressionBombError,
        struct.error,
        zlib.error,
    ):
        raise WorkflowError(
            "Could not inspect this image. Check the file and metadata size."
        ) from None
    return fields


def _parameters(text):
    body = re.split(r"(?im)^\s*Steps:\s*\d+\s*(?:,|$)", text, maxsplit=1)[0]
    pair = re.split(r"(?im)^Negative prompt:[ \t]*", body, maxsplit=1)
    return pair[0].strip(), pair[1].strip() if len(pair) == 2 else ""


def _workflow_nodes(obj):
    """Translate common UI workflow links to the same shape as Comfy API prompt links."""
    sources = {
        str(edge[0]): edge[1]
        for edge in obj.get("links", [])
        if isinstance(edge, list) and len(edge) >= 2
    }
    nodes = {}
    for node in obj["nodes"]:
        if not isinstance(node, dict):
            continue
        inputs = {}
        for field in node.get("inputs", []):
            if isinstance(field, dict) and str(field.get("link")) in sources:
                inputs[field.get("name")] = [sources[str(field["link"])], 0]
        values = node.get("widgets_values")
        if isinstance(values, list) and values and isinstance(values[0], str):
            inputs.setdefault("text", values[0])
        nodes[str(node.get("id"))] = {"inputs": inputs}
    return nodes


def _comfy(text):
    try:
        obj = json.loads(text)
        if not isinstance(obj, dict):
            return "", ""
        if isinstance(obj.get("nodes"), list):
            obj = _workflow_nodes(obj)
        if isinstance(obj.get("prompt"), dict):
            obj = obj["prompt"]
        nodes = {
            k: v["inputs"]
            for k, v in obj.items()
            if isinstance(v, dict) and isinstance(v.get("inputs"), dict)
        }

        def trace(source):
            # Bounded traversal through e.g. ConditioningCombine and primitive text nodes.
            seen, todo, parts = set(), [source], []
            while todo and len(seen) < 256:
                item = todo.pop()
                if isinstance(item, str):
                    if item and item not in parts:
                        parts.append(item)
                elif isinstance(item, list) and item and str(item[0]) not in seen:
                    key = str(item[0])
                    seen.add(key)
                    fields = nodes.get(key, {})
                    names = (
                        "text",
                        "text_g",
                        "text_l",
                        "string",
                        "value",
                        "prompt",
                        "conditioning",
                        "conditioning_1",
                        "conditioning_2",
                    )
                    todo.extend(fields[n] for n in reversed(names) if n in fields)
            return "\n".join(parts)

        for inputs in [*reversed(nodes.values()), obj]:
            if "positive" in inputs or "negative" in inputs:
                positive, negative = trace(inputs.get("positive")), trace(inputs.get("negative"))
                if positive or negative:
                    return positive, negative
        return trace(obj.get("prompt")), trace(obj.get("negative_prompt"))
    except (ValueError, RecursionError, TypeError, KeyError):
        return "", ""


def read_metadata(value: str) -> dict[str, str]:
    fields = _fields(image_bytes(value)[0])
    lower = {key.casefold(): text for key, text in fields.items()}
    positive = negative = ""
    for key in ("parameters", "usercomment", "comment", "imagedescription"):
        text = lower.get(key, "")
        if text and (key == "parameters" or "Steps:" in text or "Negative prompt:" in text):
            positive, negative = _parameters(text)
            break
    if not (positive or negative):
        for key in ("prompt", "workflow"):
            text = lower.get(key, "")
            if text.lstrip().startswith("{"):
                positive, negative = _comfy(text)
                if positive or negative:
                    break
            elif key == "prompt" and text:
                positive = text
                break
    negative = negative or lower.get("negative prompt") or lower.get("negative_prompt", "")
    output = {
        "prompt": positive,
        "negative": negative,
        "metadata": "\n\n".join(f"{k}:\n{v}" for k, v in fields.items()),
    }
    try:
        for text in output.values():
            text.encode("utf-8")
            if "\0" in text or len(text) > TEXT_LIMIT:
                raise WorkflowError("Invalid image metadata text or length.")
    except UnicodeError:
        raise WorkflowError("Image metadata contains invalid Unicode.") from None
    return output
