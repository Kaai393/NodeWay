import unittest
from threading import Event
from unittest.mock import Mock, patch

from PyQt6.QtGui import QColor, QImage

from nodeway.engine import execute
from nodeway.horde import generation_payload
from nodeway.images import decode, encode, scaled_size
from nodeway.model import WorkflowError, blank, connect, make_node, validate
from nodeway.prompts import expand
from nodeway.sizes import SIZES, horde_pixels
from nodeway.storage import read_json
from tests.helpers import append, isolated, join_test_inputs


class DynamicPrompts(unittest.TestCase):
    def setUp(self):
        self.store = isolated(self)

    def test_real_multiline_syntax_and_local_wildcards(self):
        path = self.store.root / "wildcards" / "place.txt"
        path.write_text("Tokyo\n", encoding="utf8")
        template = "  A {gold|blue} light\n\n__place__!\n"
        result = expand(template, self.store.root)
        self.assertIn(result, ("  A gold light\n\nTokyo!\n", "  A blue light\n\nTokyo!\n"))
        path.write_text("京都\n", encoding="utf8")
        self.assertEqual(expand("__place__", self.store.root), "京都")
        sample = expand("${v=!{red|blue}}\n${v} ${v}", self.store.root)
        self.assertIn(sample, ("\nred red", "\nblue blue"))
        self.assertEqual(expand("", self.store.root), "")

    def test_per_run_draw_is_shared_but_never_replaces_input(self):
        doc = join_test_inputs()
        source = doc["nodes"][0]
        source.update(text="{A|B}", dynamicPrompts=True)
        connect(doc, "left", "text", "join", "b")
        with patch("nodeway.engine.expand", side_effect=["A", "B"]) as draw:
            for value in ("A", "B"):
                updated, values = execute(doc, root=self.store.root)
                self.assertEqual(values["out"]["text"], value + "\n\n" + value)
                self.assertEqual(updated["nodes"][0]["text"], "{A|B}")
            self.assertEqual(draw.call_count, 2)
        self.store.write(updated)
        self.assertTrue(read_json(self.store.library[doc["id"]][2])["nodes"][0]["dynamicPrompts"])

    def test_literal_and_parse_failure(self):
        doc = blank()
        n = append(doc, "text", "in", text="secret {broken|syntax")
        self.assertEqual(execute(doc)[1]["in"]["text"], n["text"])
        n["dynamicPrompts"] = True
        with (
            self.assertLogs("nodeway.prompts", "ERROR") as captured,
            self.assertRaisesRegex(WorkflowError, "Text Input: Dynamic Prompts") as failure,
        ):
            execute(doc, root=self.store.root)
        self.assertNotIn("secret", str(failure.exception) + str(captured.output))
        n["dynamicPrompts"] = 1
        with self.assertRaises(WorkflowError):
            validate(doc)


