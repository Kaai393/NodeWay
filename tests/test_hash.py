"""NodeWay 1.25: Hash Text digests the connected text into a checksum."""

import hashlib
import os
import unittest
import unittest.mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from nodeway.engine import execute
from nodeway.model import WorkflowError, blank, connect, make_node, node_by_id, ports, validate
from nodeway.textops import hash_text
from tests.helpers import isolated


def append(doc, kind, key, x=0, y=0, **fields):
    node = {**make_node(kind, x, y), "id": key, **fields}
    doc["nodes"].append(node)
    return node


def link(doc, source, port, target, name):
    doc["links"].append({"from": source, "port": port, "to": target, "input": name})


class HashTests(unittest.TestCase):
    def test_known_vectors_for_every_algorithm(self):
        node = make_node("hash", 0, 0)
        # The standard test vectors for the short string "abc".
        self.assertEqual(
            hash_text("abc", node),
            {
                "text": "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
                "count": "3",
            },
        )
        self.assertEqual(
            hash_text("abc", {**node, "hashAlgo": "sha1"})["text"],
            "a9993e364706816aba3e25717850c26c9cd0d89d",
        )
        self.assertEqual(
            hash_text("abc", {**node, "hashAlgo": "md5"})["text"],
            "900150983cd24fb0d6963f7d28e17f72",
        )

    def test_uppercase_lines_unicode_and_terminators(self):
        node = make_node("hash", 0, 0)
        # The digest covers every character, including a final newline.
        self.assertEqual(hash_text("a\nb\n", node)["text"], hashlib.sha256(b"a\nb\n").hexdigest())
        self.assertEqual(hash_text("a\nb\n", node)["count"], "4")
        hashed = hash_text("a\nb\n", {**node, "hashUpper": True})
        self.assertEqual(hashed["text"], hashlib.sha256(b"a\nb\n").hexdigest().upper())
        # Characters are UTF-8 encoded before hashing; the count stays characters.
        accented = hash_text("é", node)
        self.assertEqual(accented["text"], hashlib.sha256("é".encode()).hexdigest())
        self.assertEqual(accented["count"], "1")
        # The same text always produces the same digest; a different text never does.
        self.assertEqual(hash_text("draft", node), hash_text("draft", node))
        self.assertNotEqual(hash_text("draft", node), hash_text("draft ", node))

    def test_empty_text_stops_the_run(self):
        node = make_node("hash", 0, 0)
        with self.assertRaisesRegex(WorkflowError, "Connect text to hash"):
            hash_text("", node)

    def test_ports_and_validation(self):
        node = make_node("hash", 0, 0)
        self.assertEqual(ports(node, False), ["text"])
        self.assertEqual(ports(node, True), ["text", "count"])
        doc = blank()
        append(doc, "hash", "seal", hashAlgo="md5", hashUpper=True)
        validate(doc)
        for bad in ({"hashAlgo": "sha512"}, {"hashAlgo": 256}, {"hashUpper": "yes"}):
            with self.subTest(bad=bad):
                other = blank()
                append(other, "hash", "n", **bad)
                with self.assertRaises(WorkflowError):
                    validate(other)
        # The digest fields stay on Hash Text, exactly like every other tool.
        for kind in ("text", "stats", "pad", "escape", "llm", "sort"):
            with self.subTest(kind=kind):
                other = blank()
                append(other, kind, "n", **{"hashAlgo": "md5"})
                with self.assertRaises(WorkflowError):
                    validate(other)

    def test_engine_wiring_and_count_port(self):
        store = isolated(self)
        doc = blank()
        append(doc, "text", "draft", text="verify me")
        append(doc, "hash", "seal")
        append(doc, "display", "show")
        link(doc, "draft", "text", "seal", "text")
        link(doc, "seal", "text", "show", "text")
        validate(doc)
        _, results = execute(doc, root=store.root)
        self.assertEqual(
            results["seal"]["text"], hashlib.sha256(b"verify me").hexdigest()
        )
        self.assertEqual(results["seal"]["count"], "9")
        self.assertEqual(results["show"]["text"], results["seal"]["text"])


class HashDesktopTests(unittest.TestCase):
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

    def test_card_inline_edits_and_lite_settings(self):
        from PyQt6.QtTest import QTest
        from PyQt6.QtWidgets import QComboBox

        w = self.window
        w.add_node("hash")
        QTest.qWait(30)
        node = next(n for n in w.doc["nodes"] if n["kind"] == "hash")
        card = w.view.cards[node["id"]].widget()
        algo = next(c for c in card.findChildren(QComboBox) if c.accessibleName() == "Hash algorithm")
        self.assertEqual(algo.currentData(), "sha256")
        algo.setCurrentIndex(2)
        self.assertEqual(node_by_id(w.doc, node["id"])["hashAlgo"], "md5")
        # The card carries the digest and character count ports.
        self.assertEqual(ports(node_by_id(w.doc, node["id"]), True), ["text", "count"])
        # The Lite settings dialog returns the node's own defaults.
        from nodeway.dialogs import Form, hash_settings

        with unittest.mock.patch.object(Form, "exec", return_value=True):
            self.assertEqual(
                hash_settings(w, node_by_id(w.doc, node["id"])),
                {"hashAlgo": "md5", "hashUpper": False},
            )
        QTest.qWait(10)


if __name__ == "__main__":
    unittest.main()
