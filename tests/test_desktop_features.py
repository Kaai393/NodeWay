import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QImage
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QFileDialog, QMessageBox, QPlainTextEdit

from nodeway.card_editor import FieldEditor, choose_card
from nodeway.images import encode
from nodeway.model import ST_FIELDS, blank, node_by_id
from nodeway.tavern import load_card
from nodeway.visuals import THEME
from nodeway.window import Window
from tests.helpers import isolated


class DesktopFeatures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")
        cls.app.setStyleSheet(THEME)

    def setUp(self):
        self.store = isolated(self)
        self.window = Window(self.store)
        self.window.resize(800, 550)
        self.window.show()
        QTest.qWait(30)

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()

    def run_workflow(self):
        self.window.run()
        for _ in range(200):
            QTest.qWait(10)
            if not self.window.running:
                break
        self.assertFalse(self.window.running)
        self.assertIn("Completed", self.window.status.text())

    def test_compact_and_card_round_trip_in_lite(self):
        w = self.window
        self.assertLessEqual(w.width(), 800)
        self.assertLessEqual(w.height(), 550)
        self.assertTrue(w.compact)
        self.assertTrue(w.strip.rect().contains(w.run_button.geometry()))
        w.add_node("write_st_card")
        node = w.doc["nodes"][0]
        key = node["id"]
        editor = FieldEditor(w, node)
        editor.text.setPlainText("Scout")
        editor.names.setCurrentRow(list(ST_FIELDS).index("first_mes"))
        editor.text.setPlainText("Hi, {{user}}!")
        editor.accept()
        pic = QImage(48, 32, QImage.Format.Format_RGB32)
        pic.fill(0x753B01)
        w.patch(key, {"stFields": editor.values, "image": encode(pic)})
        QTest.qWait(20)
        self.assertIn((False, "name"), w.view.cards[key].widget().sockets)
        w.switch(1)
        self.run_workflow()
        path = self.store.root / "images" / w.results[key]["filename"]
        self.assertEqual(load_card(path)["stFields"]["name"], "Scout")
        w.open_doc(blank())
        w.add_node("read_st_card")
        reader = w.doc["nodes"][-1]["id"]
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(path), "")):
            choose_card(w, reader)
        w.add_node("display")
        out = w.doc["nodes"][-1]["id"]
        w.wire(reader, "first_mes", out, "text")
        self.run_workflow()
        self.assertEqual(node_by_id(w.doc, out)["text"], "Hi, {{user}}!")
        w.wire(reader, "system_prompt", out, "text")
        QTest.qWait(30)
        self.assertIn((True, "system_prompt"), w.view.cards[reader].widget().sockets)
        self.assertTrue(w.save())
        path.unlink()
        self.store.load()
        self.assertEqual(
            node_by_id(self.store.library[w.doc["id"]][0], reader)["stFields"]["name"], "Scout"
        )

    def test_arrow_keys_nudge_the_selection_with_one_undo_step(self):
        w = self.window
        w.add_node("text")
        w.add_node("display")
        QTest.qWait(25)
        first, second = (n["id"] for n in w.doc["nodes"])
        origin = {n["id"]: (n["x"], n["y"]) for n in w.doc["nodes"]}
        w.view.select(first)
        # Each expected delta is cumulative over the four presses.
        for key, dx, dy in (
            (Qt.Key.Key_Right, 10, 0),
            (Qt.Key.Key_Down, 10, 10),
            (Qt.Key.Key_Left, 0, 10),
            (Qt.Key.Key_Up, 0, 0),
        ):
            QTest.keyClick(w.view, key)
            node = node_by_id(w.doc, first)
            self.assertEqual(
                (node["x"], node["y"]), (origin[first][0] + dx, origin[first][1] + dy)
            )
        # Shift slows the step to a single unit; Ctrl widens it to fifty.
        QTest.keyClick(w.view, Qt.Key.Key_Right, Qt.KeyboardModifier.ShiftModifier)
        self.assertEqual(node_by_id(w.doc, first)["x"], origin[first][0] + 1)
        QTest.keyClick(w.view, Qt.Key.Key_Right, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(node_by_id(w.doc, first)["x"], origin[first][0] + 51)
        # The whole selection moves together, and undo restores every nudge.
        w.view.select(second)
        w.view.select(first, toggle=True)
        self.assertEqual(w.view.marked, {first, second})
        QTest.keyClick(w.view, Qt.Key.Key_Right)
        # first already took the fine and coarse steps; second starts from rest.
        self.assertEqual(node_by_id(w.doc, first)["x"], origin[first][0] + 61)
        self.assertEqual(node_by_id(w.doc, second)["x"], origin[second][0] + 10)
        for _ in range(8):
            if all(
                (node_by_id(w.doc, key)["x"], node_by_id(w.doc, key)["y"]) == origin[key]
                for key in (first, second)
            ):
                break
            w.undo()
        else:
            self.fail("Arrow nudges did not undo to the original positions")
        # While a text editor has the focus the arrows keep editing text.
        w.view.select(first)
        editor = next(
            f for f in w.view.cards[first].widget().findChildren(QPlainTextEdit) if f.isEnabled()
        )
        editor.setFocus()
        QTest.keyClick(editor, Qt.Key.Key_A)
        QTest.keyClick(w.view, Qt.Key.Key_Right)
        self.assertEqual(node_by_id(w.doc, first)["x"], origin[first][0])

    def test_zoom_reset_returns_to_exactly_100(self):
        w = self.window
        w.add_node("text")
        QTest.qWait(20)
        w.view.zoom(0.5)
        self.assertLess(w.view.transform().m11(), 1.0)
        w.view.reset_zoom()
        self.assertAlmostEqual(w.view.transform().m11(), 1.0)
        self.assertEqual(w.zoom_label.text(), "100%")
        # A reset after zooming in also lands on exactly 100%.
        w.view.zoom(1.25)
        w.view.reset_zoom()
        self.assertAlmostEqual(w.view.transform().m11(), 1.0, places=9)
        self.assertEqual(w.zoom_label.text(), "100%")

    def test_search_history_move_and_cancel_switch(self):
        w = self.window
        with patch("nodeway.dialogs.ask", return_value="Stories"):
            w.list.new_folder()
        group = "workflows/Stories"
        self.assertTrue(w.save())
        first = w.doc["id"]
        self.assertEqual(self.store.folder_of(first), group)
        second = blank("Cloud atlas")
        self.store.write(second)
        w.list.reload()
        w.search.setText("ATLAS")
        self.assertEqual(list(w.list.by_key), [second["id"]])
        QTest.keyClick(w.search, Qt.Key.Key_Return)
        self.assertEqual(w.doc["id"], second["id"])
        w.list.travel()
        self.assertEqual(w.doc["id"], first)
        w.list.travel(True)
        self.assertEqual(w.doc["id"], second["id"])
        w.list.move_item(second["id"], group)
        self.assertEqual(self.store.folder_of(second["id"]), group)
        w.search.setText("stories")
        self.assertEqual(len(w.list.by_key), 2)
        w.add_node("text")
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Cancel):
            w.list.travel()
        self.assertEqual(w.doc["id"], second["id"])
        self.assertTrue(w.dirty)
        self.assertTrue(w.back_btn.isEnabled())
        self.assertTrue(w.save())
        w.list.travel()
        self.assertEqual(w.doc["id"], first)
        self.assertIn(second["id"], w.list.by_key)
