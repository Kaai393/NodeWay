"""NodeWay 1.22: Format JSON, Repeat Text, stop sequences, orientation, chat export."""

import json
import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtGui import QImage

from nodeway.engine import execute, payload
from nodeway.model import TEXT_TOOLS, TITLES, WorkflowError, blank, make_node, validate
from nodeway.postprocessing import adjusted_image
from nodeway.radial import GROUPS
from nodeway.storage import save_chat_export
from nodeway.textops import format_json, pad_lines, repeat_text
from tests.helpers import isolated


def append(doc, kind, key, x=0, y=0, **fields):
    node = {**make_node(kind, x, y), "id": key, **fields}
    doc["nodes"].append(node)
    return node


def link(doc, source, port, target, name):
    doc["links"].append({"from": source, "port": port, "to": target, "input": name})


class JsonTests(unittest.TestCase):
    def test_styles_and_counts(self):
        node = make_node("jsonfmt", 0, 0)
        pretty = format_json('{"b":1,"a":{"d":true,"c":null}}', node)
        self.assertEqual(
            pretty["text"],
            '{\n  "b": 1,\n  "a": {\n    "d": true,\n    "c": null\n  }\n}',
        )
        self.assertEqual(pretty["count"], "2")
        node["jsonIndent"] = 4
        self.assertEqual(format_json("[1,2]", node)["text"], "[\n    1,\n    2\n]")
        node["jsonIndent"] = 0
        self.assertEqual(format_json('{"b":1,"a":2}', node)["text"], '{"b":1,"a":2}')
        node["sortKeys"] = True
        self.assertEqual(format_json('{"b":1,"a":2}', node)["text"], '{"a":2,"b":1}')
        # Arrays count items, scalars count once.
        self.assertEqual(format_json("[3,4,5]", node)["count"], "3")
        self.assertEqual(format_json("42", node)["count"], "1")
        self.assertEqual(format_json('"text"', node)["count"], "1")

    def test_positions_unicode_and_values_survive(self):
        node = make_node("jsonfmt", 0, 0)
        with self.assertRaisesRegex(WorkflowError, "line 2, column 8"):
            format_json('{\n  "a": }\n', node)
        with self.assertRaisesRegex(WorkflowError, "line 1"):
            format_json("{oops", node)
        with self.assertRaisesRegex(WorkflowError, "Connect JSON"):
            format_json("   ", node)
        out = format_json('{"é":"ü"}', node)
        self.assertEqual(out["text"], '{\n  "é": "ü"\n}')
        # Every value survives the round trip; only spellings may tidy up.
        value = json.loads('{"n": 1.50, "big": 1e3}')
        round_trip = json.loads(format_json(json.dumps(value), node)["text"])
        self.assertEqual(round_trip, {"n": 1.5, "big": 1000.0})

    def test_oversized_result_stops(self):
        node = make_node("jsonfmt", 0, 0)
        node["jsonIndent"] = 4
        with self.assertRaisesRegex(WorkflowError, "text limit"):
            format_json(json.dumps({"k": "x" * 2_100_000}), node)

    def test_non_json_constants_and_endless_numbers_stop(self):
        node = make_node("jsonfmt", 0, 0)
        # NaN and Infinity are JavaScript spellings, not JSON; the node claims
        # to validate, so it refuses them like any other syntax mistake.
        for bad in ("[1, NaN]", "-Infinity", '{"a": Infinity}'):
            with self.subTest(bad=bad):
                with self.assertRaisesRegex(WorkflowError, "not part of JSON"):
                    format_json(bad, node)
        # A number that can only be stored as an infinity is refused too.
        with self.assertRaisesRegex(WorkflowError, "too large for JSON"):
            format_json("[1e999]", node)
        # Ordinary numbers, including huge integers, keep working.
        self.assertEqual(format_json("[1.5, -2.5e10]", node)["text"], "[\n  1.5,\n  -25000000000.0\n]")
        big = format_json(json.dumps([10**400]), node)
        self.assertEqual(json.loads(big["text"]), [10**400])

    def test_engine_wiring_and_validation(self):
        store = isolated(self)
        doc = blank()
        append(doc, "text", "source", text='{"a":2,"b":1}')
        append(doc, "jsonfmt", "tidy", jsonIndent=0)
        append(doc, "display", "show")
        link(doc, "source", "text", "tidy", "text")
        link(doc, "tidy", "text", "show", "text")
        validate(doc)
        _, results = execute(doc, root=store.root)
        self.assertEqual(results["tidy"]["text"], '{"a":2,"b":1}')
        self.assertEqual(results["show"]["text"], '{"a":2,"b":1}')
        for bad in ({"jsonIndent": 1}, {"jsonIndent": None}, {"sortKeys": 1}):
            with self.subTest(bad=bad):
                other = blank()
                append(other, "jsonfmt", "n", **bad)
                with self.assertRaises(WorkflowError):
                    validate(other)

    def test_repeat_operation(self):
        node = make_node("repeat", 0, 0)
        self.assertEqual(repeat_text("ab", node), {"text": "ab\nab", "count": "2"})
        node["times"] = 1
        self.assertEqual(repeat_text("ab", node), {"text": "ab", "count": "1"})
        node["times"] = 3
        node["separator"] = ", "
        self.assertEqual(repeat_text("x", node), {"text": "x, x, x", "count": "3"})
        node["separator"] = ""
        self.assertEqual(repeat_text("x", node), {"text": "xxx", "count": "3"})
        with self.assertRaisesRegex(WorkflowError, "Connect text"):
            repeat_text("", node)
        node["times"] = 400
        node["separator"] = ""
        with self.assertRaisesRegex(WorkflowError, "text limit"):
            repeat_text("y" * 6000, node)

    def test_repeat_engine_wiring(self):
        store = isolated(self)
        doc = blank()
        append(doc, "text", "source", text="scene")
        append(doc, "repeat", "again", times=4, separator=" | ")
        append(doc, "repeat", "once", times=1)
        link(doc, "source", "text", "again", "text")
        link(doc, "source", "text", "once", "text")
        validate(doc)
        _, results = execute(doc, root=store.root)
        self.assertEqual(results["again"]["text"], "scene | scene | scene | scene")
        self.assertEqual(results["again"]["count"], "4")
        self.assertEqual(results["once"]["text"], "scene")


