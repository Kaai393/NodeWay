"""NodeWay 1.24: Interleave Lines, centered padding and the drafts example."""

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from nodeway.engine import execute
from nodeway.examples import open_example
from nodeway.model import WorkflowError, blank, make_node, ports, validate
from nodeway.textops import interleave_lines, pad_lines
from tests.helpers import isolated


def append(doc, kind, key, x=0, y=0, **fields):
    node = {**make_node(kind, x, y), "id": key, **fields}
    doc["nodes"].append(node)
    return node


def link(doc, source, port, target, name):
    doc["links"].append({"from": source, "port": port, "to": target, "input": name})


class InterleaveTests(unittest.TestCase):
    def test_weave_alternates_and_appends_the_remainder(self):
        node = make_node("interleave", 0, 0)
        self.assertEqual(
            interleave_lines("a1\na2\na3", "b1\nb2\nb3", node),
            {"text": "a1\nb1\na2\nb2\na3\nb3", "count": "6"},
        )
        # The shorter side drops out first; the rest of the longer side follows.
        self.assertEqual(
            interleave_lines("a1\na2\na3\na4", "b1", node)["text"], "a1\nb1\na2\na3\na4"
        )
        self.assertEqual(
            interleave_lines("a1", "b1\nb2\nb3", node)["text"], "a1\nb1\nb2\nb3"
        )
        self.assertEqual(interleave_lines("a1\na2", "b1\nb2", node)["count"], "4")

    def test_empty_sides_blanks_and_terminators(self):
        node = make_node("interleave", 0, 0)
        # An empty side contributes nothing; the other side passes through.
        self.assertEqual(interleave_lines("", "b1\nb2", node), {"text": "b1\nb2", "count": "2"})
        self.assertEqual(interleave_lines("a1\na2", "", node), {"text": "a1\na2", "count": "2"})
        self.assertEqual(interleave_lines("", "", node), {"text": "", "count": "0"})
        # Blank lines are ordinary rows without the option: the weave keeps them.
        self.assertEqual(interleave_lines("a1\n\na2", "b1\n\nb2", node)["text"], "a1\nb1\n\n\na2\nb2")
        # Skip empty leaves the spacing out on both sides before weaving.
        node["skipEmpty"] = True
        self.assertEqual(
            interleave_lines("a1\n\na2", "b1\n\nb2", node),
            {"text": "a1\nb1\na2\nb2", "count": "4"},
        )
        self.assertEqual(interleave_lines("\n\n", "b1", node)["text"], "b1\n")
        # A final newline on the first input terminates the woven last line.
        self.assertEqual(interleave_lines("a1\n", "b1\n", node)["text"], "a1\nb1\n")
        self.assertEqual(interleave_lines("a1", "b1\n", node)["text"], "a1\nb1")
        self.assertEqual(interleave_lines("a1\n", "b1", node)["text"], "a1\nb1\n")

    def test_ports_and_validation(self):
        node = make_node("interleave", 0, 0)
        self.assertEqual(ports(node, False), ["text", "with"])
        self.assertEqual(ports(node, True), ["text", "count"])
        doc = blank()
        append(doc, "interleave", "weave", skipEmpty=True)
        validate(doc)
        for bad in ({"skipEmpty": 1}, {"seed": "13"}, {"pick": 2}):
            with self.subTest(bad=bad):
                other = blank()
                append(other, "interleave", "n", **bad)
                with self.assertRaises(WorkflowError):
                    validate(other)
        # No kind may carry the with field: the second text travels on a wire.
        for kind in ("text", "repeat", "pad", "listfilter", "diff", "join"):
            with self.subTest(kind=kind):
                other = blank()
                append(other, kind, "n", **{"with": "leak"})
                with self.assertRaises(WorkflowError):
                    validate(other)

    def test_engine_requires_and_uses_the_second_wire(self):
        store = isolated(self)
        doc = blank()
        append(doc, "text", "drafts", text="a1\na2")
        append(doc, "text", "moods", text="b1\nb2")
        append(doc, "interleave", "weave", skipEmpty=True)
        append(doc, "display", "show")
        link(doc, "drafts", "text", "weave", "text")
        link(doc, "moods", "text", "weave", "with")
        link(doc, "weave", "text", "show", "text")
        validate(doc)
        _, results = execute(doc, root=store.root)
        self.assertEqual(results["weave"]["text"], "a1\nb1\na2\nb2")
        self.assertEqual(results["weave"]["count"], "4")
        self.assertEqual(results["show"]["text"], "a1\nb1\na2\nb2")
        # Without the second wire the run stops with a clear message.
        broken = blank()
        append(broken, "text", "only", text="a1")
        append(broken, "interleave", "weave")
        link(broken, "only", "text", "weave", "text")
        validate(broken)
        with self.assertRaisesRegex(WorkflowError, "second text"):
            execute(broken, root=store.root)


class CenterPadTests(unittest.TestCase):
    def test_center_splits_the_fill_and_keeps_long_lines(self):
        node = make_node("pad", 0, 0)
        node.update(padWidth=10, padAlign="center", padChar="-")
        self.assertEqual(pad_lines("hi", node)["text"], "----hi----")
        # An odd gap puts the extra fill on the right, like a printed margin.
        self.assertEqual(pad_lines("abc", node)["text"], "---abc----")
        # Long lines and blank lines pass through untouched, nothing is cut.
        self.assertEqual(pad_lines("0123456789abc\n\nx", node)["text"], "0123456789abc\n\n----x-----")

    def test_engine_wiring_and_validation(self):
        store = isolated(self)
        doc = blank()
        append(doc, "text", "title", text="Scene list")
        append(doc, "pad", "header", padWidth=14, padAlign="center", padChar="·")
        append(doc, "display", "show")
        link(doc, "title", "text", "header", "text")
        link(doc, "header", "text", "show", "text")
        validate(doc)
        _, results = execute(doc, root=store.root)
        self.assertEqual(results["header"]["text"], "··Scene list··")
        other = blank()
        append(other, "pad", "n", padAlign="middle")
        with self.assertRaises(WorkflowError):
            validate(other)
        # Older files keep their meaning: end and start still pass validation.
        ok = blank()
        append(ok, "pad", "n", padAlign="start")
        validate(ok)


class ExampleTests(unittest.TestCase):
    def test_alternating_drafts_opens_and_runs_offline(self):
        store = isolated(self)
        doc = open_example("interleave-drafts")
        kinds = [n["kind"] for n in doc["nodes"]]
        self.assertIn("interleave", kinds)
        header = next(n for n in doc["nodes"] if n["kind"] == "pad")
        self.assertEqual(header["padAlign"], "center")
        validate(doc)
        _, results = execute(doc, root=store.root)
        woven = results["shown"]["text"]
        self.assertTrue(woven.startswith("·"))
        self.assertIn("a lighthouse over black water", woven)
        self.assertIn("cold fog, one warm window", woven)
        # Scenes and moods alternate once skip empty drops nothing here.
        lines = results["shown"]["text"].splitlines()
        self.assertEqual(lines[2], "a lighthouse over black water")
        self.assertEqual(lines[3], "cold fog, one warm window")
        self.assertIn("Reading time", results["measure"]["text"])


if __name__ == "__main__":
    unittest.main()
