"""Native 800px regressions, with real Qt queue signals but no network traffic."""

import os
import unittest
from threading import Event
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import QPoint, Qt, QTimer
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from nodeway.controls import SizeControl
from nodeway.conversation import turn
from nodeway.model import connect, incoming, node_by_id
from nodeway.resolutions import SizeBrowser, SizePicker
from nodeway.sizes import SIZES
from nodeway.storage import read_json
from nodeway.visuals import THEME
from nodeway.window import Window
from tests.helpers import append, chat_test_inputs, isolated, join_test_inputs
from tests.test_examples import pixels


class Workspace(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")
        cls.app.setStyleSheet(THEME)

    def setUp(self):
        self.w = Window(isolated(self))
        self.w.resize(800, 550)
        self.w.show()
        QTest.qWait(25)

    def wait(self, condition):
        for _ in range(250):
            QTest.qWait(10)
            if condition():
                return
        self.fail("Timed out waiting for a Qt signal")

    def tearDown(self):
        self.w.queue.cancel_all()
        self.wait(lambda: not self.w.running)
        self.w.close()
        self.w.deleteLater()
        self.app.processEvents()

    def test_library_search_copy_and_recovery_preserve_text(self):
        w = self.w
        self.assertFalse(w.store.library)
        self.assertEqual(len(w.list.by_example), 16)
        w.search.setText("prompt builder")
        self.assertEqual(list(w.list.by_example), ["prompt-builder"])
        w.list.first_match()
        self.assertEqual(w.doc["name"], "Prompt builder")
        w.input_text("task", "A small test 501")
        w.run()
        self.wait(lambda: not w.running)
        self.assertIn("501", w.results["output"]["text"])
        w.write_session()
        restored = read_json(w.store.session_path)
        self.assertIn("501", node_by_id(restored, "output")["text"])
        self.assertEqual(node_by_id(restored, "task")["text"], "A small test 501")
        self.assertTrue(w.save())
        self.assertFalse(w.dirty)
        self.assertIn("501", node_by_id(w.doc, "task")["text"])
        w.open_template("style-and-content", lite=True)
        self.assertEqual(w.mode, 1)
        self.assertEqual(len(w.store.library), 1)

    def test_rings_keyboard_gesture_and_back_restore(self):
        w, menu = self.w, self.w.wheel
        w.add_menu(w.mapToGlobal(QPoint(8, 8)), None)
        QTest.qWait(150)
        for button in menu.petals:
            if button.choice:
                self.assertEqual(menu.direction(button.geometry().center()), button.index)
        self.assertIsNone(menu.direction(menu.rect().center()))
        QTest.keyClick(menu, Qt.Key.Key_I)
        self.assertEqual(menu.petals[menu.current].choice.title, "Images & cards")
        menu.pick(menu.current)
        self.assertEqual(menu.stack[-1][0], "Images & cards")
        menu.back()
        # Images is the sixth of the eight root groups, at petal index 5.
        self.assertEqual(menu.current, 5)
        menu.close()

    def test_shape_filter_and_size_commit(self):
        w = self.w
        w.add_node("size")
        node = w.doc["nodes"][0]
        QTest.qWait(20)
        box = w.view.cards[node["id"]].widget().findChild(SizeControl).findChild(SizePicker)
        selections = []

        def choose():
            dialog = QApplication.activeModalWidget()
            if isinstance(dialog, SizeBrowser):
                selections.append(dialog.tiles.count())
                dialog.family.setCurrentIndex(2)
                dialog.direction.button(2).click()
                for i in range(dialog.tiles.count()):
                    item = dialog.tiles.item(i)
                    selections.append(item.dimensions)
                    if item.dimensions == (768, 1376):
                        dialog.tiles.setCurrentItem(item)
                dialog.accept()

        QTimer.singleShot(20, choose)
        box.showPopup()
        self.assertEqual(selections[0], len(SIZES))
        self.assertTrue(all(a < b for a, b in selections[1:]))
        self.assertEqual(w.doc["nodes"][0]["width"], 768)
        self.assertEqual(w.doc["nodes"][0]["height"], 1376)
        w.undo()
        self.assertEqual(w.doc["nodes"][0]["width"], 1024)

    def test_tasks_priority_and_exact_filter_while_paused(self):
        w = self.w
        w.open_doc(join_test_inputs())
        w.show_tasks()
        w.queue.pause()
        for _ in range(3):
            w.run()
        chosen = w.queue.active[-1]
        w.tasks.search.setText(f"#{chosen.number}")
        self.assertEqual(w.tasks.table.topLevelItemCount(), 1)
        self.assertIs(w.tasks.current(), chosen)
        w.tasks.promote_btn.click()
        self.assertIs(w.queue.active[0], chosen)
        self.assertFalse(w.tasks.promote_btn.isEnabled())
        w.queue.pause()
        self.wait(lambda: not w.running)
        self.assertEqual((chosen.total, chosen.step), (4, 4))
        self.assertEqual(w.tasks.meter.value(), 4)
        self.assertNotIn("stage", read_json(w.queue.path)[0])

    def test_live_gallery_then_partial_failure_keeps_only_selected_previews(self):
        from nodeway.model import WorkflowError

        w = self.w
        w.open_doc(join_test_inputs())
        gate = Event()
        value = pixels(111)

        def staged(doc, credentials, report, **kwargs):
            report(doc["nodes"][0])
            kwargs["generated"](doc["nodes"][0], value)
            gate.wait(3)
            kwargs["generated"](doc["nodes"][1], value)
            raise WorkflowError("synthetic failure")

        with patch("nodeway.runs.execute", staged):
            w.show_tasks()
            w.run()
            try:
                self.wait(lambda: w.tasks.pictures_btn.isEnabled())
                self.assertTrue(w.running)
                self.assertEqual(len(w.gallery.temporary), 1)
                self.assertEqual(w.tasks.current().step, 1)
                w.tasks.pictures_btn.click()
                self.assertEqual(w.gallery_tab.search.text(), "#1")
                w.gallery_tab.action("forget")
                self.assertFalse(w.gallery.temporary)
            finally:
                gate.set()
            self.wait(lambda: not w.running)
        self.assertEqual(w.queue.records[0].state, "Failed")
        self.assertEqual(len(w.gallery.temporary), 1)
        self.assertFalse(list((w.store.root / "images").iterdir()))

    def test_live_save_reconciliation_and_compare_batch(self):
        w = self.w
        a, b = pixels(8), pixels(15)
        w.gallery.arrive(9, 1, "Sea", a)
        w.gallery.arrive(9, 2, "Land", b)
        w.gallery.arrive(98, 1, "Sky", a)
        w.show_gallery()
        tab = w.gallery_tab
        tab.show_task(9)
        QTest.qWait(30)
        self.assertEqual(tab.grid.count(), 2)
        tab.compare.click()
        self.assertTrue(tab.reference.isVisible())
        self.assertEqual((tab.pinned_value, tab.value), (b, a))
        tab.grid.selectAll()
        tab.action("save")
        self.assertEqual(len(w.gallery.entries(2)), 2)
        self.assertTrue(all(p.task == 9 for p in w.gallery.entries(2)))
        self.assertEqual(len(w.gallery.temporary), 1)
        self.assertEqual(w.gallery.temporary[0].task, 98)
        tab.sort.click()
        self.assertTrue(tab.oldest)
        w.switch(0)
        self.assertFalse(tab.pinned_value)

    def test_context_strip_edits_quotes_and_revision_thread(self):
        w = self.w
        doc = chat_test_inputs()
        append(doc, "image", "view", image=pixels(98))
        connect(doc, "view", "image", "model", "image")
        w.open_doc(doc)
        w.switch(2)
        c = w.chat
        c.commit([turn("user", "One"), turn("assistant", "Two"), turn("user", "Three")])
        c.field.setPlainText("Draft")
        c.context.click()
        self.assertIn("Draft", c.inspector.content.toPlainText())
        self.assertTrue(c.attachments.isVisible())
        c.attachments.disconnect_source("image")
        self.assertFalse(incoming(w.doc, node_by_id(w.doc, "model"), "image"))
        self.assertIsNotNone(node_by_id(w.doc, "view"))
        c.context.click()
        c.field.clear()
        c.quote(1)
        self.assertIn("> Two", c.field.toPlainText())
        with patch("nodeway.chat.edit_message", return_value="Updated"):
            c.edit(1, as_copy=True)
        self.assertEqual(c.turns[1]["variants"], ["Two", "Updated"])
        c.swipe(1, -1)
        with patch("nodeway.dialogs.ask", return_value="Branch"):
            c.revise(2)
        self.assertEqual(c.field.toPlainText(), "Three")
        self.assertEqual(len(c.turns), 2)
        self.assertEqual(c.turns[1]["index"], 0)
        self.assertEqual(len(w.store.conversations(doc["id"])["threads"]["main"]["turns"]), 3)
        self.assertFalse(w.running)
