"""Exercise actual pointer events against a zoomed native graphics view."""

import os
import unittest
from copy import deepcopy

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import QPoint, QPointF, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QCheckBox, QPlainTextEdit

from nodeway.engine import execute
from nodeway.model import TITLES, WorkflowError, blank, node_by_id, validate
from nodeway.runs import compatible
from nodeway.storage import read_json
from nodeway.visuals import THEME
from nodeway.window import Window
from tests.helpers import append, isolated, join_test_inputs


class ResizeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")
        cls.app.setStyleSheet(THEME)

    def setUp(self):
        self.w = Window(isolated(self))
        self.w.resize(800, 550)
        self.w.show()
        self.w.open_doc(join_test_inputs())
        QTest.qWait(30)
        self.v = self.w.view

    def tearDown(self):
        self.w.close()
        self.w.deleteLater()
        self.app.processEvents()

    def drag(self, dx, dy, inset=(8, 8), cancel=False):
        v = self.v
        box = v.cards["left"].sceneBoundingRect()
        start = v.mapFromScene(box.bottomRight() - QPointF(*inset))
        finish = start + QPoint(dx, dy)
        viewport = v.viewport()
        left = Qt.MouseButton.LeftButton
        no = Qt.KeyboardModifier.NoModifier
        QTest.mousePress(viewport, left, no, start)
        self.assertIsNotNone(v.resizing)
        for i in range(1, 5):
            QTest.mouseMove(viewport, start + (finish - start) * (i / 4))
        self.assertEqual(v.cards["left"].size().toSize(), v.cards["left"].widget().size())
        if cancel:
            QTest.keyClick(v, Qt.Key.Key_Escape)
        QTest.mouseRelease(viewport, left, no, finish)
        QTest.qWait(12)
        self.assertIsNone(v.resizing)

    def test_corner_drag_resizes_field_scene_and_wires_in_one_undo(self):
        w, v = self.w, self.v
        node = v.cards["left"].widget()
        field = node.findChild(QPlainTextEdit)
        field.setPlainText("Keep my text")
        old = deepcopy(w.doc)
        before = node.size()
        old_field = field.size()
        steps = len(w.undo_stack)
        scale = v.transform().m11()
        self.assertLess(scale, 1)
        self.drag(60, 44)
        self.assertAlmostEqual(node.width() - before.width(), 60 / scale, delta=1)
        self.assertAlmostEqual(node.height() - before.height(), 44 / scale, delta=1)
        self.assertEqual(node.size() - before, field.size() - old_field)
        self.assertEqual(field.toPlainText(), "Keep my text")
        self.assertIs(node.findChild(QPlainTextEdit), field)
        self.assertEqual(len(w.undo_stack), steps + 1)
        self.assertTrue(compatible(w.doc, old))
        self.assertEqual(w.doc["links"], old["links"])
        socket = ("left", True, "text")
        self.assertEqual(v.socket_at(v.socket_pos(*socket)), socket)
        self.assertEqual(v.socket_pos(*socket).x(), v.cards["left"].sceneBoundingRect().right())
        resized = node.size()
        w.write_session()
        self.assertEqual(validate(read_json(w.store.session_path)), w.doc)
        w.undo()
        QTest.qWait(25)
        self.assertEqual(v.cards["left"].widget().size(), before)
        w.redo()
        QTest.qWait(25)
        self.assertEqual(v.cards["left"].widget().size(), resized)
        w.patch("left", {"collapsed": True})
        QTest.qWait(25)
        self.assertEqual(v.cards["left"].widget().height(), 45)
        self.assertIsNone(v.resize_hit(v.cards["left"].sceneBoundingRect().bottomRight()))
        w.patch("left", {"collapsed": False})
        QTest.qWait(25)
        self.assertEqual(v.cards["left"].widget().size(), resized)
        w.duplicate_node("left")
        QTest.qWait(25)
        self.assertEqual(v.cards[w.doc["nodes"][-1]["id"]].widget().size(), resized)

    def test_edges_cancel_minimum_and_double_click(self):
        w, v = self.w, self.v
        widget = v.cards["left"].widget()
        original = widget.size()
        self.drag(30, 32, cancel=True)
        self.assertEqual(widget.size(), original)
        self.assertFalse(w.undo_stack)
        self.drag(20, 25, (3, 85))
        self.assertEqual(widget.height(), original.height())
        self.assertGreater(widget.width(), original.width())
        previous = widget.size()
        self.drag(40, 31, (85, 3))
        self.assertEqual(widget.width(), previous.width())
        self.assertGreater(widget.height(), previous.height())
        self.drag(-118, -116)
        self.assertEqual(widget.width(), widget.metrics.min_width)
        self.assertEqual(widget.height(), widget.metrics.min_height)
        pt = v.mapFromScene(v.cards["left"].sceneBoundingRect().bottomRight() - QPointF(8, 8))
        QTest.mouseDClick(
            v.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pt
        )
        QTest.qWait(25)
        self.assertEqual(v.cards["left"].widget().size(), original)
        self.assertNotIn("nodeHeight", node_by_id(w.doc, "left"))
        self.assertNotIn("nodeWidth", node_by_id(w.doc, "left"))

    def test_header_focus_is_local_and_does_not_change_the_graph(self):
        before = deepcopy(self.w.doc)
        v = self.v
        old_scale = v.transform().m11()
        pt = v.mapFromScene(v.cards["left"].pos() + QPointF(25, 22))
        QTest.mouseDClick(
            v.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pt
        )
        self.assertGreater(v.transform().m11(), old_scale)
        self.assertEqual(v.selected, "left")
        QTest.keyClick(v, Qt.Key.Key_F)
        self.assertAlmostEqual(v.transform().m11(), old_scale)
        self.assertEqual(self.w.doc, before)

    def test_all_cards_resize_and_retain_generation_dimensions(self):
        graph = blank()
        for i, kind in enumerate(TITLES):
            append(graph, kind, kind, (i % 5) * 700, (i // 5) * 980)
        node_by_id(graph, "xml")["tags"] = ["scene1", "scene2", "scene3"]
        self.w.open_doc(validate(graph))
        for key, proxy in self.v.cards.items():
            with self.subTest(kind=key):
                widget = proxy.widget()
                old = widget.size()
                self.v.layers[key].resize_card(old.width() + 90, old.height() + 120, True)
                self.assertEqual(proxy.size().toSize(), widget.size())
                self.assertEqual(widget.width(), old.width() + 90)
                self.assertEqual(widget.height(), old.height() + 120)
                self.assertEqual(widget.head.width(), widget.width() - 2)
                for output, name in widget.sockets:
                    socket = key, output, name
                    self.assertEqual(self.v.socket_at(self.v.socket_pos(*socket)), socket)
                for child, _ in widget.metrics.rects:
                    self.assertTrue(widget.rect().contains(child.geometry()), child.objectName())
                self.v.layers[key].resize_card(1, 1, True)
                self.assertEqual(widget.width(), widget.metrics.min_width)
                self.assertEqual(widget.height(), widget.metrics.min_height)
                self.assertEqual(proxy.size().toSize(), widget.size())
        self.assertEqual(node_by_id(self.w.doc, "anima")["width"], 1024)
        self.assertEqual(node_by_id(self.w.doc, "size")["height"], 1024)

    def test_reject_unreasonable_sizes_and_keep_legacy_text(self):
        for field, value in (
            ("nodeHeight", -1),
            ("nodeWidth", True),
            ("nodeWidth", 100000),
            ("nodeHeight", 3.5),
        ):
            graph = join_test_inputs()
            node_by_id(graph, "left")[field] = value
            with self.assertRaises(WorkflowError):
                validate(graph)
        graph = join_test_inputs()
        node_by_id(graph, "left").update(sessionOnly=True, required=True, text="")
        node_by_id(graph, "right").update(sessionOnly=True, required=True, text="Literal text")
        migrated, results = execute(graph)
        self.assertIn("Literal text", results["out"]["text"])
        for key in ("left", "right"):
            self.assertFalse({"sessionOnly", "required"}.intersection(node_by_id(migrated, key)))
        self.w.open_doc(migrated)
        editors = [self.v.cards["left"].widget()]
        self.w.switch(1)
        editors.append(self.w.lite.widget())
        for ui in editors:
            options = [check.text() for check in ui.findChildren(QCheckBox)]
            self.assertIn("Dynamic prompts", options)
            self.assertNotIn("Session only", options)
            self.assertNotIn("Required", options)
