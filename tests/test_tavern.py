import base64
import json
import struct
import unittest
import zlib
from unittest.mock import Mock

from PyQt6.QtGui import QImage, QColor

from nodeway.engine import execute
from nodeway.images import encode, save_images
from nodeway.model import ST_FIELDS, WorkflowError, blank, connect, validate
from nodeway.storage import read_json
from nodeway.tavern import card_data, load_card, read_card, write_card
from tests.helpers import append, isolated


def raw(image):
    return base64.b64decode(image.split(",")[1])


def chunk(name, data):
    value = name + b"\0" + base64.b64encode(json.dumps(data, ensure_ascii=False).encode())
    return (
        struct.pack(">I", len(value))
        + b"tEXt"
        + value
        + struct.pack(">I", zlib.crc32(b"tEXt" + value))
    )


def read_as_tavern(png):
    # Independent of NodeWay's reader: only uncompressed PNG tEXt is interoperable.
    offset = 8
    found = {}
    while offset < len(png):
        length, kind = struct.unpack_from(">I4s", png, offset)
        body = png[offset + 8 : offset + 8 + length]
        crc = struct.unpack_from(">I", png, offset + 8 + length)[0]
        if zlib.crc32(kind + body) != crc:
            raise ValueError("Bad CRC")
        if kind == b"tEXt":
            name, payload = body.split(b"\0", 1)
            if name in found:
                raise ValueError("Duplicate keyword")
            found[name] = json.loads(base64.b64decode(payload, validate=True))
        offset += length + 12
    return found


