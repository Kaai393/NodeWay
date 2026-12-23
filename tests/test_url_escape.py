"""NodeWay 1.25: Escape Text gains a URL mode with strict percent decoding."""

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from nodeway.engine import execute
from nodeway.model import WorkflowError, blank, make_node, ports, validate
from nodeway.textops import escape_text
from tests.helpers import append, isolated


def link(doc, source, port, target, name):
    doc["links"].append({"from": source, "port": port, "to": target, "input": name})


class UrlEscapeTests(unittest.TestCase):
    def test_encode_leaves_only_unreserved_characters(self):
        node = make_node("escape", 0, 0)
        node.update(escapeMode="url")
        self.assertEqual(escape_text("a b", node), {"text": "a%20b", "count": "1"})
        self.assertEqual(escape_text("two & three", node)["text"], "two%20%26%20three")
        self.assertEqual(escape_text("two & three", node)["count"], "3")
        # Punctuation is encoded; A to Z, digits and _. - ~ stay readable.
        self.assertEqual(escape_text("file.name-2_3~", node)["text"], "file.name-2_3~")
        self.assertEqual(escape_text("file.name-2_3~", node)["count"], "0")
        # Non-ASCII letters become their UTF-8 bytes, one count per character.
        self.assertEqual(escape_text("é", node), {"text": "%C3%A9", "count": "1"})
        # Slashes and the percent sign itself never survive unescaped.
        self.assertEqual(escape_text("a/b%c", node)["text"], "a%2Fb%25c")

    def test_decode_turns_escapes_back_into_characters(self):
        node = make_node("escape", 0, 0)
        node.update(escapeMode="url", escapeDecode=True)
        self.assertEqual(escape_text("a%20b", node), {"text": "a b", "count": "1"})
        self.assertEqual(escape_text("%C3%A9", node)["text"], "é")
        # One pass only: a decoded percent sign is data, never decoded again.
        self.assertEqual(escape_text("%2541", node)["text"], "%41")
        self.assertEqual(escape_text("%2541", node)["count"], "1")
        self.assertEqual(escape_text("plain", node)["text"], "plain")

    def test_decode_rejects_incomplete_and_unreadable_escapes(self):
        node = make_node("escape", 0, 0)
        node.update(escapeMode="url", escapeDecode=True)
        for bad in ("50%", "%zz", "%G1", "a%", "abc%2"):
            with self.subTest(bad=bad):
                with self.assertRaisesRegex(WorkflowError, "percent escape"):
                    escape_text(bad, node)
        # Bytes that no UTF-8 text can hold are refused, not silently replaced.
        with self.assertRaisesRegex(WorkflowError, "UTF-8"):
            escape_text("%FF", node)

    def test_xml_and_json_modes_untouched(self):
        node = make_node("escape", 0, 0)
        self.assertEqual(escape_text("a & b", node), {"text": "a &amp; b", "count": "1"})
        quoted = {**node, "escapeMode": "json"}
        self.assertEqual(escape_text("a\"b", quoted)["text"], "a\\\"b")
        # The decode switch only means something in URL mode: XML keeps it inert.
        inert = {**node, "escapeDecode": True}
        self.assertEqual(escape_text("a & b", inert), {"text": "a &amp; b", "count": "1"})

    def test_ports_and_validation(self):
        node = make_node("escape", 0, 0)
        node.update(escapeMode="url", escapeDecode=True)
        self.assertEqual(ports(node, True), ["text", "count"])
        doc = blank()
        append(doc, "escape", "n", escapeMode="url", escapeDecode=True)
        validate(doc)
        for bad in ({"escapeMode": "html"}, {"escapeDecode": 1}):
            with self.subTest(bad=bad):
                other = blank()
                append(other, "escape", "n", **bad)
                with self.assertRaises(WorkflowError):
                    validate(other)
        # The switch stays on Escape Text; every other kind rejects the field.
        for kind in ("text", "pad", "hash", "llm", "join"):
            with self.subTest(kind=kind):
                other = blank()
                append(other, kind, "n", escapeDecode=True)
                with self.assertRaises(WorkflowError):
                    validate(other)

    def test_engine_wiring_both_directions(self):
        store = isolated(self)
        doc = blank()
        append(doc, "text", "link", text="q=two words")
        append(doc, "escape", "safe", escapeMode="url")
        append(doc, "display", "show")
        link(doc, "link", "text", "safe", "text")
        link(doc, "safe", "text", "show", "text")
        validate(doc)
        _, results = execute(doc, root=store.root)
        self.assertEqual(results["safe"]["text"], "q%3Dtwo%20words")
        # A second run decodes the encoded text back into the original.
        back = blank()
        append(back, "text", "wired", text=results["safe"]["text"])
        append(back, "escape", "open", escapeMode="url", escapeDecode=True)
        append(back, "display", "show")
        link(back, "wired", "text", "open", "text")
        link(back, "open", "text", "show", "text")
        validate(back)
        _, results = execute(back, root=store.root)
        self.assertEqual(results["open"]["text"], "q=two words")


class UrlEscapeDesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PyQt6.QtWidgets import QApplication

        from nodeway.visuals import THEME
        from nodeway.window import Window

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

    def test_card_mode_combo_enables_and_clears_decoding(self):
        from PyQt6.QtTest import QTest
        from PyQt6.QtWidgets import QCheckBox, QComboBox

        from nodeway.model import node_by_id

        w = self.window
        w.add_node("escape")
        QTest.qWait(30)
        node = next(n for n in w.doc["nodes"] if n["kind"] == "escape")
        card = w.view.cards[node["id"]].widget()
        mode = next(c for c in card.findChildren(QComboBox) if c.accessibleName() == "Escape mode")
        decode = next(
            c for c in card.findChildren(QCheckBox) if c.text() == "Decode % escapes"
        )
        self.assertFalse(decode.isEnabled())  # XML mode cannot decode
        mode.setCurrentIndex(2)  # URL percent
        self.assertTrue(decode.isEnabled())
        decode.setChecked(True)
        self.assertTrue(node_by_id(w.doc, node["id"])["escapeDecode"])
        # Returning to XML clears the switch in the same edit; the field keeps
        # its explicit False, exactly like the escapeQuotes default.
        mode.setCurrentIndex(0)
        state = node_by_id(w.doc, node["id"])
        self.assertFalse(state["escapeDecode"])
        self.assertFalse(decode.isEnabled())


if __name__ == "__main__":
    unittest.main()