class StopTests(unittest.TestCase):
    def setUp(self):
        self.store = isolated(self)

    def chat_doc(self, **fields):
        fields.setdefault("stop", ["END", "STOP"])
        doc = blank()
        append(doc, "text", "system", text="Be brief.")
        append(doc, "text", "ask", text="Hello")
        append(doc, "llm", "model", **fields)
        append(doc, "return", "reply")
        link(doc, "system", "text", "model", "system")
        link(doc, "ask", "text", "model", "user")
        link(doc, "model", "reply", "reply", "text")
        return doc

    def test_payload_carries_stop(self):
        node = make_node("llm", 0, 0)
        node["stop"] = ["END", "\n\n"]
        self.assertEqual(payload(node, {"user": "hi"})["stop"], ["END", "\n\n"])
        other = make_node("llm", 0, 0)
        self.assertNotIn("stop", payload(other, {"user": "hi"}))
        empty = make_node("llm", 0, 0)
        empty["stop"] = []
        self.assertNotIn("stop", payload(empty, {"user": "hi"}))
        # A wired prefill does not displace the stop list.
        wired = make_node("llm", 0, 0)
        wired["stop"] = ["END"]
        wired["prefill"] = "Once upon"
        self.assertEqual(payload(wired, {"user": "hi"})["stop"], ["END"])

    def test_validation_bounds(self):
        for bad in (
            {"stop": ["a"] * 5},
            {"stop": [""]},
            {"stop": [123]},
            {"stop": "END"},
            {"stop": ["x" * 1025]},
        ):
            with self.subTest(bad=bad):
                doc = self.chat_doc(**bad)
                with self.assertRaises(WorkflowError):
                    validate(doc)
        validate(self.chat_doc(stop=["a" * 1024, "END"]))

    def test_request_seed_reaches_the_payload_and_stays_on_llm(self):
        node = make_node("llm", 0, 0)
        self.assertNotIn("seed", payload(node, {"user": "hi"}))
        node["requestSeed"] = 1234
        self.assertEqual(payload(node, {"user": "hi"})["seed"], 1234)
        # A negative seed is a valid signed 64-bit value.
        validate(self.chat_doc(requestSeed=-(2**63)))
        for bad in ({"requestSeed": 2**63}, {"requestSeed": "7"}, {"requestSeed": 1.5}):
            with self.subTest(bad=bad):
                with self.assertRaises(WorkflowError):
                    validate(self.chat_doc(**bad))
        # The seed is an LLM Request field; Text Completion keeps its own.
        other = blank()
        append(other, "text_completion", "raw", requestSeed=1)
        with self.assertRaises(WorkflowError):
            validate(other)
        with self.assertRaises(WorkflowError):
            validate(self.chat_doc(requestSeed=1, completionSeed=1))

    def test_completion_fields_stay_on_text_completion(self):
        with self.assertRaises(WorkflowError):  # suffix is a completion-only field
            validate(self.chat_doc(suffix="tail"))
        with self.assertRaises(WorkflowError):  # so is echo
            validate(self.chat_doc(stop=["END"], echo=True))
        validate(self.chat_doc(stop=["END"]))

    def test_execute_sends_stop_to_the_request(self):
        doc = self.chat_doc()
        validate(doc)
        seen = {}

        def request(node, inputs, _):
            seen.update(payload(node, inputs))
            return {"reply": "done", "thinking": ""}

        _, results = execute(doc, request=request, root=self.store.root)
        self.assertEqual(results["reply"]["text"], "done")
        self.assertEqual(seen["stop"], ["END", "STOP"])


