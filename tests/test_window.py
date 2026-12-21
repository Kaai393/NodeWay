import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QMessageBox, QPlainTextEdit

from nodeway.model import TITLES, node_by_id
from nodeway.visuals import THEME
from nodeway.window import Window
from tests.helpers import (
    chat_test_inputs,
    isolated,
    join_test_inputs,
    request_test_inputs,
)


class Desktop(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")
        cls.app.setStyleSheet(THEME)

    def setUp(self):
        self.window = Window(isolated(self))
        self.window.show()
        QTest.qWait(40)

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()

    def test_run_lite_and_undo(self):
        w = self.window
        w.open_doc(join_test_inputs())
        QTest.qWait(30)
        self.assertEqual(len(w.view.cards), 4)
        field = w.view.cards["left"].widget().findChild(QPlainTextEdit)
        field.setPlainText("A test scene.")
        w.run()
        for _ in range(100):
            QTest.qWait(10)
            if not w.running:
                break
        self.assertFalse(w.running)
        self.assertTrue(node_by_id(w.doc, "out")["text"].startswith("A test scene."))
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
        w.open_doc(join_test_inputs())
        QTest.qWait(30)
        w.switch(1)
        field = w.lite.widget().findChildren(QPlainTextEdit)[0]
        field.setPlainText("Edited in Lite")
        w.switch(0)
        text = w.view.cards["left"].widget().findChild(QPlainTextEdit)
        self.assertEqual(text.toPlainText(), "Edited in Lite")

    def test_read_and_save_text_nodes(self):
        from PyQt6.QtWidgets import QPushButton

        w = self.window
        w.add_node("read_text")
        w.add_node("save_text")
        QTest.qWait(20)
        keys = {n["kind"]: n["id"] for n in w.doc["nodes"]}
        # Both cards offer a usable surface without any file chosen yet.
        read_card = w.view.cards[keys["read_text"]].widget()
        choose = next(
            b for b in read_card.findChildren(QPushButton) if b.text().strip() == "Choose file…"
        )
        self.assertTrue(choose.isEnabled())
        self.assertNotIn("text", w.results)
        # Loading through the dialog embeds the file's contents in the node.
        with patch("nodeway.dialogs.text_data", return_value="Loaded draft."):
            w.load_text(keys["read_text"])
        QTest.qWait(20)
        self.assertEqual(node_by_id(w.doc, keys["read_text"])["text"], "Loaded draft.")
        # The card rebuilt with the patch; its preview shows the file.
        preview = w.view.cards[keys["read_text"]].widget().findChild(QPlainTextEdit)
        self.assertEqual(preview.toPlainText(), "Loaded draft.")
        # The saved node writes through the run queue like Save Image.
        w.wire(keys["read_text"], "text", keys["save_text"], "text")
        w.run()
        for _ in range(100):
            QTest.qWait(10)
            if not w.running:
                break
        self.assertFalse(w.running)
        self.assertEqual(w.results[keys["save_text"]]["text"], "Loaded draft.")
        filename = w.results[keys["save_text"]]["filename"]
        self.assertTrue((w.store.root / "exports" / filename).exists())
        w.switch(1)
        lite = w.lite.widget()
        buttons = [b.text().strip() for b in lite.findChildren(QPushButton)]
        self.assertIn("Choose file", buttons)
        # Both new nodes appear in Lite with their own panels.
        self.assertEqual(len(lite.findChildren(QPlainTextEdit)), 2)
        w.switch(0)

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

    def test_file_import_and_read_only_output(self):
        from PyQt6.QtGui import QImage
        from PyQt6.QtWidgets import QFileDialog

        from nodeway.images import decode

        w = self.window
        path = w.store.root / "test.png"
        image = QImage(80, 160, QImage.Format.Format_RGB32)
        image.fill(0x1133FF)
        self.assertTrue(image.save(str(path)))
        before = path.read_bytes()
        w.add_node("image")
        source = w.doc["nodes"][0]["id"]
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(path), "")):
            w.load_image(source)
        w.patch(source, {"resize": True, "resizePixels": 40})
        w.add_node("display_image")
        target = w.doc["nodes"][-1]["id"]
        w.wire(source, "image", target, "image")
        QTest.qWait(30)
        w.run()
        self.wait_run()
        self.assertEqual(decode(w.image_value(target)).height(), 40)
        self.assertEqual(path.read_bytes(), before)
        self.assertFalse(list((w.store.root / "images").iterdir()))
        w.patch(source, {"resize": False})
        self.assertEqual(decode(w.image_value(source)).height(), 160)

    def test_header_and_connection_drag(self):
        from PyQt6.QtCore import QPointF, Qt

        w = self.window
        w.open_doc(join_test_inputs())
        QTest.qWait(30)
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
        drag(v.socket_pos("left", True, "text"), v.socket_pos("join", False, "a"))
        self.assertEqual(len(w.doc["links"]), 3)

    def test_all_cards(self):
        w = self.window
        for kind in TITLES:
            w.add_node(kind)
            QTest.qWait(15)
        self.assertEqual(len(w.view.cards), len(TITLES))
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
        w.open_doc(chat_test_inputs())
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

    def test_blank_palette_and_shared_toggle(self):
        from PyQt6.QtWidgets import QCheckBox

        w = self.window
        self.assertFalse(w.dirty or w.store.library or w.view.cards)
        w.focus_palette()
        w.node_search.setText("text input")
        QTest.keyClick(w.node_search, Qt.Key.Key_Return)
        QTest.qWait(20)
        key = w.doc["nodes"][0]["id"]
        card = w.view.cards[key].widget()
        card.findChild(QPlainTextEdit).setPlainText("{A|B}")
        card.findChild(QCheckBox).click()
        self.assertTrue(w.doc["nodes"][0]["dynamicPrompts"])
        w.switch(1)
        toggle = w.lite.widget().findChild(QCheckBox)
        self.assertTrue(toggle.isChecked())
        w.run()
        self.wait_run()
        self.assertIn(w.results[key]["text"], ("A", "B"))
        self.assertEqual(w.doc["nodes"][0]["text"], "{A|B}")
        w.lite.widget().findChild(QCheckBox).click()
        w.switch(0)
        self.assertFalse(w.view.cards[key].widget().findChild(QCheckBox).isChecked())

    def test_resize_controls_and_preview_in_lite(self):
        from PyQt6.QtGui import QImage

        from nodeway.controls import ResizeControl

        w = self.window
        w.add_node("image")
        key = w.doc["nodes"][0]["id"]
        picture = QImage(400, 200, QImage.Format.Format_RGB32)
        picture.fill(0)
        self.app.clipboard().setImage(picture)
        self.addCleanup(self.app.clipboard().clear)
        w.load_image(key, True)
        QTest.qWait(40)
        control = w.view.cards[key].widget().findChild(ResizeControl)
        control.toggle.click()
        control.mode.setCurrentIndex(1)
        control.pixels.setValue(125)
        self.assertIn("250 × 125", control.info.text())
        w.switch(1)
        lite = w.lite.widget().findChild(ResizeControl)
        self.assertEqual(lite.pixels.value(), 125)
        lite.mode.setCurrentIndex(2)
        lite.mp.setValue(0.02)
        self.assertIn("200 × 100", lite.info.text())
        w.copy_image(key)
        self.assertEqual(self.app.clipboard().image().width(), 200)
        w.save_image(key)
        self.assertEqual(len(list((w.store.root / "images").glob("*.png"))), 1)

    def test_swapping_size_and_preset_copy(self):
        from PyQt6.QtWidgets import QComboBox, QPushButton

        from nodeway.controls import SizeControl

        w = self.window
        w.add_node("size")
        key = w.doc["nodes"][0]["id"]
        w.patch(key, {"width": 1184, "height": 896})
        QTest.qWait(45)
        widget = w.view.cards[key].widget().findChild(SizeControl)
        self.assertIn("1184", widget.findChild(QComboBox).currentText())
        widget.findChild(QPushButton).click()
        QTest.qWait(20)
        self.assertEqual(w.doc["nodes"][0]["width"], 896)
        self.assertTrue(w.save())
        with patch("nodeway.dialogs.ask", return_value="Template"):
            self.assertTrue(w.save(copy=True, preset=True))
        preset = next(k for k, (_, is_preset, _) in w.store.library.items() if is_preset)
        w.select_library(w.list.by_key[preset])
        self.assertNotEqual(w.doc["id"], preset)
        self.assertEqual(w.doc["nodes"], w.store.library[preset][0]["nodes"])

    @patch("nodeway.chat.request_settings", return_value={"model": "test-model"})
    @patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No)
    def test_chat_setup_and_declined_send_keep_draft(self, _, __):
        w = self.window
        w.switch(2)
        self.assertFalse(w.chat.ready)
        w.chat.connect_model()
        self.assertTrue(w.chat.ready)
        self.assertFalse(w.store.library)
        w.credentials = {"url": "https://example.org/v1"}
        w.chat.field.setPlainText("Unsent")
        w.chat.send()
        self.assertFalse(w.chat.turns or w.running)
        self.assertEqual(w.chat.field.toPlainText(), "Unsent")
        w.switch(0)
        w.undo()
        self.assertFalse(w.doc["nodes"])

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
        w.open_doc(request_test_inputs())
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
