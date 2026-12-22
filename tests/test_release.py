"""NodeWay 1.6: exercise real Qt controls and the shared workflow execution path."""

import os
import unittest
from copy import deepcopy
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import QPoint, QPointF, Qt
from PyQt6.QtGui import QContextMenuEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QMessageBox

from nodeway.conversation import history, send_branch, turn
from nodeway.engine import execute
from nodeway.gallery import Gallery
from nodeway.model import (
    TITLES,
    WorkflowError,
    blank,
    connect,
    incoming,
    node_by_id,
    validate,
)
from nodeway.radial import GROUPS
from nodeway.runs import compatible
from nodeway.visuals import THEME
from nodeway.window import Window
from tests.helpers import append, chat_test_inputs, isolated, join_test_inputs
from tests.test_imaging import sample


class ReleaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")
        cls.app.setStyleSheet(THEME)

    def setUp(self):
        self.w = Window(isolated(self))
        self.w.resize(800, 550)
        self.w.show()
        self.w.activateWindow()
        QTest.qWait(30)

    def wait(self):
        for _ in range(250):
            QTest.qWait(10)
            if not self.w.running:
                return
        self.fail("Task timeout")

    def tearDown(self):
        self.w.queue.cancel_all()
        self.wait()
        self.w.close()
        self.w.deleteLater()
        self.app.processEvents()

    def test_menu_has_each_node_once_and_honors_original_scene_location(self):
        w, wheel = self.w, self.w.wheel
        kinds = [k for _, _, group in GROUPS for k in group]
        self.assertCountEqual(TITLES.keys(), kinds)
        w.view.zoom(1.7)
        pt = QPoint(9, 23)
        scene = w.view.mapToScene(pt)
        view = w.view.viewport()
        event = QContextMenuEvent(QContextMenuEvent.Reason.Mouse, pt, view.mapToGlobal(pt))
        QApplication.sendEvent(view, event)
        self.assertTrue(wheel.isVisible())
        self.assertTrue(wheel.screen().availableGeometry().contains(wheel.geometry()))
        QTest.keyClick(wheel, Qt.Key.Key_1)
        self.assertEqual(wheel.stack[-1][0], "Nodes")
        QTest.mouseClick(wheel.petals[1], Qt.MouseButton.LeftButton)
        self.assertEqual(wheel.stack[-1][0], "Text tools")
        QTest.mouseClick(wheel.hub, Qt.MouseButton.LeftButton)
        QTest.mouseClick(wheel.petals[2], Qt.MouseButton.LeftButton)
        self.assertEqual(wheel.stack[-1][0], "Lines")
        QTest.mouseClick(wheel.hub, Qt.MouseButton.LeftButton)
        QTest.mouseClick(wheel.petals[3], Qt.MouseButton.LeftButton)
        self.assertEqual(wheel.stack[-1][0], "Stats & compare")
        QTest.mouseClick(wheel.hub, Qt.MouseButton.LeftButton)
        QTest.mouseClick(wheel.petals[4], Qt.MouseButton.LeftButton)
        self.assertEqual(wheel.stack[-1][0], "Chat & models")
        QTest.mouseClick(wheel.hub, Qt.MouseButton.LeftButton)
        QTest.keyClick(wheel, Qt.Key.Key_1)
        QTest.keyClick(wheel, Qt.Key.Key_3)  # Combine is third in the eight-petal Text ring
        QTest.qWait(30)
        node = w.doc["nodes"][0]
        self.assertEqual(
            (node["kind"], node["x"], node["y"]), ("combine", round(scene.x()), round(scene.y()))
        )
        self.assertFalse(wheel.isVisible())
        w.node_menu(node["id"], w.mapToGlobal(QPoint(799, 548)))
        self.assertTrue(wheel.screen().availableGeometry().contains(wheel.geometry()))
        wheel.pick(2)
        self.assertTrue(w.doc["nodes"][0]["lite"])
        w.add_menu(w.mapToGlobal(pt), None)
        QTest.keyClick(wheel, Qt.Key.Key_Escape)
        self.assertFalse(wheel.isVisible())
        self.assertEqual(len(w.doc["nodes"]), 1)

    def test_select_group_drag_undo_and_restore(self):
        w = self.w
        doc = join_test_inputs()
        w.open_doc(doc)
        QTest.qWait(30)
        viewport = w.view.viewport()
        for key in ["left", "right"]:
            pt = w.view.mapFromScene(w.view.cards[key].pos() + QPointF(18, 19))
            QTest.mouseClick(
                viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ControlModifier, pt
            )
        self.assertEqual(w.view.marked, {"left", "right"})
        w.node_menu("right", viewport.mapToGlobal(pt))
        w.wheel.pick(6)
        with patch("nodeway.dialogs.ask", return_value="Sources"):
            w.wheel.pick(0)
        QTest.qWait(45)
        grouped = deepcopy(w.doc)
        self.assertEqual(
            node_by_id(grouped, "left")["group"], node_by_id(grouped, "right")["group"]
        )
        self.assertTrue(compatible(grouped, doc))
        self.assertTrue(w.save())
        w.view.select(None)
        destination = pt + QPoint(25, -20)
        QTest.mousePress(viewport, Qt.MouseButton.LeftButton, pos=pt)
        QTest.mouseMove(viewport, destination, 20)
        QTest.mouseRelease(viewport, Qt.MouseButton.LeftButton, pos=destination)
        a, b = (node_by_id(w.doc, key) for key in ("left", "right"))
        self.assertNotEqual(a["x"], 0)
        self.assertEqual((a["x"], a["y"] + 300), (b["x"], b["y"]))
        self.assertEqual(w.doc["links"], doc["links"])
        w.undo()
        self.assertEqual(w.doc, grouped)
        w.store.load()
        self.assertEqual(w.store.library[doc["id"]][0], grouped)
        w.assign_group(None)
        self.assertEqual(w.doc, doc)
        grouped["nodes"][0]["group"] = {"id": "bad id", "name": "Not valid"}
        with self.assertRaises(WorkflowError):
            validate(grouped)

    def test_tasks_are_docked_filterable_and_independent_of_tab(self):
        w = self.w
        w.open_doc(join_test_inputs())
        self.assertTrue(w.tasks.isHidden())
        QTest.keyClick(w, Qt.Key.Key_J, Qt.KeyboardModifier.ControlModifier)
        QTest.qWait(30)
        self.assertTrue(w.tasks.isVisible() and w.sidebar.isHidden())
        self.assertFalse(w.tasks.isWindow())
        w.tasks.pause_btn.click()
        w.run()
        self.assertEqual(w.tasks.current().state, "Queued")
        w.tasks.filter.setCurrentIndex(1)
        w.tasks.cancel_btn.click()
        self.assertFalse(w.running)
        self.assertEqual(w.tasks.table.topLevelItemCount(), 0)
        w.tasks.filter.setCurrentIndex(2)
        w.tasks.inspect_btn.click()
        self.assertTrue(w.tasks.details.isVisible())
        self.assertIn("Cancelled", w.tasks.details.toPlainText())
        self.assertIsNone(QApplication.activeModalWidget())
        for tab, page in enumerate((w.view, w.lite, w.chat, w.gallery_tab)):
            w.tabs[tab].click()
            QTest.qWait(25)
            self.assertIs(w.stack.currentWidget(), page)
            self.assertLessEqual(w.width(), 800)
            self.assertTrue(w.tasks.isVisible())
            self.assertTrue(w.rect().contains(w.tasks.geometry()))
            self.assertTrue(w.top.rect().contains(w.tabs[tab].geometry()))
        w.tasks.clear_btn.click()
        self.assertEqual(w.queue.records, [])
        w.tasks.hide_btn.click()
        self.assertTrue(w.sidebar.isVisible() and w.tasks.isHidden())
        self.assertFalse(w.tasks.timer.isActive())

    def test_gallery_same_pixels_filter_reuse_and_forget(self):
        w = self.w
        value = sample()
        w.gallery.record([("Sky", value), ("Echo", value)], {})
        QTest.keyClick(w, Qt.Key.Key_G, Qt.KeyboardModifier.ControlModifier)
        QTest.qWait(35)
        tab = w.gallery_tab
        self.assertTrue(tab.isVisible())
        tab.search.setText("sky")
        self.assertEqual(tab.grid.count(), 1)
        tab.action("save")
        self.assertEqual(w.gallery.temporary[0].title, "Echo")
        self.assertEqual(w.gallery.entries(2)[0].title, "Sky")
        tab.search.clear()
        tab.step(1)
        self.assertEqual(tab.grid.currentItem().picture.title, "Echo")
        w.switch(0)
        self.assertFalse(tab.value)
        w.switch(3)
        self.assertEqual(tab.grid.currentItem().picture.title, "Echo")
        tab.action("forget")
        self.assertFalse(w.gallery.temporary)
        self.assertEqual(len(Gallery(w).entries()), 1)
        self.assertFalse(tab.actions["forget"].isEnabled())
        tab.action("use")
        self.assertEqual(w.doc["nodes"][-1]["image"], value)
        self.assertEqual(w.mode, 0)

    def test_local_chat_uses_only_its_branch_and_retry_prefix(self):
        w = self.w
        doc = blank()
        append(doc, "llm", "unrelated")
        w.open_doc(doc)
        w.switch(2)
        w.chat.local_route()
        self.assertTrue(w.chat.ready)
        self.assertEqual(
            {n["kind"] for n in send_branch(w.doc)}, {"return", "combine", "chat_input"}
        )
        with (
            patch("nodeway.engine.exchange") as api,
            patch.object(QMessageBox, "question") as confirm,
        ):
            for msg in ("  First\nline ", "Another"):
                w.chat.field.setPlainText(msg)
                w.chat.send()
                self.wait()
                self.assertEqual(w.chat.turns[-1]["variants"][0], "“" + msg + "”")
            w.run(chat_only=True, retry=1)
            self.wait()
        self.assertEqual(w.chat.turns[1]["variants"], ["“  First\nline ”"] * 2)
        self.assertEqual(len(w.chat.turns), 4)
        self.assertFalse(api.called or confirm.called)
        self.assertNotIn("unrelated", w.results)
        self.assertEqual(w.store.chat(w.doc["id"]), w.chat.turns)
        source = next(n for n in w.doc["nodes"] if n["kind"] == "chat_input")
        w.chat.reveal(source["id"])
        self.assertEqual(w.mode, 0)
        self.assertEqual(w.view.selected, source["id"])

    def test_send_does_not_swallow_unwired_messages_but_editor_run_can_return_text(self):
        w = self.w
        doc = blank()
        append(doc, "text", "source", text="constant")
        append(doc, "return", "output", x=400)
        append(doc, "history", "disconnected", y=300)
        connect(doc, "source", "text", "output", "text")
        w.open_doc(doc)
        w.switch(2)
        self.assertFalse(w.chat.ready)
        w.chat.field.setPlainText("Keep this")
        with self.assertLogs("nodeway.window", "ERROR"):
            w.run(chat_only=True, user_message="Keep this")
        self.assertEqual(w.chat.field.toPlainText(), "Keep this")
        self.assertFalse(w.chat.turns or w.running)
        with self.assertRaises(WorkflowError):
            execute(doc, chat_only=True)
        self.assertEqual(execute(doc)[1]["output"]["text"], "constant")

    def test_repair_attaches_real_history_and_preserves_other_inputs(self):
        w = self.w
        doc = chat_test_inputs()
        doc["nodes"] = [n for n in doc["nodes"] if n["id"] != "history"]
        doc["links"] = [e for e in doc["links"] if e["from"] != "history"]
        before = deepcopy(doc["links"])
        w.open_doc(doc)
        w.switch(2)
        self.assertFalse(w.chat.ready)
        w.chat.repair_history()
        w.chat.repair_history()
        self.assertTrue(w.chat.ready)
        self.assertEqual(w.doc["links"][:-1], before)
        wire = incoming(w.doc, node_by_id(w.doc, "model"), "history")
        self.assertEqual(node_by_id(w.doc, wire["from"])["kind"], "history")
        w.credentials = {"url": "https://example.org/v1"}
        with (
            patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes),
            patch(
                "nodeway.engine.exchange",
                return_value={"choices": [{"message": {"content": "Seen"}}]},
            ) as api,
        ):
            w.chat.field.setPlainText("Question")
            w.chat.send()
            self.wait()
        self.assertEqual(
            api.call_args.args[3]["messages"],
            [{"role": "system", "content": "system"}, {"role": "user", "content": "Question"}],
        )
        self.assertEqual(history(w.chat.turns)[-1]["content"], "Seen")

    def test_thread_sidebar_and_search_do_not_truncate_the_actual_history(self):
        w = self.w
        w.open_doc(chat_test_inputs())
        w.switch(2)
        turns = [turn("user" if i % 2 == 0 else "assistant", f"Message {i:02d}") for i in range(64)]
        self.assertTrue(w.chat.commit(turns))
        self.assertEqual(len(w.chat.panels), 48)
        w.chat.search.setText("Message 00")
        self.assertEqual(len(w.chat.panels), 1)
        w.chat.search.clear()
        w.chat.older()
        self.assertEqual(len(w.chat.panels), 64)
        w.chat.field.setPlainText("Kept draft")
        w.chat.change_thread("create", "New thread")
        self.assertEqual(w.thread_panel.list.count(), 2)
        w.thread_panel.search.setText("Conversation")
        self.assertEqual(w.thread_panel.list.count(), 1)
        w.thread_panel.open(w.thread_panel.list.item(0))
        self.assertEqual(w.chat.turns, turns)
        self.assertEqual(w.chat.field.toPlainText(), "Kept draft")
        self.assertEqual(len(history(w.chat.turns)), 64)