def sample_image(width=6, height=4, alpha=False):
    fmt = (
        QImage.Format.Format_RGBA8888
        if alpha
        else QImage.Format.Format_RGB888
    )
    image = QImage(width, height, fmt)
    image.fill(0)
    for x in range(width):
        for y in range(height):
            opaque = 0xFF000000 | (x * 40 << 16) | (y * 60 << 8) | 255
            if alpha:
                # Columns 3-5 are transparent; the rest stay opaque.
                image.setPixel(x, y, opaque if x < 3 else 0)
            else:
                image.setPixel(x, y, opaque)
    return image


class OrientationTests(unittest.TestCase):
    def setUp(self):
        self.store = isolated(self)
        self.image = sample_image()
        self.value = None  # encoded lazily, after Qt is up

    def data_url(self, image=None):
        from nodeway.images import encode

        return encode(image if image is not None else self.image)

    def test_quarter_turns_change_dimensions(self):
        straight = adjusted_image(self.image, {})
        turned = adjusted_image(self.image, {}, 1, False, False)
        self.assertEqual((straight.width(), straight.height()), (6, 4))
        self.assertEqual((turned.width(), turned.height()), (4, 6))
        # 180° keeps the dimensions and reverses the pixel order.
        half = adjusted_image(self.image, {}, 2, False, False)
        self.assertEqual((half.width(), half.height()), (6, 4))
        self.assertEqual(half.pixel(5, 3), straight.pixel(0, 0))
        self.assertNotEqual(half.pixel(0, 0), straight.pixel(0, 0))
        # Four quarter-turns come home.
        rolling = self.image
        for _ in range(4):
            rolling = adjusted_image(rolling, {}, 1)
        self.assertEqual(rolling.pixel(0, 0), straight.pixel(0, 0))
        self.assertEqual((rolling.width(), rolling.height()), (6, 4))

    def test_flips_and_alpha(self):
        straight = adjusted_image(self.image, {})
        mirrored = adjusted_image(self.image, {}, 0, True, False)
        self.assertEqual(mirrored.pixel(0, 0), straight.pixel(5, 0))
        vertical = adjusted_image(self.image, {}, 0, False, True)
        self.assertEqual(vertical.pixel(0, 0), straight.pixel(0, 3))
        # The alpha plane follows every turn and flip. A 90° clockwise turn
        # moves the transparent columns of the source to the bottom rows.
        alpha_image = sample_image(alpha=True)
        self.assertEqual(alpha_image.pixelColor(0, 0).alpha(), 255)
        turned = adjusted_image(alpha_image, {}, 1, False, False)
        self.assertTrue(turned.hasAlphaChannel())
        self.assertEqual(turned.pixelColor(0, 0).alpha(), 255)
        self.assertEqual(turned.pixelColor(0, 3).alpha(), 0)
        flipped = adjusted_image(alpha_image, {}, 0, True, False)
        self.assertEqual(flipped.pixelColor(0, 0).alpha(), 0)
        self.assertEqual(flipped.pixelColor(5, 0).alpha(), 255)

    def test_orientation_only_still_processes(self):
        # A neutral grade with a turn is no longer a lossless bypass.
        node_image = adjusted_image(self.image, {}, 1, False, False)
        self.assertEqual((node_image.width(), node_image.height()), (4, 6))

    def test_engine_and_validation(self):
        doc = blank()
        append(doc, "image", "source", image=self.data_url())
        append(doc, "postprocessing", "grade", rotate=1, flipH=True)
        link(doc, "source", "image", "grade", "image")
        validate(doc)
        _, results = execute(doc, root=self.store.root)
        from nodeway.images import decode

        turned = decode(results["grade"]["image"])
        self.assertEqual((turned.width(), turned.height()), (4, 6))
        for bad in (
            {"rotate": 4},
            {"rotate": -1},
            {"rotate": 1.5},
            {"flipH": "yes"},
            {"flipV": 1},
        ):
            with self.subTest(bad=bad):
                other = blank()
                append(other, "postprocessing", "n", **bad)
                with self.assertRaises(WorkflowError):
                    validate(other)
        for kind, leak in (
            ("display_image", {"rotate": 1}),
            ("save_image", {"flipH": True}),
            ("strip_metadata", {"flipV": True}),
            ("image", {"rotate": 2}),
        ):
            with self.subTest(kind=kind, leak=leak):
                other = blank()
                append(other, kind, "n", **leak)
                with self.assertRaises(WorkflowError):
                    validate(other)


