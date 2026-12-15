import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QMessageBox, QPlainTextEdit

from nodeway.model import TITLES, node_by_id
from nodeway.storage import Store
from nodeway.visuals import THEME
from nodeway.window import Window


class Desktop(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")
        cls.app.setStyleSheet(THEME)

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        store = Store(Path(self.folder.name))
        store.load()
        self.window = Window(store)
        self.window.show()
        QTest.qWait(40)

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()
        self.folder.cleanup()

    def test_run_lite_and_undo(self):
        w = self.window
        self.assertEqual(len(w.view.cards), 4)
        field = w.view.cards["opening"].widget().findChild(QPlainTextEdit)
        field.setPlainText("A test scene.")
        w.run()
        for _ in range(100):
            QTest.qWait(10)
            if not w.running:
                break
        self.assertFalse(w.running)
        self.assertTrue(node_by_id(w.doc, "story")["text"].startswith("A test scene."))
        w.switch(1)
        self.assertEqual(len(w.lite.widget().findChildren(QPlainTextEdit)), 3)
        w.switch(0)
        w.delete_node("join")
        self.assertFalse(w.doc["links"])
        w.undo()
        self.assertEqual(len(w.doc["links"]), 3)
        self.assertTrue(w.save())
        self.assertFalse(w.dirty)

    def test_lite_switch_without_run(self):
        w = self.window
        w.switch(1)
        field = w.lite.widget().findChildren(QPlainTextEdit)[0]
        field.setPlainText("Edited in Lite")
        w.switch(0)
        text = w.view.cards["opening"].widget().findChild(QPlainTextEdit)
        self.assertEqual(text.toPlainText(), "Edited in Lite")

    def test_paste_image(self):
        from PyQt6.QtGui import QColor, QImage

        from nodeway.dialogs import image_pixmap

        w = self.window
        w.add_node("image")
        key = w.doc["nodes"][-1]["id"]
        image = QImage(10, 20, QImage.Format.Format_RGB32)
        image.fill(QColor("#b6ee77"))
        self.app.clipboard().setImage(image)
        w.load_image(key, True)
        QTest.qWait(20)
        data = node_by_id(w.doc, key)["image"]
        self.assertTrue(data.startswith("data:image/png;base64,"))
        self.assertEqual(image_pixmap(data).size(), image.size())
        self.app.clipboard().clear()

    def test_header_and_connection_drag(self):
        from PyQt6.QtCore import QPointF, Qt

        w = self.window
        v = w.view

        def drag(start, end):
            a, b = v.mapFromScene(start), v.mapFromScene(end)
            QTest.mousePress(v.viewport(), Qt.MouseButton.LeftButton, pos=a)
            QTest.mouseMove(v.viewport(), b, delay=10)
            QTest.mouseRelease(v.viewport(), Qt.MouseButton.LeftButton, pos=b)
            QTest.qWait(30)

        drag(QPointF(32, 20), QPointF(82, 70))
        self.assertAlmostEqual(w.doc["nodes"][0]["x"], 50, delta=2)
        w.disconnect("join", False, "a")
        QTest.qWait(25)
        self.assertEqual(len(w.doc["links"]), 2)
        drag(v.socket_pos("opening", True, "text"), v.socket_pos("join", False, "a"))
        self.assertEqual(len(w.doc["links"]), 3)

    def test_all_cards(self):
        w = self.window
        for kind in TITLES:
            w.add_node(kind)
            QTest.qWait(15)
        self.assertEqual(len(w.view.cards), 4 + len(TITLES))
        w.view.fit()
        for item in w.view.cards.values():
            self.assertGreater(item.widget().width(), 150)
        w.switch(2)
        self.assertEqual(w.stack.currentIndex(), 2)

    def wait_run(self):
        for _ in range(150):
            QTest.qWait(10)
            if not self.window.running:
                return
        self.fail("Run did not finish")

    @patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes)
    @patch("nodeway.engine.exchange")
    def test_chat_controls(self, api, _):
        w = self.window
        w.open_doc(w.store.library["chat"][0])
        w.credentials = {"url": "https://example.org/v1", "Custom": "test"}
        w.switch(2)
        api.side_effect = [
            {"choices": [{"message": {"content": item}}]} for item in ["One", "Two", "Three"]
        ]
        w.chat.field.setPlainText("Hello")
        QTest.keyClick(w.chat.field, Qt.Key.Key_Return)
        self.wait_run()
        self.assertEqual(w.chat.turns[-1]["variants"], ["One"])
        w.run(chat_only=True, retry=1)
        self.wait_run()
        self.assertEqual(w.chat.turns[-1]["variants"], ["One", "Two"])
        self.assertEqual(len(api.call_args.args[3]["messages"]), 2)
        w.chat.swipe(1, -1)
        with patch("nodeway.chat.edit_message", return_value="Edited"):
            w.chat.edit(1)
        w.chat.field.setPlainText("Next")
        w.chat.send()
        self.wait_run()
        messages = api.call_args.args[3]["messages"]
        self.assertEqual(messages[-2], {"role": "assistant", "content": "Edited"})
        self.assertEqual(w.store.chat("chat")[1]["index"], 0)
        self.assertEqual(w.store.chat("chat")[1]["variants"], ["Edited", "Two"])
        w.chat.remove(2)
        self.assertEqual(len(w.chat.turns), 3)
        w.chat.clear_chat()
        self.assertFalse(w.chat.turns)

    def test_async_model_picker(self):
        from nodeway.dialogs import ModelPicker

        with patch("nodeway.dialogs.fetch_models", return_value=["alpha", "beta"]):
            picker = ModelPicker(self.window, "", {})
            picker.start()
            for _ in range(80):
                QTest.qWait(5)
                if picker.fetch.isEnabled():
                    break
            self.assertEqual(picker.combo.count(), 2)
            picker.combo.setCurrentIndex(1)
            self.assertEqual(picker.combo.currentText(), "beta")
            picker.combo.hidePopup()

    @patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes)
    def test_stop_queued_job(self, _):
        w = self.window
        w.open_doc(w.store.library["illustrate"][0])
        with patch("nodeway.horde.exchange", return_value={"id": "abc-123"}) as api:
            w.run()
            for _ in range(60):
                QTest.qWait(5)
                if api.called:
                    break
            self.assertTrue(w.stop_button.isEnabled())
            w.cancel_run()
            self.wait_run()
            self.assertIn("cancelled", w.status.text())
            self.assertEqual(api.call_args.kwargs["method"], "DELETE")
        self.assertTrue(w.stack.isEnabled())


if __name__ == "__main__":
    unittest.main()
