"""Check new desktop controls on a compact window, with no network access."""

import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QTimer
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import (
    QApplication,
    QDialogButtonBox,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
)

from nodeway import dialogs
from nodeway.controls import LoraControl
from nodeway.model import WorkflowError, blank, connect, make_node, node_by_id, ports
from nodeway.visuals import THEME
from nodeway.window import Window
from tests.helpers import append, isolated


class RequestUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")
        cls.app.setStyleSheet(THEME)

    def setUp(self):
        self.w = Window(isolated(self))
        area = self.w.screen().availableGeometry()
        self.assertLessEqual(self.w.width(), area.width())
        self.assertLessEqual(self.w.height(), area.height())
        self.w.resize(800, 600)
        self.w.show()
        QTest.qWait(35)

    def tearDown(self):
        self.w.close()
        self.w.deleteLater()
        self.app.processEvents()

    def wait_until(self, predicate):
        for _ in range(200):
            if predicate():
                return
            QTest.qWait(10)
        self.fail("Timed out waiting for the UI")

    def test_palette_and_socket_positions(self):
        w = self.w
        self.assertNotIn("generate", w.node_buttons)
        doc = blank()
        for i, kind in enumerate(("lora", "anima", "krea", "llm", "text_completion")):
            append(doc, kind, kind, i * 390)
        w.open_doc(doc)
        QTest.qWait(30)
        for node in doc["nodes"]:
            card = w.view.cards[node["id"]].widget()
            self.assertLessEqual(card.height(), 420)
            for output in (True, False):
                for port in ports(node, output):
                    socket = node["id"], output, port
                    self.assertEqual(w.view.socket_at(w.view.socket_pos(*socket)), socket)
        w.node_search.setText("text completion")
        self.assertTrue(w.node_buttons["text_completion"].isVisible())
        self.assertFalse(w.node_buttons["llm"].isVisible())

    def test_adapter_and_prefill_share_editor_lite_and_undo(self):
        doc = blank()
        append(doc, "lora", "style")
        append(doc, "llm", "chat", 380, lite=True)
        w = self.w
        w.open_doc(doc)
        QTest.qWait(30)
        control = w.view.cards["style"].widget().findChild(LoraControl)
        control.name.setText("100")
        control.triggers.setText("stipple")
        control.version.click()
        control.weights["modelWeight"].setValue(0.75)
        prefill = w.view.cards["chat"].widget().findChild(QPlainTextEdit)
        prefill.setPlainText("A line\n  ")
        self.assertEqual(node_by_id(w.doc, "chat")["prefill"], "A line\n  ")
        w.switch(1)
        lite = w.lite.widget().findChild(LoraControl)
        self.assertTrue(lite.version.isChecked())
        self.assertEqual(lite.name.text(), "100")
        self.assertEqual(lite.weights["modelWeight"].value(), 0.75)
        lite.enabled.click()
        self.assertFalse(lite.triggers.isEnabled())
        self.assertFalse(node_by_id(w.doc, "style")["loraEnabled"])
        w.undo()
        QTest.qWait(10)
        self.assertTrue(node_by_id(w.doc, "style")["loraEnabled"])
        w.lite.widget().findChild(LoraControl).triggers.setText("dry brush")
        w.switch(0)
        self.assertEqual(
            w.view.cards["style"].widget().findChild(LoraControl).triggers.text(), "dry brush"
        )

    def test_sampler_load_failure_and_selection_survive_refresh(self):
        picker = dialogs.SamplerPicker(self.w, "saved_sampler")
        self.assertEqual(picker.combo.currentData(), "saved_sampler")
        with patch("nodeway.dialogs.fetch_samplers", return_value=["DDIM", "er_sde"]) as loader:
            picker.start()
            self.wait_until(picker.fetch.isEnabled)
            loader.assert_called_once_with()
        self.assertEqual(picker.combo.currentData(), "saved_sampler")
        picker.combo.setCurrentIndex(picker.combo.findData("DDIM"))
        with (
            patch("nodeway.dialogs.fetch_samplers", side_effect=WorkflowError("offline")),
            self.assertLogs("nodeway.dialogs", "ERROR"),
        ):
            picker.start()
            self.wait_until(picker.fetch.isEnabled)
        self.assertEqual(picker.status.text(), "offline")
        self.assertEqual(picker.combo.currentData(), "DDIM")

    def test_generation_restore_and_text_forms_keep_ok_visible(self):
        observations = []

        def accept():
            form = self.app.activeModalWidget()
            try:
                buttons = form.findChild(QDialogButtonBox)
                observations.append(
                    (
                        buttons.isVisible(),
                        form.height(),
                        form.scroller.horizontalScrollBar().maximum(),
                    )
                )
                sampler = form.findChild(dialogs.SamplerPicker)
                if sampler:
                    restore = next(
                        b for b in form.findChildren(QPushButton) if "Restore defaults" in b.text()
                    )
                    restore.click()
                else:
                    form.findChild(dialogs.ModelPicker).combo.setCurrentText("sample")
                    for box in form.findChildren(QSpinBox):
                        if box.accessibleName() == "Best of":
                            box.setValue(4)
            finally:
                form.accept()

        node = {**make_node("krea", 0, 0), "sampler": "DDIM", "steps": 24}
        QTimer.singleShot(50, accept)
        result = dialogs.generation_settings(self.w, node)
        self.assertEqual((result["sampler"], result["steps"]), ("", 8))
        for kind in ("llm", "text_completion"):
            QTimer.singleShot(50, accept)
            values = dialogs.request_settings(self.w, make_node(kind, 0, 0))
            self.assertEqual(values["model"], "sample")
            if kind == "text_completion":
                self.assertEqual(values["bestOf"], 4)
                self.assertNotIn("completionTokens", values)
            else:
                self.assertNotIn("bestOf", values)
        for visible, height, overflow in observations:
            self.assertTrue(visible)
            self.assertEqual(overflow, 0)
            self.assertLessEqual(height, self.w.screen().availableGeometry().height() - 78)

    def test_text_requests_require_consent_and_run_from_lite(self):
        doc = blank()
        append(doc, "text", "in", text="In the valley")
        append(doc, "text_completion", "complete", 380, model="writer", bestOf=3, lite=True)
        append(doc, "display", "out", 760)
        connect(doc, "in", "text", "complete", "prompt")
        connect(doc, "complete", "text", "out", "text")
        w = self.w
        w.open_doc(doc)
        w.credentials = {"url": "https://example.org/v1"}
        w.switch(1)
        with patch.object(QMessageBox, "question") as ask, patch("nodeway.engine.exchange") as api:
            ask.return_value = QMessageBox.StandardButton.No
            w.run()
            api.assert_not_called()
            self.assertIn("3 candidates", ask.call_args.args[2])
            ask.return_value = QMessageBox.StandardButton.Yes
            api.return_value = {"choices": [{"text": " at sunrise."}]}
            w.run()
            self.wait_until(lambda: not w.running)
            self.assertEqual(node_by_id(w.doc, "out")["text"], " at sunrise.")
            self.assertEqual(api.call_args.args[0], "https://example.org/v1/completions")
