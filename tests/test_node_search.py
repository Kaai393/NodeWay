"""NodeWay 1.28: Search nodes finds which node carries a piece of text."""

import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QDialog, QLineEdit, QListWidget

from nodeway import dialogs
from nodeway.model import (
    TITLES,
    blank,
    make_node,
    search_nodes,
    searchable,
)
from nodeway.visuals import THEME
from nodeway.window import Window
from tests.helpers import isolated


def plain(kind, key, **fields):
    node = {**make_node(kind, 0, 0), "id": key, **fields}
    return node


def small_doc():
    doc = blank()
    doc["nodes"].append(
        plain("text", "scene", label="Scene", text="A moody forest\nwith fog")
    )
    doc["nodes"].append(plain("llm", "ask", label="Poet", system="You are a poet"))
    doc["nodes"].append(
        plain("combine", "join", entries=[{"id": "a", "prefix": "[", "postfix": "]"}])
    )
    doc["nodes"].append(plain("xml", "tags", tags=["scene", "mood"]))
    return doc


class Fields(unittest.TestCase):
    def test_searchable_names_every_text(self):
        node = plain("text", "abc", label="Scene", text="moody")
        pairs = dict(searchable(node))
        self.assertEqual(pairs["kind"], "text")
        self.assertEqual(pairs["text"], "moody")
        self.assertEqual(pairs["label"], "Scene")
        # Structure never becomes searchable text.
        self.assertNotIn("id", pairs)
        self.assertNotIn("x", pairs)
        # Blank strings are noise too.
        empty = plain("history", "h", postMessage="  ")
        self.assertNotIn("postMessage", dict(searchable(empty)))

    def test_searchable_walks_nested_values(self):
        joined = plain("combine", "join", entries=[{"id": "a", "prefix": "["}])
        pairs = dict(searchable(joined))
        self.assertEqual(pairs["prefix"], "[")
        self.assertNotIn("id", pairs)
        parsed = plain("xml", "tags", tags=["scene", "mood"])
        values = [value for name, value in searchable(parsed)]
        self.assertIn("scene", values)
        self.assertIn("mood", values)
        request = plain("llm", "ask", stop=["once", "twice"])
        self.assertIn("once", [value for _name, value in searchable(request)])

    def test_search_matches_content_kind_and_label(self):
        doc = small_doc()
        hits = search_nodes(doc, "moody")
        self.assertEqual([h["id"] for h in hits], ["scene"])
        self.assertEqual(hits[0]["field"], "text")
        self.assertEqual(hits[0]["preview"], "A moody forest")
        # The kind finds every request without any content.
        self.assertEqual([h["id"] for h in search_nodes(doc, "llm")], ["ask"])
        # A label is searchable on its own.
        self.assertEqual([h["id"] for h in search_nodes(doc, "poet")], ["ask"])
        # Tags are content too — and "moody" contains "mood", so the Scene
        # text matches the same fragment as the tag list.
        mood = search_nodes(doc, "mood")
        self.assertEqual([h["id"] for h in mood], ["scene", "tags"])
        self.assertEqual(mood[1]["field"], "tags")

    def test_search_skips_structure_and_numbers(self):
        doc = small_doc()
        # The id, coordinates and counts never match a query.
        self.assertEqual(search_nodes(doc, "abc"), [])
        self.assertEqual(search_nodes(doc, "join9"), [])
        self.assertEqual([h["id"] for h in search_nodes(doc, "1024")], [])
        self.assertEqual([h["id"] for h in search_nodes(doc, "0")], [])

    def test_empty_query_indexes_the_whole_graph(self):
        doc = small_doc()
        hits = search_nodes(doc, "")
        self.assertEqual([h["id"] for h in hits], ["scene", "ask", "join", "tags"])
        # Every hit names one content field for the preview.
        for hit in hits:
            self.assertTrue(hit["preview"])

    def test_preview_cuts_close_around_a_long_match(self):
        doc = blank()
        long_line = "moody " + "tail " * 40
        doc["nodes"].append(plain("text", "big", text=long_line))
        hit = search_nodes(doc, "moody")[0]
        self.assertFalse(hit["preview"].startswith("…"))
        self.assertTrue(hit["preview"].endswith("…"))
        self.assertIn("moody", hit["preview"])
        self.assertLess(len(hit["preview"]), 90)
        # A match deep inside one long line keeps a window on both sides.
        doc2 = blank()
        doc2["nodes"].append(plain("text", "deep", text="filler " * 30 + "moody"))
        self.assertTrue(search_nodes(doc2, "moody")[0]["preview"].startswith("…"))

    def test_match_is_plain_text_never_a_pattern(self):
        doc = blank()
        doc["nodes"].append(plain("text", "regex", text="a.c and axc"))
        hits = search_nodes(doc, "a.c")
        self.assertEqual(len(hits), 1)
        self.assertIn("a.c", hits[0]["preview"])