class ImageInputs(unittest.TestCase):
    def setUp(self):
        self.store = isolated(self)
        self.doc = blank()
        image = QImage(600, 300, QImage.Format.Format_ARGB32)
        image.fill(QColor(17, 41, 98, 127))
        self.source = encode(image)
        self.node = append(self.doc, "image", "input", image=self.source, text="Caption")

    def run_graph(self, **kw):
        return execute(self.doc, root=self.store.root, **kw)

    def test_real_pixels_all_modes_and_original_preservation(self):
        append(self.doc, "display_image", "preview")
        append(self.doc, "llm", "vision")
        connect(self.doc, "input", "image", "preview", "image")
        connect(self.doc, "input", "image", "vision", "image")
        connect(self.doc, "input", "caption", "vision", "user")
        mock = Mock(return_value={"reply": "ok", "thinking": ""})
        self.node.update(resize=True, resizePixels=150, resizeMP=0.08)
        for mode, size in [
            ("longest", (150, 75)),
            ("shortest", (300, 150)),
            ("megapixels", (400, 200)),
        ]:
            self.node.update(resizeMode=mode)
            updated, outputs = self.run_graph(request=mock)
            value = outputs["input"]["image"]
            self.assertEqual(updated["nodes"][0]["image"], self.source)
            self.assertNotIn("image", updated["nodes"][1])
            self.assertEqual(value, outputs["preview"]["image"])
            self.assertEqual(mock.call_args.args[1], {"user": "Caption", "image": value})
            photo = decode(value)
            self.assertEqual((photo.width(), photo.height()), size)
            self.assertAlmostEqual(photo.pixelColor(0, 0).alpha(), 127, delta=1)
        self.assertFalse(list((self.store.root / "images").iterdir()))
        self.node["resize"] = False
        self.assertEqual(self.run_graph(request=mock)[1]["input"]["image"], self.source)

    def test_portrait_small_and_pixel_rounding(self):
        for mode in ("longest", "shortest", "megapixels"):
            settings = dict(resize=True, resizePixels=250, resizeMode=mode, resizeMP=1.0)
            self.assertEqual(scaled_size(80, 60, settings), (80, 60))
            w, h = scaled_size(2000, 4000, settings)
            self.assertEqual(h, w * 2)
            if mode == "megapixels":
                self.assertTrue(995000 < w * h <= 1000000)
            else:
                self.assertEqual(h if mode == "longest" else w, 250)
        self.assertEqual(scaled_size(1, 14000, dict(resize=True, resizePixels=5)), (1, 5))

    def test_saved_pngs_are_delayed_until_success(self):
        append(self.doc, "save_image", "sink", label="../../not-a-filename")
        connect(self.doc, "input", "image", "sink", "image")
        folder = self.store.root / "images"
        append(self.doc, "xml", "parse")
        connect(self.doc, "input", "caption", "parse", "text")
        self.node["text"] = "<broken>"
        with self.assertRaises(WorkflowError):
            self.run_graph()
        self.assertFalse(list(folder.iterdir()))
        self.node.update(text="<ok/>", resize=True, resizePixels=200)
        stop = Event()
        stop.set()
        with self.assertRaises(WorkflowError):
            self.run_graph(cancel=stop)
        self.assertFalse(list(folder.iterdir()))
        for _ in range(2):
            doc, values = self.run_graph()
            self.assertNotIn("image", doc["nodes"][1])
            image = QImage(str(folder / values["sink"]["filename"]))
            self.assertEqual((image.width(), image.height()), (200, 100))
        self.assertEqual(len(list(folder.glob("*.png"))), 2)

    def test_settings_and_bad_pixels_are_rejected(self):
        for change in [
            {"resize": "false"},
            {"resizeMode": "fit"},
            {"resizePixels": 0},
            {"resizePixels": True},
            {"resizeMP": -3},
            {"resizeMP": float("nan")},
            {"image": "data:image/png;base64,xx"},
        ]:
            with self.assertRaises(WorkflowError):
                validate({**self.doc, "nodes": [{**self.node, **change}]})
        self.node.update(resize=True, image="data:image/png;base64,AAAA")
        with self.assertRaisesRegex(WorkflowError, "Image Input"):
            self.run_graph()

    def test_typed_dimensions_and_payload(self):
        size = append(self.doc, "size", "size", width=1376, height=768)
        for kind in ("anima", "krea"):
            append(self.doc, kind, kind)
            connect(self.doc, "input", "caption", kind, "text")
            for dim in ["width", "height"]:
                connect(self.doc, "size", dim, kind, dim)
            for port, target in [("width", "text"), ("height", "negative")]:
                with self.assertRaises(WorkflowError):
                    connect(self.doc, "size", port, kind, target)
            with self.assertRaises(WorkflowError):
                connect(self.doc, "input", "caption", kind, "width")
        generate = Mock(return_value=self.source)
        updated, results = self.run_graph(generate=generate)
        self.assertEqual(results["size"], {"width": 1376, "height": 768})
        self.assertEqual(updated["nodes"][2]["width"], 1024)
        for call in generate.call_args_list:
            body = generation_payload(*call.args[:2])
            self.assertEqual((body["params"]["width"], body["params"]["height"]), (1344, 768))
        for w, h in SIZES:
            self.assertIn((h, w), SIZES)
            self.assertEqual(horde_pixels(w) % 64, 0)
        size["width"] = -1
        with self.assertRaises(WorkflowError):
            validate(self.doc)

    def test_xml_port_names_stay_text(self):
        doc = blank()
        append(doc, "xml", "xml", tags=["image", "height", "history"])
        append(doc, "display", "out")
        append(doc, "display_image", "preview")
        for name in ("image", "height", "history"):
            connect(doc, "xml", name, "out", "text")
            with self.assertRaises(WorkflowError):
                connect(doc, "xml", name, "preview", "image")
        self.assertFalse(make_node("image", 0, 0)["resize"])
