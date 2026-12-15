"""SillyTavern character cards. Local data only; no scripts or external assets.

A PNG `chara`/`ccv3` value is base64(UTF-8 JSON) in an uncompressed tEXt
chunk. Qt can turn long text values into zTXt, so frame these chunks ourselves.
Never reuse a previous card's hidden metadata when writing a new character.
"""

from __future__ import annotations

import base64
import json
import logging
import struct
import zlib
from pathlib import Path

from .images import MAX_PNG_BYTES, decode, encode
from .model import MAX_BYTES, ST_FIELDS, WorkflowError

log = logging.getLogger(__name__)
PNG = b"\x89PNG\r\n\x1a\n"
PREFIX = "data:image/png;base64,"
JSON_LIMIT = 2 * 1024 * 1024
TEXT_LIMIT = (JSON_LIMIT + 2) // 3 * 4
ARRAYS = ("tags", "alternate_greetings", "group_only_greetings")
OBJECTS = ("extensions", "character_book")
V3_ONLY = ("nickname", "group_only_greetings")
LEGACY = ("name", "description", "personality", "scenario", "first_mes", "mes_example")
ALIASES = {
    "name": "char_name",
    "description": "char_persona",
    "scenario": "world_scenario",
    "first_mes": "char_greeting",
    "mes_example": "example_dialogue",
    "creator_notes": "creatorcomment",
}


def _constant(_):
    raise ValueError("Non-finite number")


def _json(value, message):
    try:
        obj = json.loads(value, parse_constant=_constant)
        # Also reject invalid escaped Unicode, non-finite floats and deep nesting.
        _dump(obj)
        return obj
    except (ValueError, TypeError, OverflowError, RecursionError):
        raise WorkflowError(message) from None


