"""NodeWay 1.27: Markdown to Text rewrites a model reply into plain text."""

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from nodeway.engine import execute
from nodeway.model import WorkflowError, blank, make_node, ports, validate
from nodeway.textops import markdown_text
from tests.helpers import append, connect, isolated


def link(doc, source, port, target, name):
    doc["links"].append({"from": source, "port": port, "to": target, "input": name})


def clean(text, **fields):
    return markdown_text(text, {**make_node("mdtext", 0, 0), **fields})


class Rewrites(unittest.TestCase):
    def test_headings_lose_hashes_and_closing_marks(self):
        self.assertEqual(clean("# Title")["text"], "Title")
        self.assertEqual(clean("### Deep Title")["text"], "Deep Title")
        self.assertEqual(clean("###### Six")["text"], "Six")
        self.assertEqual(clean("## Closed ##")["text"], "Closed")
        # A tag without a space is a hashtag, not a heading.
        self.assertEqual(clean("#tag stays")["text"], "#tag stays")
        # Seven hashes are not a heading either.
        self.assertEqual(clean("####### odd")["text"], "####### odd")
        # Up to three leading spaces still count; four do not.
        self.assertEqual(clean("  ## Two")["text"], "Two")
        self.assertEqual(clean("    ## Four")["text"], "    ## Four")
        self.assertEqual(clean("# Title")["count"], "1")

    def test_emphasis_markers_are_removed(self):
        self.assertEqual(clean("**bold**")["text"], "bold")
        self.assertEqual(clean("__bold__")["text"], "bold")
        self.assertEqual(clean("*italic*")["text"], "italic")
        self.assertEqual(clean("~~struck~~")["text"], "struck")
        self.assertEqual(clean("***both***")["text"], "both")
        self.assertEqual(clean("a **bold** and *soft* mix")["text"], "a bold and soft mix")
        # Bold is rewritten before italic, so nested runs come out whole.
        self.assertEqual(clean("**bold with *soft* inside**")["text"], "bold with soft inside")

    def test_multiplication_is_never_emphasis(self):
        # A starred span must not begin with a space, so sums survive.
        self.assertEqual(clean("2 * 3 * 4 = 24")["text"], "2 * 3 * 4 = 24")
        # Underscores inside a word are never emphasis, as in Markdown itself.
        self.assertEqual(clean("snake_case_word")["text"], "snake_case_word")
        self.assertEqual(clean("__init__")["text"], "init")

    def test_inline_code_and_escapes(self):
        self.assertEqual(clean("run `npm start` now")["text"], "run npm start now")
        self.assertEqual(clean("escaped \\* stays")["text"], "escaped * stays")
        self.assertEqual(clean("\\_under\\_ stays")["text"], "_under_ stays")
        self.assertEqual(clean("`a` and `b`")["count"], "2")

    def test_links_images_and_autolinks(self):
        node = make_node("mdtext", 0, 0)
        self.assertEqual(markdown_text("See [the docs](https://example.com/x).", node)["text"], "See the docs.")
        self.assertEqual(markdown_text("![logo](img.png)", node)["text"], "logo")
        self.assertEqual(markdown_text("![](img.png)", node)["text"], "")
        self.assertEqual(markdown_text("Visit <https://auto.link> today.", node)["text"], "Visit https://auto.link today.")
        # Keep link URLs prints the address after the words.
        kept = markdown_text("See [the docs](https://example.com/x).", {**node, "mdKeepUrls": True})
        self.assertEqual(kept["text"], "See the docs (https://example.com/x).")
        # A title in the link survives neither mode; the words stay.
        self.assertEqual(markdown_text("[a](https://x \"title\")", node)["text"], "a")
        self.assertEqual(markdown_text("[a](https://x)", {**node, "mdKeepUrls": True})["text"], "a (https://x)")

    def test_quotes_lists_and_rules(self):
        node = make_node("mdtext", 0, 0)
        self.assertEqual(markdown_text("> quoted wisdom", node)["text"], "quoted wisdom")
        # The quote angle unwraps first, so a quoted heading loses both marks.
        self.assertEqual(markdown_text("> # Title", node)["text"], "Title")
        self.assertEqual(markdown_text("> # Title", node)["count"], "2")
        self.assertEqual(markdown_text("- first\n- second", node)["text"], "first\nsecond")
        self.assertEqual(markdown_text("1. one\n2) two", node)["text"], "one\ntwo")
        self.assertEqual(markdown_text("  - nested bullet", node)["text"], "  nested bullet")
        kept = markdown_text("- first\n* second\n+ third", {**node, "mdKeepMarkers": True})
        self.assertEqual(kept["text"], "- first\n* second\n+ third")
        # A rule is spacing, not content, and leaves no row behind.
        self.assertEqual(markdown_text("A\n\n---\n\nB", node)["text"], "A\n\n\nB")
        self.assertEqual(markdown_text("***", node)["text"], "")
        self.assertEqual(markdown_text("_ _ _", node)["text"], "")

    def test_tables_keep_cells_without_pipes(self):
        node = make_node("mdtext", 0, 0)
        table = "| Name | Value |\n| --- | --- |\n| alpha | 1 |\n| beta | 2 |"
        result = markdown_text(table, node)
        self.assertEqual(result["text"], "Name    Value\nalpha    1\nbeta    2")
        # The separator row disappears entirely, so two data rows remain.
        self.assertEqual(len(result["text"].splitlines()), 3)
        self.assertEqual(result["count"], "4")
        # A single-column separator row drops out and a row without a
        # trailing pipe still keeps its cell.
        self.assertEqual(markdown_text("| one |\n| --- |\n| two", node)["text"], "one\ntwo")

    def test_fenced_code_passes_through_untouched(self):
        node = make_node("mdtext", 0, 0)
        code = "Here:\n```python\n# real code stays: **not bold**\nx = 1\n```\nDone."
        result = markdown_text(code, node)
        self.assertIn("# real code stays: **not bold**", result["text"])
        self.assertIn("x = 1", result["text"])
        self.assertNotIn("```", result["text"])
        self.assertEqual(result["text"], "Here:\n# real code stays: **not bold**\nx = 1\nDone.")
        # Tildes fence too, and the code keeps its markers.
        tilde = "~~~\n**kept**\n~~~"
        self.assertEqual(markdown_text(tilde, node)["text"], "**kept**")
        # An unclosed fence is code to the end, exactly as Markdown reads it.
        self.assertEqual(markdown_text("A\n```\n**kept**", node)["text"], "A\n**kept**")

    def test_empty_input_and_terminators(self):
        node = make_node("mdtext", 0, 0)
        # Empty text passes through with a zero count, as in Escape Text.
        self.assertEqual(markdown_text("", node), {"text": "", "count": "0"})
        # A trailing newline is preserved, CRLF included.
        self.assertEqual(markdown_text("**a**\n", node)["text"], "a\n")
        self.assertEqual(markdown_text("**a**\r\n**b**\r\n", node)["text"], "a\nb\n")
        self.assertEqual(markdown_text("**a**", node)["text"], "a")

    def test_count_port_reports_every_construct(self):
        node = make_node("mdtext", 0, 0)
        reply = "## Title\n\n**bold** and [link](https://x)\n"
        result = markdown_text(reply, node)
        # One heading, one bold, one link — three constructs.
        self.assertEqual(result, {"text": "Title\n\nbold and link\n", "count": "3"})
        plain = "No markdown at all."
        self.assertEqual(markdown_text(plain, node)["count"], "0")
        self.assertEqual(markdown_text(plain, node)["text"], plain)


