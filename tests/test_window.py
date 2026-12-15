import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtWidgets import QApplication, QPlainTextEdit
from PyQt6.QtTest import QTest

from nodeway.storage import Store
from nodeway.visuals import THEME
from nodeway.window import Window
from nodeway.model import TITLES, node_by_id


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
        from PyQt6.QtCore import Qt, QPointF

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


if __name__ == "__main__":
    unittest.main()