class PadTests(unittest.TestCase):
    def test_alignment_fill_and_counts(self):
        node = make_node("pad", 0, 0)
        node["padWidth"] = 8
        out = pad_lines("ab\nabcdef\n\nabc", node)
        self.assertEqual(out["text"], "ab      \nabcdef  \n\nabc     ")
        self.assertEqual(out["count"], "3")  # the blank line never gains trailing spaces
        node["padAlign"] = "start"
        out = pad_lines("ab\ntoolongline", node)
        self.assertEqual(out["text"], "      ab\ntoolongline")
        self.assertEqual(out["count"], "1")
        node["padChar"] = "."
        self.assertEqual(pad_lines("ab", node)["text"], "......ab")
        # Center splits the fill around the text; an odd gap puts the extra
        # character on the right, so columns still line up on the left edge.
        node["padAlign"] = "center"
        self.assertEqual(pad_lines("ab", node)["text"], "...ab...")
        self.assertEqual(pad_lines("abcd", {**node, "padWidth": 9})["text"], "..abcd...")
        # Width 1 widens nothing; a fill that is not one character stops the run.
        node["padWidth"] = 1
        self.assertEqual(pad_lines("a\nbb\n", node)["text"], "a\nbb\n")
        self.assertEqual(pad_lines("a\nbb\n", node)["count"], "0")
        with self.assertRaisesRegex(WorkflowError, "exactly one"):
            pad_lines("a", {**node, "padChar": "ab"})
        with self.assertRaisesRegex(WorkflowError, "exactly one"):
            pad_lines("a", {**node, "padChar": ""})

    def test_engine_wiring_and_validation(self):
        store = isolated(self)
        doc = blank()
        append(doc, "text", "source", text="name\nrow")
        append(doc, "pad", "table", padWidth=6)
        append(doc, "display", "show")
        link(doc, "source", "text", "table", "text")
        link(doc, "table", "text", "show", "text")
        validate(doc)
        _, results = execute(doc, root=store.root)
        self.assertEqual(results["table"]["text"], "name  \nrow   ")
        self.assertEqual(results["show"]["text"], "name  \nrow   ")
        for bad in (
            {"padWidth": 0},
            {"padWidth": 201},
            {"padAlign": "middle"},
            {"padChar": "ab"},
            {"padChar": 3},
        ):
            with self.subTest(bad=bad):
                other = blank()
                append(other, "pad", "n", **bad)
                with self.assertRaises(WorkflowError):
                    validate(other)