class DialogAndWindow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")
        cls.app.setStyleSheet(THEME)

    def setUp(self):
        self.w = Window(isolated(self))

    def tearDown(self):
        self.w.close()
        self.w.deleteLater()
        self.app.processEvents()

    def test_dialog_filters_and_returns_the_pick(self):
        doc = self.w.doc
        doc["nodes"].append(plain("text", "scene", label="Scene", text="A moody forest"))
        doc["nodes"].append(plain("llm", "ask", label="Poet", system="You are a poet"))

        def drive(dialog_self):
            field = dialog_self.findChildren(QLineEdit)[0]
            listing = dialog_self.findChildren(QListWidget)[0]
            # The empty query indexes the whole graph.
            self.assertEqual(listing.count(), 2)
            QTest.keyClicks(field, "moody")
            self.assertEqual(listing.count(), 1)
            item = listing.item(0)
            self.assertEqual(item.data(Qt.ItemDataRole.UserRole), "scene")
            self.assertIn("moody", item.text())
            return item.data(Qt.ItemDataRole.UserRole)

        with patch.object(QDialog, "exec", drive):
            key = dialogs.search_nodes(self.w, doc)
        self.assertEqual(key, "scene")

    def test_dialog_reject_leaves_no_pick(self):
        doc = self.w.doc
        doc["nodes"].append(plain("text", "scene", text="hello"))
        with patch.object(QDialog, "exec", lambda _self: 0):
            self.assertIsNone(dialogs.search_nodes(self.w, doc))

    def test_dialog_lists_node_kinds_by_title(self):
        doc = self.w.doc
        doc["nodes"].append(plain("mdtext", "clean"))
        seen = []

        def drive(dialog_self):
            listing = dialog_self.findChildren(QListWidget)[0]
            seen.append(listing.item(0).text())
            return None

        with patch.object(QDialog, "exec", drive):
            dialogs.search_nodes(self.w, doc)
        self.assertIn(TITLES["mdtext"], seen[0])

    def test_window_find_nodes_centers_the_choice(self):
        self.w.add_node("text")
        QTest.qWait(60)  # let the deferred view rebuild add the card
        key = self.w.doc["nodes"][-1]["id"]
        self.w.view.fit()
        with patch.object(dialogs, "search_nodes", return_value=key):
            self.w.find_nodes()
        self.assertEqual(self.w.view.selected, key)

    def test_window_find_nodes_without_pick_keeps_selection(self):
        with patch.object(dialogs, "search_nodes", return_value=None):
            self.w.find_nodes()
        self.assertIsNone(self.w.view.selected)

    def test_find_nodes_switches_back_to_the_editor(self):
        self.w.add_node("text")
        QTest.qWait(60)
        key = self.w.doc["nodes"][-1]["id"]
        self.w.switch(1)  # Lite
        with patch.object(dialogs, "search_nodes", return_value=key):
            self.w.find_nodes()
        self.assertEqual(self.w.mode, 0)
        self.assertEqual(self.w.view.selected, key)

    def test_search_button_opens_the_dialog(self):
        self.assertIn(self.w.search_button, self.w.findChildren(type(self.w.search_button)))
        with patch.object(dialogs, "search_nodes", return_value=None) as ask:
            self.w.search_button.click()
            ask.assert_called_once()


if __name__ == "__main__":
    unittest.main()
