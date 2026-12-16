"""Local grading and real Editor, Lite and Chat interactions at laptop size."""

import os
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor, QImage
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QDialogButtonBox, QMessageBox, QPushButton

from nodeway.adjustments import AdjustmentDialog, edit_adjustments
from nodeway.engine import execute
from nodeway.images import decode, encode
from nodeway.model import (
    ADJUSTMENTS,
    WorkflowError,
    blank,
    connect,
    node_by_id,
    validate,
)
from nodeway.postprocessing import adjusted_image, process_image
from nodeway.visuals import THEME
from nodeway.window import Window
from tests.helpers import append, isolated


def photo():
    img = QImage(51, 51, QImage.Format.Format_ARGB32)
    for y in range(51):
        for x in range(51):
            img.setPixelColor(x, y, QColor(x * 4, y * 4, 2 * (x + y), 5 * y))
    for x in range(23, 28):
        for y in range(23, 28):
            img.setPixelColor(x, y, QColor(250, 245, 255, 218))
    return img


def source_graph():
    graph = blank("Local adjustments")
    append(graph, "image", "source", image=encode(photo()))
    append(graph, "postprocessing", "grade", 430)
    append(graph, "display_image", "view", 860)
    connect(graph, "source", "image", "grade", "image")
    connect(graph, "grade", "image", "view", "image")
    return graph


class Grading(unittest.TestCase):
    def test_every_control_changes_pixels_without_resizing_or_changing_alpha(self):
        img = photo()
        original = encode(img)
        self.assertEqual(process_image(original, {}), original)
        self.assertEqual(process_image(original, {k: 0 for k in ADJUSTMENTS}), original)
        for name, (_, _, high) in ADJUSTMENTS.items():
            with self.subTest(control=name):
                result = decode(process_image(original, {name: high}))
                self.assertEqual(result.size(), img.size())
                self.assertNotEqual(result, img)
                for x, y in [(0, 0), (15, 7), (25, 25), (50, 50)]:
                    self.assertEqual(result.pixelColor(x, y).alpha(), img.pixelColor(x, y).alpha())
        self.assertEqual(encode(img), original)

    def test_hue_tonal_masks_grayscale_and_bloom(self):
        img = QImage(2, 2, QImage.Format.Format_RGB32)
        img.fill(QColor("red"))
        self.assertEqual(adjusted_image(img, {"hue": 120}).pixelColor(0, 0).name(), "#00ff00")
        gray = adjusted_image(img, {"saturation": -100}).pixelColor(0, 0)
        self.assertEqual(gray.red(), gray.green())
        self.assertEqual(gray.green(), gray.blue())
        source = photo()
        shadows = adjusted_image(source, {"shadows": 75})
        self.assertGreater(shadows.pixelColor(5, 5).red(), source.pixelColor(5, 5).red())
        self.assertEqual(shadows.pixelColor(25, 25), source.pixelColor(25, 25))
        lights = adjusted_image(source, {"highlights": -50})
        self.assertLess(lights.pixelColor(25, 25).red(), source.pixelColor(25, 25).red())
        self.assertEqual(lights.pixelColor(5, 5), source.pixelColor(5, 5))
        bloom = adjusted_image(source, {"bloom": 100})
        self.assertGreater(bloom.pixelColor(22, 25).red(), source.pixelColor(22, 25).red())

    def test_persistence_save_and_no_remote_work_or_cached_pixels(self):
        store = isolated(self)
        graph = source_graph()
        settings = {"brightness": -12, "temperature": 16, "vibrance": 22, "hdr": 40, "bloom": 23}
        node_by_id(graph, "grade")["adjustments"] = settings
        append(graph, "save_image", "file", 1100)
        connect(graph, "grade", "image", "file", "image")
        store.write(graph)
        store.load()
        graph = store.library[graph["id"]][0]
        self.assertEqual(node_by_id(graph, "grade")["adjustments"], settings)
        request, generate = Mock(), Mock()
        saved, out = execute(graph, root=store.root, request=request, generate=generate)
        self.assertEqual(out["grade"], out["view"])
        self.assertNotEqual(out["grade"]["image"], out["source"]["image"])
        self.assertNotIn("image", node_by_id(saved, "grade"))
        path = store.root / "images" / out["file"]["filename"]
        self.assertEqual(QImage(str(path)), decode(out["grade"]["image"]))
        request.assert_not_called()
        generate.assert_not_called()

    def test_wrong_data_ranges_and_missing_wire_rejected(self):
        for options in (
            None,
            [],
            {"wrong": 1},
            {"bloom": -1},
            {"hdr": 101},
            {"contrast": True},
            {"hue": 181},
        ):
            graph = source_graph()
            node_by_id(graph, "grade")["adjustments"] = options
            with self.assertRaises(WorkflowError):
                validate(graph)
        graph = source_graph()
        graph["links"].pop(0)
        with self.assertRaisesRegex(WorkflowError, "nonempty image"):
            execute(graph)