class Wiring(unittest.TestCase):
    def setUp(self):
        self.store = isolated(self)

    def test_ports_and_defaults(self):
        node = make_node("mdtext", 0, 0)
        self.assertEqual(ports(node, True), ["text", "count"])
        self.assertEqual(ports(node, False), ["text"])
        self.assertFalse(node["mdKeepMarkers"])
        self.assertFalse(node["mdKeepUrls"])

    def test_engine_runs_markdown_end_to_end(self):
        doc = blank()
        append(doc, "text", "reply", text="## Brief\n\nA **bold** claim and [a link](https://x).")
        tool = append(doc, "mdtext", "clean", 400, 0)
        out = append(doc, "display", "shown", 760, 0)
        connect(doc, "reply", "text", "clean", "text")
        connect(doc, "clean", "text", "shown", "text")
        _graph, results = execute(doc)
        self.assertEqual(results["clean"]["text"], "Brief\n\nA bold claim and a link.")
        self.assertEqual(results["clean"]["count"], "3")
        self.assertEqual(results["shown"]["text"], "Brief\n\nA bold claim and a link.")

    def test_engine_keeps_the_count_port_wired(self):
        doc = blank()
        append(doc, "text", "reply", text="- a\n- b\n")
        tool = append(doc, "mdtext", "clean", 400, 0)
        tool["mdKeepMarkers"] = True
        append(doc, "stats", "measure", 760, 0)
        connect(doc, "reply", "text", "clean", "text")
        connect(doc, "clean", "text", "measure", "text")
        _graph, results = execute(doc)
        self.assertEqual(results["clean"]["text"], "- a\n- b\n")
        self.assertEqual(results["clean"]["count"], "0")

    def test_fields_are_rejected_on_other_kinds(self):
        doc = blank()
        node = append(doc, "text", "reply", text="hi")
        node["mdKeepMarkers"] = True
        with self.assertRaises(WorkflowError):
            validate(doc)

    def test_validation_accepts_the_new_fields(self):
        doc = blank()
        node = append(doc, "mdtext", "clean")
        node["mdKeepUrls"] = True
        node["mdKeepMarkers"] = True
        validate(doc)
        # A non-boolean value stops the run.
        bad = append(blank(), "mdtext", "clean")
        bad["mdKeepUrls"] = "yes"
        with self.assertRaises(WorkflowError):
            validate(bad)

    def test_large_reply_stays_within_the_text_limit(self):
        # The rewrite never grows a document beyond its input by more than
        # the kept URLs; a big plain reply simply comes back clean.
        node = make_node("mdtext", 0, 0)
        big = "# Head\n\n" + ("Some ordinary prose line.\n\n" * 20000)
        result = markdown_text(big, node)
        self.assertTrue(result["text"].startswith("Head"))
        # Only the two heading hashes were rewritten; prose is byte-identical.
        self.assertEqual(len(result["text"]), len(big) - 2)


if __name__ == "__main__":
    unittest.main()
