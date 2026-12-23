"""NodeWay 1.25: Export graph image writes one PNG of the whole graph."""

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtGui import QImage
from PyQt6.QtWidgets import QApplication

from nodeway.model import blank, make_node
from nodeway.visuals import THEME
from nodeway.window import Window
from tests.helpers import isolated


def append(doc, kind, key, x=0, y=0, **fields):
    node = {**make_node(kind, x, y), "id": key, **fields}
    doc["nodes"].append(node)
    return node


class GraphExportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")
        cls.app.setStyleSheet(THEME)

    def setUp(self):
        self.store = isolated(self)
        self.w = Window(self.store)
        self.w.show()
        self.app.processEvents()

    def tearDown(self):
        self.w.close()
        self.w.deleteLater()
        self.app.processEvents()

    def test_export_writes_one_nonblank_png(self):
        w = self.w
        doc = blank()
        append(doc, "text", "draft", 0, 0, text="export me")
        append(doc, "display", "show", 420, 0)
        w.open_doc(doc)
        w.export_graph_image()
        exports = list((self.store.root / "exports").glob("Graph-*.png"))
        self.assertEqual(len(exports), 1)
        image = QImage(str(exports[0]))
        self.assertFalse(image.isNull())
        self.assertGreater(image.width(), 400)
        self.assertGreater(image.height(), 150)
        # The render is not one flat color: cards and wires paint real pixels.
        colors = {
            image.pixel(x, y)
            for x in range(0, image.width(), 24)
            for y in range(0, image.height(), 24)
        }
        self.assertGreater(len(colors), 12)
        # A second export keeps the first copy, exactly like the other exports.
        w.export_graph_image()
        self.assertEqual(len(list((self.store.root / "exports").glob("Graph-*.png"))), 2)

    def test_empty_canvas_exports_nothing(self):
        w = self.w
        w.open_doc(blank())
        w.export_graph_image()
        self.assertFalse(list((self.store.root / "exports").glob("Graph-*.png")))
        self.assertIn("Nothing to export", w.status.toolTip())


if __name__ == "__main__":
    unittest.main()