class Laptop(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")
        cls.app.setStyleSheet(THEME)

    def setUp(self):
        self.w = Window(isolated(self))
        self.w.resize(800, 550)
        self.w.show()
        QTest.qWait(20)

    def wait(self):
        for _ in range(250):
            QTest.qWait(10)
            if not self.w.running:
                return
        self.fail("Task failed to finish")

    def tearDown(self):
        self.w.queue.cancel_all()
        self.wait()
        self.w.close()
        self.w.deleteLater()
        self.app.processEvents()

    def test_adjustment_panel_preview_reset_cancel_accept_run_undo(self):
        w = self.w
        w.open_doc(source_graph())
        seen = []

        def edit(ok):
            panel = self.app.activeModalWidget()
            if not isinstance(panel, AdjustmentDialog):
                if panel:
                    panel.reject()
                return
            panel.render_preview()
            initial = panel.preview.pixmap().toImage()
            panel.choose("Silver print")
            panel.render_preview()
            changed = panel.preview.pixmap().toImage()
            panel.original.click()
            before = panel.preview.pixmap().toImage()
            panel.set_values({})
            buttons = panel.findChild(QDialogButtonBox)
            seen.append(
                (
                    panel.width(),
                    panel.height(),
                    panel.values(),
                    changed != initial,
                    before == initial,
                    buttons.isVisible(),
                )
            )
            panel.inputs["saturation"].setValue(-100)
            panel.inputs["hdr"].setValue(25)
            panel.accept() if ok else panel.reject()

        QTimer.singleShot(80, lambda: edit(False))
        edit_adjustments(w, "grade")
        self.assertEqual(node_by_id(w.doc, "grade")["adjustments"], {})
        w.switch(1)
        adjust = next(
            b for b in w.lite.widget().findChildren(QPushButton) if b.text().strip() == "Adjust"
        )
        QTimer.singleShot(80, lambda: edit(True))
        adjust.click()
        self.assertEqual(len(seen), 2)
        for width, height, reset, changed, before, visible in seen:
            self.assertLessEqual(width, 800)
            self.assertLessEqual(height, 550)
            self.assertEqual(reset, {})
            self.assertTrue(changed and before and visible)
        self.assertEqual(node_by_id(w.doc, "grade")["adjustments"], {"saturation": -100, "hdr": 25})
        w.run()
        self.wait()
        self.assertEqual(w.image_value("grade"), w.image_value("view"))
        self.assertNotEqual(w.image_value("source"), w.image_value("grade"))
        w.undo()
        QTest.qWait(25)
        self.assertEqual(node_by_id(w.doc, "grade")["adjustments"], {})
        self.assertFalse(w.image_value("grade"))
        self.assertFalse(w.image_value("view"))

    def test_simple_chat_opens_chat_sends_two_turns_and_keeps_history(self):
        w = self.w
        w.open_template("simple-chat")
        QTest.qWait(25)
        self.assertEqual(w.mode, 2)
        w.credentials = {"url": "https://example.invalid/v1"}
        with (
            patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes),
            patch(
                "nodeway.engine.exchange",
                side_effect=[{"choices": [{"message": {"content": s}}]} for s in ("Hi.", "Yes.")],
            ) as send,
        ):
            for text in ("Hello", "Remember me?"):
                w.chat.field.setPlainText(text)
                QTest.keyClick(w.chat.field, Qt.Key.Key_Return)
                self.wait()
        self.assertEqual(send.call_count, 2)
        messages = send.call_args.args[3]["messages"]
        self.assertEqual([m["content"] for m in messages[1:]], ["Hello", "Hi.", "Remember me?"])
        self.assertEqual([m["role"] for m in messages], ["system", "user", "assistant", "user"])
        stored = w.store.chat(w.doc["id"])
        self.assertEqual(len(stored), 4)
        self.assertEqual(stored[-1]["variants"], ["Yes."])
