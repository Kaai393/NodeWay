"""Use controllable HTTP doubles while exercising the real Qt job queue."""

import os
import unittest
from threading import Event
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QMessageBox

from nodeway.conversation import turn
from nodeway.metadata import read_metadata
from nodeway.model import WorkflowError, blank, connect, node_by_id
from nodeway.runs import RunQueue
from nodeway.storage import read_json, save_json
from nodeway.visuals import THEME
from nodeway.window import Window
from tests.helpers import append, chat_test_inputs, isolated, join_test_inputs
from tests.test_imaging import sample


def answer(text):
    return {"choices": [{"message": {"content": text}}]}


def llm_graph():
    doc = blank("Concurrent test")
    append(doc, "text", "input", text="private message")
    append(doc, "llm", "model", 390, 0)
    append(doc, "display", "output", 780, 0)
    connect(doc, "input", "text", "model", "user")
    connect(doc, "model", "reply", "output", "text")
    return doc


class TaskTests(unittest.TestCase):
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
        self.window.credentials = {"url": "https://example.org/v1", "Custom": "private API token"}
        self.gate = Event()
        self.confirm = patch.object(
            QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes
        )
        self.confirm.start()
        QTest.qWait(20)

    def wait_until(self, condition):
        for i in range(400):
            QTest.qWait(10)
            if condition():
                return
        self.fail("Background task did not settle in time")

    def tearDown(self):
        self.gate.set()
        self.window.queue.cancel_all()
        self.wait_until(lambda: not self.window.running)
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()
        self.confirm.stop()

    def test_moss_to_gallery_without_an_implicit_save(self):
        w = self.window
        doc = blank("Gallery job")
        append(doc, "text", "t", text="The sunrise")
        append(doc, "moss", "m", 390, 0, writeMetadata=True)
        append(doc, "display_image", "view", 760, 0)
        connect(doc, "t", "text", "m", "text")
        connect(doc, "m", "image", "view", "image")
        w.open_doc(doc)
        response = {"generations": [{"img": sample(), "seed": 726}]}
        with patch(
            "nodeway.horde.exchange", side_effect=[{"id": "demo"}, {"done": True}, response]
        ):
            w.run()
            self.wait_until(lambda: not w.running)
        self.assertEqual(w.queue.records[0].state, "Completed")
        value = w.gallery.entries(1)[0].value
        self.assertEqual(w.image_value("m"), value)
        self.assertEqual(w.image_value("view"), value)
        self.assertEqual(read_metadata(value)["prompt"], "The sunrise")
        self.assertFalse(list((self.store.root / "images").iterdir()))
        w.write_session()
        self.assertNotIn("data:image/", self.store.session_path.read_text())
        w.save_image("view")
        self.assertFalse(w.gallery.entries(1))
        self.assertIn("Seed: 726", read_metadata(w.gallery.entries(2)[0].load())["metadata"])

    def test_out_of_order_results_do_not_replace_a_newer_run(self):
        w = self.window
        w.open_doc(llm_graph())
        started = Event()

        def respond(*args, **kwargs):
            if not started.is_set():
                started.set()
                self.gate.wait(6)
                return answer("older")
            return answer("newer")

        with patch("nodeway.engine.exchange", side_effect=respond):
            w.run()
            self.wait_until(started.is_set)
            w.run()
            self.wait_until(lambda: len(w.queue.records) == 1)
            self.assertTrue(w.stack.isEnabled() and w.sidebar.isEnabled())
            self.assertEqual(node_by_id(w.doc, "output")["text"], "newer")
            self.gate.set()
            self.wait_until(lambda: not w.running)
        self.assertEqual(w.results["output"]["text"], "newer")
        self.assertEqual(w.queue.records[0].values["output"]["text"], "older")
        self.assertTrue(all(not job.credentials for job in w.queue.records))
        disk = w.queue.path.read_text()
        for hidden in ("private API token", "private message", "older", "newer", "example.org"):
            self.assertNotIn(hidden, disk)
        reopened = RunQueue(w)
        self.assertEqual(len(reopened.records), 2)
        self.assertIsNone(reopened.records[0].snapshot)
        reopened.clear()
        self.assertEqual(read_json(w.queue.path), [])

    def test_cancel_a_queued_request_never_submits_it(self):
        w = self.window
        w.open_doc(llm_graph())

        def respond(*args, **kwargs):
            self.gate.wait(6)
            return answer("ready")

        with patch("nodeway.engine.exchange", side_effect=respond) as api:
            for _ in range(3):
                w.run()
            self.wait_until(lambda: api.call_count == 2)
            self.assertEqual(
                [job.state for job in w.queue.active], ["Running", "Running", "Queued"]
            )
            queued = w.queue.active[2]
            w.queue.cancel(queued)
            self.assertFalse(queued.credentials)
            self.assertEqual(queued.state, "Cancelled")
            w.input_text("input", "I typed this during a task")
            self.gate.set()
            self.wait_until(lambda: not w.running)
            self.assertEqual(api.call_count, 2)
        self.assertNotIn("output", w.results)
        self.assertEqual(node_by_id(w.doc, "input")["text"], "I typed this during a task")
        self.assertTrue(w.tasks.isHidden())
        w.show_tasks()
        self.assertFalse(w.tasks.isWindow())
        QTest.qWait(35)
        self.assertEqual(w.tasks.table.topLevelItemCount(), 3)
        self.assertTrue(w.tasks.width() < 800 and w.tasks.height() < 600)
        self.assertTrue(w.save())
        w.tasks.restore()
        self.assertEqual(node_by_id(w.doc, "input")["text"], "private message")
        self.assertEqual(w.results["output"]["text"], "ready")

    def test_pause_resume_and_failure_do_not_block_the_next_run(self):
        w = self.window
        w.open_doc(llm_graph())
        w.queue.pause()
        with patch("nodeway.engine.exchange", side_effect=WorkflowError("Test refusal")) as api:
            w.run()
            self.assertTrue(w.running)
            self.assertFalse(api.called)
            w.open_doc(join_test_inputs())
            w.run()
            w.queue.pause()
            with self.assertLogs("nodeway.window", "ERROR"):
                self.wait_until(lambda: not w.running)
        self.assertEqual({job.state for job in w.queue.records}, {"Completed", "Failed"})
        self.assertEqual(w.results["out"]["text"], "A\n\nB")

    def test_parallel_conversations_and_saved_drafts(self):
        w = self.window
        w.open_doc(chat_test_inputs())
        w.switch(2)
        started = Event()

        def respond(*args, **kwargs):
            if args[3]["messages"][-1]["content"] == "First":
                started.set()
                self.gate.wait(6)
                return answer("First reply")
            return answer("Second reply")

        with patch("nodeway.engine.exchange", side_effect=respond):
            w.chat.field.setPlainText("First")
            w.chat.send()
            self.wait_until(started.is_set)
            w.chat.field.setPlainText("Draft one")
            w.chat.send()
            self.assertEqual(len(w.queue.active), 1)
            w.chat.change_thread("create", "Another")
            self.assertFalse(w.chat.busy or w.chat.turns)
            w.chat.field.setPlainText("Second")
            QTest.keyClick(w.chat.field, Qt.Key.Key_Return)
            self.wait_until(lambda: not w.chat.busy)
            self.assertEqual(w.chat.turns[-1]["variants"], ["Second reply"])
            self.gate.set()
            self.wait_until(lambda: not w.running)
        self.assertEqual(w.chat.turns[-1]["variants"], ["Second reply"])
        w.chat.change_thread("open", "main")
        self.assertEqual(w.chat.turns[-1]["variants"], ["First reply"])
        self.assertEqual(w.chat.field.toPlainText(), "Draft one")
        self.assertNotIn("Draft one", self.store.chat_path("chat").read_text())
        with patch("nodeway.dialogs.ask", return_value="Branch"):
            w.chat.new_thread(0)
        self.assertEqual(len(w.chat.turns), 1)
        w.chat.change_thread("rename", "Short branch")
        self.assertEqual(w.chat.thread_name, "Short branch")
        path = self.store.export_chat(w.chat.transcript_text())
        self.assertEqual(path.read_text(), "You:\nFirst")
        w.chat.change_thread("delete")
        self.assertEqual(len(self.store.conversations("chat")["threads"]), 2)

    def test_legacy_transcript_and_reply_after_switching_workflows(self):
        w = self.window
        save_json(self.store.chat_path("chat"), [turn("user", "Old"), turn("assistant", "Hi")])
        w.open_doc(chat_test_inputs())
        w.switch(2)

        def respond(*args, **kwargs):
            self.gate.wait(6)
            return answer("Not for another document")

        with patch("nodeway.engine.exchange", side_effect=respond):
            w.chat.field.setPlainText("New")
            w.chat.send()
            w.open_doc(blank("Unrelated"))
            self.gate.set()
            self.wait_until(lambda: not w.running)
        self.assertEqual(len(w.store.chat("chat")), 4)
        self.assertFalse(w.chat.turns or w.results)
        self.assertEqual(w.doc["name"], "Unrelated")