def _dump(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()


def _read_list(key, text):
    # A greeting may begin with a stage direction such as [waves].
    if text.lstrip().startswith("[") and text.rstrip().endswith("]"):
        array = _json(text, f"Use a JSON array of strings for {ST_FIELDS[key]}.")
        if not isinstance(array, list) or not all(isinstance(x, str) for x in array):
            raise WorkflowError(f"{ST_FIELDS[key]} must be a list of strings.")
        return array
    if key == "tags":
        return [v.strip() for v in text.replace("\n", ",").split(",") if v.strip()]
    return [v for v in text.splitlines() if v.strip()]


def _list_text(key, values):
    if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
        raise WorkflowError(f"The card contains invalid {ST_FIELDS[key]}.")
    text = (", " if key == "tags" else "\n").join(values)
    # Preserve literal commas, multiline greetings and whitespace on a round trip.
    if text.lstrip().startswith("[") or _read_list(key, text) != values:
        return _dump(values).decode()
    return text


def card_data(fields: dict[str, str]) -> dict:
    """Convert editable text (or connected text) to the CCv3 data object."""
    data = {}
    for key, title in ST_FIELDS.items():
        value = fields.get(key, "")
        if not isinstance(value, str) or len(value) > 2_000_000 or "\0" in value:
            raise WorkflowError(f"Check {title} and its length.")
        if key in ARRAYS:
            data[key] = _read_list(key, value)
        elif key in OBJECTS:
            if not value.strip() and key == "character_book":
                continue
            obj = _json(value if value.strip() else "{}", f"Enter a JSON object for {title}.")
            if not isinstance(obj, dict):
                raise WorkflowError(f"Enter a JSON object for {title}.")
            if key == "character_book" and not isinstance(obj.get("entries"), list):
                raise WorkflowError("Character book needs a JSON object with an entries array.")
            data[key] = obj
        else:
            data[key] = value
    return data


def _unpack_json(raw: bytes) -> tuple[dict, str]:
    if len(raw) > JSON_LIMIT:
        raise WorkflowError("Card definitions exceed 2 MiB.")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeError:
        raise WorkflowError("Expected UTF-8 character card data.") from None
    obj = _json(text, "The card does not contain valid JSON.")
    if not isinstance(obj, dict):
        raise WorkflowError("Expected a character card object.")
    spec = obj.get("spec")
    if spec not in (None, "chara_card_v2", "chara_card_v3"):
        raise WorkflowError("Unknown character card version. Use V1, V2 or V3.")
    if spec or isinstance(obj.get("data"), dict):
        data = obj.get("data")
        version = "V3" if spec == "chara_card_v3" else "V2"
    else:
        data, version = obj, "V1"
    if not isinstance(data, dict) or not set(data).intersection((*LEGACY, *ALIASES.values())):
        raise WorkflowError("No character definitions found. Choose a character PNG or JSON.")
    fields = {}
    for key, title in ST_FIELDS.items():
        value = data.get(key, data.get(ALIASES.get(key), obj.get(key)))
        if value is None:
            value = ""
        if key in ARRAYS and isinstance(value, list):
            value = _list_text(key, value)
        if key in OBJECTS and isinstance(value, dict):
            value = _dump(value).decode() if value or key == "character_book" else ""
        if not isinstance(value, str) or len(value) > 2_000_000 or "\0" in value:
            raise WorkflowError(f"Invalid {title} in character card.")
        fields[key] = value
    return fields, version


def _text_chunk(data: bytes) -> bytes:
    return (
        struct.pack(">I", len(data))
        + b"tEXt"
        + data
        + struct.pack(">I", zlib.crc32(b"tEXt" + data))
    )


def _split_png(raw: bytes) -> tuple[bytes, dict]:
    """Extract only the two recognized keys. Never inflate arbitrary metadata."""
    if len(raw) > MAX_BYTES or not raw.startswith(PNG):
        raise WorkflowError("Choose a valid card PNG of at most 16 MiB.")
    clean, records = bytearray(PNG), {}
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
        if kind == b"tEXt":
            key, _, payload = raw[offset + 8 : end - 4].partition(b"\0")
            key = key.lower()
            if key in (b"chara", b"ccv3"):
                records.setdefault(key, payload)
        elif kind not in (b"iTXt", b"zTXt", b"eXIf", b"tIME"):
            clean.extend(raw[offset:end])
        if kind == b"IDAT":
            seen_pixels = True
        if kind == b"IEND":
            if seen_pixels and not length:
                return bytes(clean), records
            break
        offset = end
    raise WorkflowError("The PNG is damaged or incomplete.")


def _read_record(encoded: bytes) -> tuple[dict, str]:
    if len(encoded) > TEXT_LIMIT + 1024:
        raise WorkflowError("Card definitions exceed 2 MiB.")
    try:
        data = base64.b64decode(b"".join(encoded.split()), validate=True)
    except ValueError:
        raise WorkflowError("Invalid base64 character data.") from None
    return _unpack_json(data)


def _png_url(raw: bytes) -> str:
    return PREFIX + base64.b64encode(raw).decode("ascii")


def _png_bytes(image: str) -> bytes:
    if not image.startswith(PREFIX):
        raise WorkflowError("Connect a PNG containing SillyTavern metadata.")
    try:
        return base64.b64decode(image[len(PREFIX) :], validate=True)
    except ValueError:
        raise WorkflowError("Invalid PNG image data.") from None


def read_card(raw: bytes) -> dict:
    """Load a portable copy, never a path. The avatar has no card text attached."""
    avatar = ""
    if raw.startswith(PNG):
        pixels, records = _split_png(raw)
        if len(pixels) > MAX_PNG_BYTES:
            raise WorkflowError("Avatar exceeds 9 MB. Use a smaller card image.")
        if not records:
            raise WorkflowError("No SillyTavern metadata found. Use the original card PNG or JSON.")
        for key in (b"ccv3", b"chara"):
            if key not in records:
                continue
            try:
                fields, version = _read_record(records[key])
                break
            except WorkflowError:
                if key != b"ccv3" or b"chara" not in records:
                    raise
                log.warning("Invalid ccv3 record; trying the chara fallback")
        avatar = _png_url(pixels)
        decode(avatar)
    else:
        fields, version = _unpack_json(raw)
    return {"image": avatar, "stFields": fields, "stVersion": version}


def load_card(path: Path) -> dict:
    with path.open("rb") as src:
        raw = src.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise WorkflowError("Card file exceeds 16 MiB.")
    return read_card(raw)


def read_outputs(node: dict, inputs: dict) -> dict:
    source = read_card(_png_bytes(inputs["image"])) if "image" in inputs else node
    if not source.get("stFields"):
        raise WorkflowError("Load a SillyTavern PNG or JSON card first.")
    return {
        "image": source.get("image", ""),
        **{field: source["stFields"].get(field, "") for field in ST_FIELDS},
    }


def _record(data, version):
    obj = {
        **{k: data[k] for k in LEGACY},
        "spec": f"chara_card_v{version}",
        "spec_version": f"{version}.0",
        "data": data,
    }
    try:
        raw = _dump(obj)
    except (ValueError, OverflowError, RecursionError):
        raise WorkflowError("Invalid character metadata. Check the text fields.") from None
    if len(raw) > JSON_LIMIT:
        raise WorkflowError("Encoded card definitions exceed 2 MiB. Shorten the fields.")
    key = b"chara" if version == 2 else b"ccv3"
    return _text_chunk(key + b"\0" + base64.b64encode(raw))


def write_card(node: dict, inputs: dict) -> str:
    """Return a PNG data URL. The engine commits this only after the whole run."""
    image = inputs.get("image", node.get("image"))
    if not image:
        raise WorkflowError("Choose a portrait or connect a nonempty image output.")
    data = card_data({**node["stFields"], **inputs})
    v2 = {k: v for k, v in data.items() if k not in V3_ONLY}
    records = _record(v2, 2) + _record(data, 3)
    if not image.startswith(PREFIX):
        image = encode(decode(image))
    pixels, _ = _split_png(_png_bytes(image))
    if len(pixels) > MAX_PNG_BYTES:
        raise WorkflowError("The portrait exceeds 9 MB. Use a smaller image.")
    decode(_png_url(pixels))
    return _png_url(pixels[:-12] + records + pixels[-12:])


def vision_pixels(image: str) -> str:
    """An image connection to a hosted LLM is not consent to send hidden text."""
    if not image.startswith(PREFIX):
        return image
    raw = _png_bytes(image)
    if not any(kind in raw for kind in (b"tEXt", b"zTXt", b"iTXt", b"eXIf")):
        return image
    pixels, _ = _split_png(raw)
    return _png_url(pixels)