class TavernCards(unittest.TestCase):
    def setUp(self):
        self.store = isolated(self)
        self.doc = blank("Cast")
        self.photo = QImage(80, 105, QImage.Format.Format_ARGB32)
        self.photo.fill(QColor(101, 40, 54, 102))
        self.image = encode(self.photo)
        self.fields = {
            "name": "雪 ☕",
            "scenario": "A short walk.\n\nAn afternoon rest.",
            "first_mes": "Hi, {{user}}!",
            "system_prompt": "Respond as {{char}}.",
            "alternate_greetings": '["Hey!\\nHello!","Good day."]',
            "tags": "friend, journey",
            "character_version": "0.4",
            "nickname": "M",
            "group_only_greetings": "Hello everyone!",
            "character_book": '{"entries":[],"name":"book"}',
            "extensions": '{"custom":{"value":true}}',
        }
        self.writer = append(
            self.doc, "write_st_card", "write", stFields=self.fields, image=self.image
        )

    def run_graph(self, **kwargs):
        return execute(self.doc, root=self.store.root, **kwargs)

    def test_png_metadata_is_compatible_and_pixels_survive(self):
        append(self.doc, "text", "field", text="Wired name")
        append(self.doc, "image", "portrait", image=self.image)
        connect(self.doc, "portrait", "image", "write", "image")
        connect(self.doc, "field", "text", "write", "name")
        append(self.doc, "read_st_card", "read")
        append(self.doc, "display", "out")
        connect(self.doc, "write", "image", "read", "image")
        connect(self.doc, "read", "scenario", "out", "text")
        updated, out = self.run_graph()
        self.assertEqual(updated["nodes"][0]["stFields"], self.fields)
        self.assertEqual(out["out"]["text"], self.fields["scenario"])
        self.assertEqual(out["read"]["name"], "Wired name")
        self.assertEqual(set(out["read"]), {"image", *ST_FIELDS})
        folder = self.store.root / "images"
        path = folder / out["write"]["filename"]
        png = path.read_bytes()
        self.assertEqual(png, raw(out["write"]["image"]))
        photo = QImage(str(path))
        self.assertEqual(photo.size(), self.photo.size())
        self.assertEqual(photo.pixelColor(0, 0), self.photo.pixelColor(0, 0))
        meta = read_as_tavern(png)
        self.assertEqual(meta[b"chara"]["spec"], "chara_card_v2")
        self.assertEqual(meta[b"ccv3"]["spec"], "chara_card_v3")
        self.assertEqual(meta[b"ccv3"]["spec_version"], "3.0")
        for obj in meta.values():
            self.assertEqual(obj["name"], "Wired name")
            self.assertEqual(obj["data"]["personality"], "")
            self.assertEqual(obj["data"]["alternate_greetings"], ["Hey!\nHello!", "Good day."])
            self.assertEqual(obj["data"]["tags"], ["friend", "journey"])
            self.assertTrue(obj["data"]["extensions"]["custom"]["value"])
        loaded = load_card(path)
        self.assertEqual(loaded["stVersion"], "V3")
        self.assertEqual(loaded["image"], self.image)
        self.assertEqual(card_data(loaded["stFields"]), meta[b"ccv3"]["data"])
        copied = save_images(self.store.root, {"again": out["write"]["image"]})
        self.assertEqual((folder / copied["again"]).read_bytes(), png)

    def test_legacy_json_v2_v3_priority_and_bad_data(self):
        legacy = {"name": "old", "first_mes": "Hi"}
        v2 = {"spec": "chara_card_v2", "data": {"name": "two"}}
        v3 = {"spec": "chara_card_v3", "data": {"name": "three"}}
        base = raw(self.image)
        for version, obj in enumerate([legacy, v2, v3], 1):
            data = read_card(json.dumps(obj).encode())
            self.assertEqual(data["stVersion"], f"V{version}")
            self.assertEqual(data["image"], "")

        def photo(*chunks):
            return base[:-12] + b"".join(chunks) + base[-12:]

        for obj in (legacy, v2):
            self.assertEqual(
                read_card(photo(chunk(b"chara", obj)))["stFields"]["name"], obj.get("name", "two")
            )
        self.assertEqual(
            read_card(photo(chunk(b"chara", v2), chunk(b"ccv3", v3)))["stFields"]["name"], "three"
        )
        for broken in [
            b"not a card",
            b"{}",
            b'{"spec":"other"}',
            b'{"name":"\\ud800"}',
            base,
            base[:-1],
            photo(chunk(b"ccv3", v3))[:-3] + b"bad",
        ]:
            with self.assertRaises(WorkflowError):
                read_card(broken)

    def test_rewriting_removes_previous_card_and_vision_sends_only_pixels(self):
        old = write_card(self.writer, {})
        self.writer["image"] = old
        self.writer["stFields"] = {"name": "New"}
        append(self.doc, "llm", "vision")
        connect(self.doc, "write", "image", "vision", "image")
        mock = Mock(return_value={"reply": "ok", "thinking": ""})
        _, out = self.run_graph(request=mock)
        self.assertEqual(mock.call_args.args[1]["image"], self.image)
        meta = read_as_tavern(raw(out["write"]["image"]))
        self.assertEqual(meta[b"ccv3"]["data"]["name"], "New")
        self.assertEqual(meta[b"ccv3"]["data"]["scenario"], "")

    def test_local_reader_embeds_the_fields_without_paths(self):
        saved = read_card(raw(write_card(self.writer, {})))
        doc = blank()
        append(doc, "read_st_card", "in", **saved)
        append(doc, "display", "out")
        connect(doc, "in", "name", "out", "text")
        self.store.write(doc)
        loaded = read_json(self.store.library[doc["id"]][2])
        self.assertEqual(execute(loaded)[1]["out"]["text"], self.fields["name"])
        with self.assertRaises(WorkflowError):
            connect(doc, "in", "image", "out", "text")

    def test_no_files_on_failure_and_invalid_fields_rejected(self):
        append(self.doc, "read_st_card", "missing")
        with self.assertRaisesRegex(WorkflowError, "Read ST card"):
            self.run_graph()
        self.assertFalse(list((self.store.root / "images").iterdir()))
        with self.assertRaises(WorkflowError):
            write_card(self.writer, {"extensions": "[]"})
        with self.assertRaises(WorkflowError):
            write_card(self.writer, {"tags": "[42]"})
        with self.assertRaises(WorkflowError):
            write_card(self.writer, {"image": ""})
        for fields in [{"bad": True}, {"name": None}, [], {"name": "\0"}]:
            self.writer["stFields"] = fields
            with self.assertRaises(WorkflowError):
                validate(self.doc)
