import os
import unittest
from io import BytesIO
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image
from PyQt6.QtCore import QMimeData, Qt, QTimer
from PyQt6.QtGui import QImage
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QPlainTextEdit, QPushButton

from nodeway import dialogs
from nodeway.gallery import Gallery
from nodeway.images import (
    copy_pixels,
    data_url,
    decode,
    encode,
    image_bytes,
    save_images,
)
from nodeway.metadata import read_metadata
from nodeway.model import blank, connect, incoming, node_by_id, wired_images
from nodeway.visuals import THEME
from nodeway.window import Window
from tests.helpers import append, chat_test_inputs, isolated
from tests.test_imaging import annotated, sample


class GalleryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")
        cls.app.setStyleSheet(THEME)

    def setUp(self):
        self.window = Window(isolated(self))
        self.window.resize(800, 550)
        self.window.show()
        self.clipboard = self.app.clipboard()
        QTest.qWait(30)

    def tearDown(self):
        self.clipboard.clear()
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()

    def test_fullscreen_copy_is_not_a_thumbnail_or_resized_wire(self):
        w = self.window
        image = QImage(1520, 918, QImage.Format.Format_RGB32)
        image.fill(0xC5028D)
        doc = blank()
        append(doc, "image", "source", image=encode(image), resize=True, resizePixels=128)
        w.open_doc(doc)
        self.assertEqual(decode(w.image_value("source")).width(), 128)

        def copy_it():
            modal = QApplication.activeModalWidget()
            QTest.keyClick(modal, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
            modal.reject()

        QTimer.singleShot(80, copy_it)
        w.preview_image("source")
        self.assertEqual(self.clipboard.image().size(), image.size())
        self.assertTrue(self.clipboard.mimeData().hasFormat("image/png"))
        w.add_node("image")
        QTest.qWait(35)
        QTest.keyClick(w.view, Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(decode(w.doc["nodes"][-1]["image"]).size(), image.size())

    def test_webp_copy_preserves_full_dimensions_without_exif(self):
        raw = BytesIO()
        exif = Image.Exif()
        exif[270] = "Private caption"
        Image.new("RGBA", (1100, 720), (36, 49, 74, 115)).save(
            raw, format="WEBP", exif=exif, lossless=True
        )
        value = data_url(raw.getvalue(), "webp")
        self.assertIn("Private caption", read_metadata(value)["metadata"])
        copy_pixels(self.clipboard, value)
        self.assertEqual(self.clipboard.image().size(), decode(value).size())
        self.assertEqual(self.clipboard.image().pixelColor(0, 0), decode(value).pixelColor(0, 0))
        copied = data_url(bytes(self.clipboard.mimeData().data("image/png")))
        self.assertFalse(any(read_metadata(copied).values()))

    def test_generation_availability_and_model_specific_reset(self):
        statuses = []

        def probe():
            form = QApplication.activeModalWidget()
            checker = form.findChild(dialogs.WorkerCheck)
            checker.check.click()

            def complete():
                if not checker.check.isEnabled():
                    QTimer.singleShot(10, complete)
                    return
                statuses.append(checker.status.text())
                next(
                    b for b in form.findChildren(QPushButton) if "Restore defaults" in b.text()
                ).click()
                form.accept()

            QTimer.singleShot(20, complete)

        node = append(blank(), "moss", "model", steps=50, cfg=7, useAnonymous=False)
        with patch(
            "nodeway.horde.exchange", return_value=[{"name": "MOSS-Image-SFT", "count": 0}]
        ) as api:
            QTimer.singleShot(45, probe)
            values = dialogs.generation_settings(self.window, node)
        self.assertIn("No workers online", statuses[0])
        self.assertEqual((values["steps"], values["cfg"], values["useAnonymous"]), (25, 2.5, True))
        self.assertEqual(len(api.call_args.args), 3)
        self.assertEqual(set(api.call_args.args[2]), {"Client-Agent"})
        self.assertTrue(api.call_args.args[0].endswith("/status/models?type=image"))

    def test_compressed_clipboard_metadata_and_in_editor_nodes(self):
        w = self.window
        value = annotated(parameters="Coast\nNegative prompt: frost\nSteps: 35")
        m = QMimeData()
        m.setData("image/png", image_bytes(value)[0])
        self.clipboard.setMimeData(m)
        w.add_node("image")
        key = w.doc["nodes"][0]["id"]
        w.load_image(key, True)
        self.assertEqual(read_metadata(node_by_id(w.doc, key)["image"])["prompt"], "Coast")
        w.add_node("read_metadata")
        target = w.doc["nodes"][-1]["id"]
        w.wire(key, "image", target, "image")
        w.run()
        for _ in range(100):
            QTest.qWait(10)
            if not w.running:
                break
        QTest.qWait(30)
        field = w.view.cards[target].widget().findChild(QPlainTextEdit)
        self.assertIn("Coast", field.toPlainText())
        w.switch(1)
        self.assertIn("frost", w.lite.widget().findChildren(QPlainTextEdit)[-1].toPlainText())

    def test_gallery_saved_and_temporary_reuse(self):
        w = self.window
        root = w.store.root
        a, b = sample(), sample(155)
        w.gallery.record([("First", a)], {})
        self.assertEqual(len(w.gallery.entries()), 1)
        self.assertFalse(list((root / "images").iterdir()))
        name = save_images(root, {"key": b})["key"]
        w.gallery.record([("Second", b)], {"save": {"image": b, "filename": name}})
        self.assertEqual(len(w.gallery.entries()), 2)
        self.assertEqual(len(Gallery(w).entries()), 1)
        w.show_gallery()
        QTest.qWait(50)
        tab = w.gallery_tab
        self.assertIs(w.stack.currentWidget(), tab)
        self.assertFalse(tab.isWindow())
        self.assertLess(tab.width(), 800)
        self.assertLess(tab.height(), 600)
        tab.filter.setCurrentIndex(1)
        self.assertEqual(tab.value, a)
        tab.action("copy")
        self.assertEqual(self.clipboard.image().size(), decode(a).size())
        tab.action("save")
        self.assertEqual(len(w.gallery.entries(1)), 0)
        self.assertEqual(len(w.gallery.entries(2)), 2)
        tab.filter.setCurrentIndex(2)
        self.assertFalse(tab.actions["save"].isEnabled())
        tab.action("use")
        self.assertIs(w.stack.currentWidget(), w.view)
        self.assertEqual(w.doc["nodes"][-1]["kind"], "image")
        self.assertTrue(w.doc["nodes"][-1]["image"])
        w.gallery.discard()
        self.assertEqual(len(w.gallery.entries()), 2)

    def test_chat_paste_and_system_use_real_graph_nodes(self):
        w = self.window
        w.open_doc(chat_test_inputs())
        w.switch(2)
        for i in range(5):
            self.clipboard.setImage(decode(sample(34 + i)))
            QTest.keyClick(w.chat.field, Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier)
            QTest.qWait(20)
        model = node_by_id(w.doc, "model")
        self.assertEqual(model["imageCount"], 5)
        self.assertEqual(len(wired_images(w.doc, model)), 5)
        with self.assertLogs("nodeway.window", "ERROR"):
            w.chat.attach_image(True)
        with patch.object(dialogs.Form, "exec", return_value=1):
            w.chat.edit_system()
        self.assertEqual(incoming(w.doc, model, "system")["from"], "persona")
        w.switch(0)
        QTest.qWait(40)
        card = w.view.cards["model"].widget()
        self.assertIn((False, "image5"), card.sockets)
        buttons = {b.accessibleName(): b for b in card.findChildren(QPushButton)}
        self.assertFalse(buttons["Add image input"].isEnabled())
        self.assertFalse(buttons["Remove last unwired image input"].isEnabled())
        buttons["After text"].click()
        self.assertTrue(node_by_id(w.doc, "model")["imagesFirst"])

    def test_covered_socket_is_neither_visible_nor_clickable(self):
        w = self.window
        doc = blank()
        append(doc, "image", "source", -430, 0)
        append(doc, "display_image", "under", 0, 0)
        append(doc, "text", "cover", -150, -18)
        connect(doc, "source", "image", "under", "image")
        w.open_doc(doc)
        w.view.resetTransform()
        w.view.centerOn(0, 80)
        QTest.qWait(40)
        socket = ("under", False, "image")
        pos = w.view.socket_pos(*socket)
        point = w.view.mapFromScene(pos)

        def orange_at_dot():
            color = w.view.viewport().grab().toImage().pixelColor(point)
            return color.red() > 200 and color.green() < 180

        self.assertIsNone(w.view.socket_at(pos))
        self.assertFalse(orange_at_dot())
        w.view.select("under")
        self.assertEqual(w.view.socket_at(pos), socket)
        self.assertTrue(orange_at_dot())
        w.view.select("cover")
        w.view.rebuild()
        self.assertIsNone(w.view.socket_at(pos))
        self.assertFalse(orange_at_dot())