class SystemTests(unittest.TestCase):
    def setUp(self):
        self.store = isolated(self)

    def test_payload_uses_local_system_when_unwired(self):
        node = make_node("llm", 0, 0)
        node["system"] = "Be brief."
        data = payload(node, {"user": "hi"})
        self.assertEqual(data["messages"][0], {"role": "system", "content": "Be brief."})
        # A wired value replaces the local one, even when it is empty.
        data = payload(node, {"user": "hi", "system": ""})
        self.assertNotIn("system", [m["role"] for m in data["messages"]])
        data = payload(node, {"user": "hi", "system": "Wired rules."})
        self.assertEqual(data["messages"][0]["content"], "Wired rules.")
        # Without any system there is no system message, as before.
        bare = make_node("llm", 0, 0)
        self.assertNotIn("system", [m["role"] for m in payload(bare, {"user": "hi"})["messages"]])

    def test_system_stays_on_the_chat_node(self):
        doc = blank()
        append(doc, "llm", "model", system="Local rules.")
        validate(doc)
        for kind, leak in (
            ("text_completion", {"system": "x"}),
            ("text", {"system": "x"}),
            ("history", {"system": "x"}),
        ):
            with self.subTest(kind=kind):
                other = blank()
                append(other, kind, "n", **leak)
                with self.assertRaises(WorkflowError):
                    validate(other)

    def test_execute_places_local_system_first(self):
        doc = blank()
        append(doc, "text", "ask", text="Hello")
        append(doc, "llm", "model", system="Be polite.")
        append(doc, "return", "reply")
        link(doc, "ask", "text", "model", "user")
        link(doc, "model", "reply", "reply", "text")
        validate(doc)
        seen = {}

        def request(node, inputs, _):
            seen.update(payload(node, inputs))
            return {"reply": "done", "thinking": ""}

        _, results = execute(doc, request=request, root=self.store.root)
        self.assertEqual(results["reply"]["text"], "done")
        self.assertEqual(seen["messages"][0], {"role": "system", "content": "Be polite."})


class ChatExportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PyQt6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def test_markdown_export_is_written_once_per_call(self):
        store = isolated(self)
        text = "# Demo\n\n## You\n\nhello\n"
        first = save_chat_export(store.root, "Demo thread", text)
        second = save_chat_export(store.root, "Demo thread", text)
        self.assertTrue(first.startswith("Chat-Demo thread-"))
        self.assertTrue(first.endswith(".md"))
        self.assertNotEqual(first, second)
        saved = store.root / "exports" / first
        self.assertEqual(saved.read_text(encoding="utf-8"), text)
        # Unsafe names are reduced to letters; an empty name falls back to Chat.
        fallback = save_chat_export(store.root, "../", text)
        self.assertIn("Chat-", fallback)
        self.assertEqual(len(list((store.root / "exports").glob("Chat-*.md"))), 3)

    def test_write_failure_reports_a_readable_error(self):
        store = isolated(self)
        with patch("pathlib.Path.open", side_effect=OSError):
            with self.assertRaisesRegex(WorkflowError, "Could not export"):
                save_chat_export(store.root, "Any", "text")

    def test_chat_method_exports_the_transcript(self):
        from nodeway.conversation import turn
        from nodeway.window import Window

        store = isolated(self)
        w = Window(store)
        w.chat.turns = [turn("user", "Hi"), turn("assistant", "Hello")]
        w.chat.export_chat()
        saved = list((store.root / "exports").glob("Chat-*.md"))
        self.assertEqual(len(saved), 1)
        body = saved[0].read_text(encoding="utf-8")
        self.assertIn("# Untitled Workflow — Conversation", body)
        self.assertIn("## You\n\nHi", body)
        self.assertIn("## Assistant\n\nHello", body)
        # An empty conversation exports nothing.
        w.chat.turns = []
        w.chat.export_chat()
        self.assertEqual(len(list((store.root / "exports").glob("Chat-*.md"))), 1)


class RegistrationTests(unittest.TestCase):
    def test_utilities_ring_and_new_titles(self):
        names = {name: kinds for name, _, kinds in GROUPS}
        self.assertIn("Utilities", names)
        self.assertNotIn("Stats & compare", names)
        # Format JSON checks LLM replies, so it sits in Chat & models;
        # Hash Text takes its Utilities petal.
        self.assertEqual(
            names["Utilities"],
            ("stats", "wordfreq", "diff", "listfilter", "repeat", "pad", "interleave", "hash"),
        )
        self.assertIn("jsonfmt", names["Chat & models"])
        kinds = [k for _, _, group in GROUPS for k in group]
        self.assertEqual(len(kinds), len(set(kinds)))
        self.assertEqual(set(kinds), set(TITLES))
        self.assertIn("jsonfmt", TEXT_TOOLS)
        self.assertIn("repeat", TEXT_TOOLS)
        self.assertIn("hash", TEXT_TOOLS)

    def test_json_reply_example_opens(self):
        from nodeway.examples import open_example

        doc = open_example("json-reply")
        kinds = [n["kind"] for n in doc["nodes"]]
        self.assertIn("jsonfmt", kinds)
        model = next(n for n in doc["nodes"] if n["kind"] == "llm")
        self.assertTrue(model["jsonMode"])
        validate(doc)


if __name__ == "__main__":
    unittest.main()
