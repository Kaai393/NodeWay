"""NodeWay 1.26: JSON Extract reads one value out of JSON along a key path."""

import json
import os
import unittest
import unittest.mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from nodeway.engine import execute
from nodeway.model import WorkflowError, blank, make_node, node_by_id, ports, validate
from nodeway.textops import extract_json
from tests.helpers import isolated


def append(doc, kind, key, x=0, y=0, **fields):
    node = {**make_node(kind, x, y), "id": key, **fields}
    doc["nodes"].append(node)
    return node


def link(doc, source, port, target, name):
    doc["links"].append({"from": source, "port": port, "to": target, "input": name})


DOCUMENT = (
    '{"word": "draft", "active": true, "score": 3.14, "gone": null, "0": "zero",'
    ' "tags": ["a", "b", "c"],'
    ' "scenes": [{"name": "forest"}, {"name": "shore"}],'
    ' "meta": {"nested": {"deep": "found"}}}'
)


class JsonExtractTests(unittest.TestCase):
    def node(self, **fields):
        return {**make_node("jsonget", 0, 0), **fields}

    def test_empty_path_hands_over_the_whole_document(self):
        result = extract_json(DOCUMENT, self.node())
        # The document comes back as one compact JSON value: a full parse,
        # not a copy of the connected text.
        self.assertEqual(
            result["text"],
            json.dumps(json.loads(DOCUMENT), ensure_ascii=False, separators=(",", ":")),
        )
        self.assertEqual(result["count"], "1")
        # Whitespace around the path is trimmed, and a blank path is empty.
        self.assertEqual(extract_json(DOCUMENT, self.node(jsonPath="  "))["text"], result["text"])

    def test_paths_reach_keys_positions_and_numeric_keys(self):
        self.assertEqual(extract_json(DOCUMENT, self.node(jsonPath="word"))["text"], "draft")
        self.assertEqual(extract_json(DOCUMENT, self.node(jsonPath="meta.nested.deep"))["text"], "found")
        self.assertEqual(extract_json(DOCUMENT, self.node(jsonPath="scenes.0.name"))["text"], "forest")
        self.assertEqual(extract_json(DOCUMENT, self.node(jsonPath="scenes.1.name"))["text"], "shore")
        self.assertEqual(extract_json(DOCUMENT, self.node(jsonPath="scenes.0"))["text"], '{"name":"forest"}')
        # Inside an object every part is a key, so "0" names its entry...
        self.assertEqual(extract_json(DOCUMENT, self.node(jsonPath="0"))["text"], "zero")
        # ...while inside an array a numeric part is a position.
        self.assertEqual(extract_json(DOCUMENT, self.node(jsonPath="tags.2"))["text"], "c")
        # Spaces around a part are trimmed; the key itself keeps inner spaces.
        self.assertEqual(
            extract_json('{"my key": "yes"}', self.node(jsonPath=" my key "))["text"], "yes"
        )
        self.assertEqual(extract_json(DOCUMENT, self.node(jsonPath=" scenes . 1 . name "))["text"], "shore")

    def test_plain_values_print_in_their_json_form(self):
        self.assertEqual(extract_json(DOCUMENT, self.node(jsonPath="active"))["text"], "true")
        self.assertEqual(extract_json(DOCUMENT, self.node(jsonPath="score"))["text"], "3.14")
        self.assertEqual(extract_json(DOCUMENT, self.node(jsonPath="gone"))["text"], "null")
        # A bare scalar document is a value like any other.
        self.assertEqual(extract_json("42", self.node())["text"], "42")
        self.assertEqual(extract_json('"text"', self.node())["text"], "text")
        # Unicode survives without escapes.
        self.assertEqual(extract_json('{"k": "é\\""}', self.node(jsonPath="k"))["text"], "é\"")

    def test_array_lines_print_one_element_per_line(self):
        spread = self.node(jsonPath="tags", jsonArrayLines=True)
        self.assertEqual(extract_json(DOCUMENT, spread), {"text": "a\nb\nc", "count": "3"})
        # String items print bare; other items keep their JSON form.
        self.assertEqual(
            extract_json(DOCUMENT, {**self.node(jsonPath="scenes", jsonArrayLines=True)}),
            {"text": '{"name":"forest"}\n{"name":"shore"}', "count": "2"},
        )
        # Without the switch an array prints as one compact JSON value.
        self.assertEqual(
            extract_json(DOCUMENT, self.node(jsonPath="tags")),
            {"text": '["a","b","c"]', "count": "1"},
        )
        # The switch does not split a string into characters.
        self.assertEqual(extract_json(DOCUMENT, {**self.node(jsonPath="word", jsonArrayLines=True)})["text"], "draft")

    def test_missing_key_stops_or_leaves_empty(self):
        node = self.node(jsonPath="nowhere")
        with self.assertRaisesRegex(WorkflowError, "no key 'nowhere' is written there"):
            extract_json(DOCUMENT, node)
        # The message names where the walk stood, so a deep miss is findable.
        deep = self.node(jsonPath="meta.nested.nope")
        with self.assertRaisesRegex(WorkflowError, "at 'nested'"):
            extract_json(DOCUMENT, deep)
        # A position past the end is missing too, with the array size named.
        with self.assertRaisesRegex(WorkflowError, "position 9 is past the end.*holds 3"):
            extract_json(DOCUMENT, self.node(jsonPath="tags.9"))
        # Leave empty turns both into a blank, counted result.
        quiet = self.node(jsonPath="nowhere", jsonMissing="empty")
        self.assertEqual(extract_json(DOCUMENT, quiet), {"text": "", "count": "0"})
        quiet_end = self.node(jsonPath="tags.9", jsonMissing="empty")
        self.assertEqual(extract_json(DOCUMENT, quiet_end), {"text": "", "count": "0"})

    def test_type_mistakes_always_stop_the_run(self):
        # A key cannot walk into an array, whatever the missing mode says.
        keyed = self.node(jsonPath="tags.name", jsonMissing="empty")
        with self.assertRaisesRegex(WorkflowError, "reaches an array at 'tags'"):
            extract_json(DOCUMENT, keyed)
        # A path cannot step inside a plain value either.
        with self.assertRaisesRegex(WorkflowError, "reaches a plain value at 'word'"):
            extract_json(DOCUMENT, self.node(jsonPath="word.x"))

    def test_broken_paths_and_documents_are_reported(self):
        for path in ("meta..deep", ".word", "word."):
            with self.subTest(path=path):
                with self.assertRaisesRegex(WorkflowError, "without empty parts"):
                    extract_json(DOCUMENT, self.node(jsonPath=path))
        with self.assertRaisesRegex(WorkflowError, "longer than 500"):
            extract_json(DOCUMENT, self.node(jsonPath="a" * 501))
        with self.assertRaisesRegex(WorkflowError, "Connect JSON text to read"):
            extract_json("   ", self.node())
        with self.assertRaisesRegex(WorkflowError, "Invalid JSON at line 1, column 2"):
            extract_json("{broken}", self.node())
        with self.assertRaisesRegex(WorkflowError, "'NaN' is not part of JSON"):
            extract_json('{"a": NaN}', self.node())

    def test_extracted_value_stays_within_the_text_limit(self):
        value = "x" * 2_000_001
        with self.assertRaisesRegex(WorkflowError, "exceeds the text limit"):
            extract_json(json.dumps({"k": value}), self.node(jsonPath="k"))

    def test_ports_and_validation(self):
        node = make_node("jsonget", 0, 0)
        self.assertEqual(ports(node, False), ["text"])
        self.assertEqual(ports(node, True), ["text", "count"])
        doc = blank()
        append(doc, "jsonget", "read", jsonPath="a.b", jsonMissing="empty", jsonArrayLines=True)
        validate(doc)
        for bad in ({"jsonMissing": "skip"}, {"jsonMissing": 1}, {"jsonArrayLines": "yes"}):
            with self.subTest(bad=bad):
                other = blank()
                append(other, "jsonget", "n", **bad)
                with self.assertRaises(WorkflowError):
                    validate(other)
        # A path longer than the parser accepts is a bad file, too.
        other = blank()
        append(other, "jsonget", "n", jsonPath="a" * 501)
        with self.assertRaises(WorkflowError):
            validate(other)
        # The JSON Extract fields stay on JSON Extract, exactly like every tool.
        for kind in ("text", "stats", "jsonfmt", "escape", "llm", "sort", "hash"):
            with self.subTest(kind=kind):
                other = blank()
                append(other, kind, "n", **{"jsonPath": "a"})
                with self.assertRaises(WorkflowError):
                    validate(other)

    def test_engine_wiring_and_count_port(self):
        store = isolated(self)
        doc = blank()
        append(doc, "text", "reply", text='{"prompt": "a forest", "negative": "fog"}')
        append(doc, "jsonget", "read", jsonPath="prompt")
        append(doc, "display", "show")
        link(doc, "reply", "text", "read", "text")
        link(doc, "read", "text", "show", "text")
        validate(doc)
        _, results = execute(doc, root=store.root)
        self.assertEqual(results["read"]["text"], "a forest")
        self.assertEqual(results["read"]["count"], "1")
        self.assertEqual(results["show"]["text"], "a forest")
        # A run after a JSON-mode LLM reply is the intended use.
        doc = blank()
        append(doc, "text", "reply", text=DOCUMENT)
        append(doc, "jsonget", "read", jsonPath="scenes", jsonArrayLines=True)
        append(doc, "display", "show")
        link(doc, "reply", "text", "read", "text")
        link(doc, "read", "text", "show", "text")
        _, results = execute(doc, root=store.root)
        self.assertEqual(results["read"]["text"], '{"name":"forest"}\n{"name":"shore"}')
        self.assertEqual(results["read"]["count"], "2")


class JsonExtractDesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PyQt6.QtWidgets import QApplication

        from nodeway.visuals import THEME

        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")
        cls.app.setStyleSheet(THEME)

    def setUp(self):
        from PyQt6.QtTest import QTest

        from nodeway.window import Window

        self.window = Window(isolated(self))
        self.window.show()
        QTest.qWait(30)

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()

    def test_card_inline_edits_and_lite_settings(self):
        from PyQt6.QtTest import QTest
        from PyQt6.QtWidgets import QCheckBox, QComboBox, QLineEdit

        w = self.window
        w.add_node("jsonget")
        QTest.qWait(30)
        node = next(n for n in w.doc["nodes"] if n["kind"] == "jsonget")
        card = w.view.cards[node["id"]].widget()
        path = next(
            f for f in card.findChildren(QLineEdit) if f.accessibleName() == "JSON key path"
        )
        path.setText("scenes.0.name")
        self.assertEqual(node_by_id(w.doc, node["id"])["jsonPath"], "scenes.0.name")
        missing = next(
            c
            for c in card.findChildren(QComboBox)
            if c.accessibleName() == "Missing key behavior"
        )
        self.assertEqual(missing.currentData(), "stop")
        missing.setCurrentIndex(1)
        self.assertEqual(node_by_id(w.doc, node["id"])["jsonMissing"], "empty")
        spread = next(
            b for b in card.findChildren(QCheckBox) if b.text() == "Array items as lines"
        )
        spread.setChecked(True)
        self.assertTrue(node_by_id(w.doc, node["id"])["jsonArrayLines"])
        # The card carries the value and count ports.
        self.assertEqual(ports(node_by_id(w.doc, node["id"]), True), ["text", "count"])
        # The Lite settings dialog returns the node's own values.
        from nodeway.dialogs import Form, jsonget_settings

        with unittest.mock.patch.object(Form, "exec", return_value=True):
            self.assertEqual(
                jsonget_settings(w, node_by_id(w.doc, node["id"])),
                {
                    "jsonPath": "scenes.0.name",
                    "jsonMissing": "empty",
                    "jsonArrayLines": True,
                },
            )
        QTest.qWait(10)

    def test_jsonget_is_listed_in_the_chat_and_models_ring(self):
        from nodeway.radial import GROUPS

        for _, _, group in GROUPS:
            if group[0] == "llm":
                self.assertIn("jsonget", group)
        self.assertCountEqual(
            {kind for _, _, group in GROUPS for kind in group},
            __import__("nodeway.model", fromlist=["TITLES"]).TITLES.keys(),
        )


if __name__ == "__main__":
    unittest.main()
