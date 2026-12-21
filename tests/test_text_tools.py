"""Offline coverage for the twelve local text tools."""

import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QPlainTextEdit

from nodeway.engine import execute
from nodeway.model import (
    SEARCHERS,
    TEXT_TOOLS,
    TITLES,
    WorkflowError,
    blank,
    connect,
    make_node,
    node_by_id,
    ports,
    validate,
)
from nodeway.textops import (
    change_case,
    compare_texts,
    extract_matches,
    normalize_text,
    number_lines,
    replace_text,
    shuffle_lines,
    sort_lines,
    text_stats,
    truncate_text,
    word_frequency,
    wrap_text,
)
from nodeway.visuals import THEME
from nodeway.window import Window
from tests.helpers import append, isolated

SAMPLE = "One  two\nThree, four five.\n\nSix."


def tool_inputs():
    doc = blank()
    append(doc, "text", "source", text=SAMPLE)
    return doc


class TextOperations(unittest.TestCase):
    def test_replace_literal_regex_and_case(self):
        node = make_node("replace", 0, 0)
        node.update(pattern="two", replacement="TWO")
        self.assertEqual(replace_text("one two two!", node), {"text": "one TWO TWO!", "count": "2"})
        node.update(ignoreCase=True)
        self.assertEqual(replace_text("Two and TWO", node)["text"], "TWO and TWO")
        node.update(isRegex=True, pattern=r"\b(\w+) \1\b", replacement=r"\1")
        self.assertEqual(
            replace_text("Again again it it works", node),
            {"text": "Again it works", "count": "2"},
        )
        # In literal mode a backslash in the replacement is data, not a group reference.
        node.update(isRegex=False, pattern="a", replacement=r"\1b")
        self.assertEqual(replace_text("a", node)["text"], r"\1b")

    def test_replace_multiline_line_boundaries(self):
        node = make_node("replace", 0, 0)
        node.update(pattern="^", replacement="- ", isRegex=True)
        self.assertEqual(replace_text("alpha\nbeta", node)["text"], "- alpha\nbeta")
        node.update(multiline=True)
        self.assertEqual(
            replace_text("alpha\nbeta", node),
            {"text": "- alpha\n- beta", "count": "2"},
        )
        node.update(pattern="$", replacement=".")
        # With line boundaries $ also matches the end of the text after the
        # final newline, so the trailing newline survives and gains a period.
        self.assertEqual(
            replace_text("alpha\nbeta\n", node),
            {"text": "alpha.\nbeta.\n.", "count": "3"},
        )
        # Without the flag, whole-text anchors only; a lone $ hits the final end.
        node.update(multiline=False, pattern="^", replacement="- ")
        self.assertEqual(replace_text("alpha\nbeta", node)["text"], "- alpha\nbeta")

    def test_replace_requires_a_pattern_and_safe_errors(self):
        node = make_node("replace", 0, 0)
        with self.assertRaises(WorkflowError):
            replace_text("sample", node)  # no pattern
        node.update(isRegex=True, pattern="([unclosed")
        with self.assertRaises(WorkflowError):
            replace_text("sample", node)  # invalid regex, never a raw exception
        node.update(pattern=r"\1")
        with self.assertRaises(WorkflowError):
            replace_text("", node)  # invalid group reference in the template

    def test_extract_matches_groups_and_separators(self):
        node = make_node("extract", 0, 0)
        node.update(pattern=r"(\w+)@example\.com", separator="; ", isRegex=True, capture=1)
        self.assertEqual(
            extract_matches("Ann: a@example.com, Bob: b@example.com.", node),
            {"text": "a; b", "count": "2"},
        )
        node.update(pattern="example.com", isRegex=False, capture=0, ignoreCase=False)
        self.assertEqual(
            extract_matches("Example.com and example.com!", node),
            {"text": "example.com", "count": "1"},
        )
        node.update(ignoreCase=True)
        self.assertEqual(
            extract_matches("Example.com and example.com!", node)["text"],
            "Example.com; example.com",
        )

    def test_extract_rejects_invalid_use(self):
        node = make_node("extract", 0, 0)
        node.update(pattern="plain", capture=1)
        with self.assertRaises(WorkflowError):  # capture groups need a regex
            extract_matches("plain text", node)
        node.update(isRegex=True, pattern="no-group", capture=3)
        with self.assertRaises(WorkflowError):  # pattern has no third group
            extract_matches("no-group", node)

    def test_extract_skips_zero_width_matches(self):
        node = make_node("extract", 0, 0)
        node.update(pattern="x*", isRegex=True, separator=",")
        self.assertEqual(
            extract_matches("axxb", node), {"text": "xx", "count": "1"}
        )
        node.update(pattern="(?:)")
        self.assertEqual(extract_matches("abc", node), {"text": "", "count": "0"})

    def test_extract_multiline_line_boundaries(self):
        node = make_node("extract", 0, 0)
        node.update(pattern=r"^\w+", isRegex=True, separator=", ")
        self.assertEqual(extract_matches("alpha\nbeta", node), {"text": "alpha", "count": "1"})
        node.update(multiline=True)
        self.assertEqual(
            extract_matches("alpha\nbeta", node), {"text": "alpha, beta", "count": "2"}
        )
        node.update(pattern=r"\w+$")
        self.assertEqual(
            extract_matches("one and two\nthree", node), {"text": "two, three", "count": "2"}
        )

    def test_sort_orders_unique_and_case(self):
        node = make_node("sort", 0, 0)
        node.update(order="az")
        self.assertEqual(sort_lines("pear\nApple\nfig", node)["text"], "Apple\nfig\npear")
        node.update(order="za")
        self.assertEqual(sort_lines("pear\nApple\nfig", node)["text"], "pear\nfig\nApple")
        node.update(order="az", ignoreCase=True)
        self.assertEqual(sort_lines("pear\nApple\nfig", node)["text"], "Apple\nfig\npear")
        node.update(unique=True)
        self.assertEqual(
            sort_lines("b\nA\nb\na\nA", node),
            {"text": "A\nb"},  # first copy wins: a is a duplicate of A when case is ignored
        )
        node.update(ignoreCase=False)
        self.assertEqual(sort_lines("b\nA\nb\na\nA", node)["text"], "A\na\nb")
        node.update(unique=False)
        self.assertEqual(sort_lines("b\nA\nb\na\nA", node)["text"], "A\nA\na\nb\nb")
        # A trailing newline survives; empty lines are kept as lines.
        self.assertEqual(sort_lines("b\na\n", node)["text"], "a\nb\n")
        self.assertEqual(sort_lines("", node)["text"], "")

    def test_sort_natural_numbers(self):
        node = make_node("sort", 0, 0)
        node.update(natural=True)
        self.assertEqual(
            sort_lines("page10\npage2\npage1\npage20", node)["text"],
            "page1\npage2\npage10\npage20",
        )
        node.update(order="za")
        self.assertEqual(
            sort_lines("page10\npage2\npage1", node)["text"], "page10\npage2\npage1"
        )
        # Digit runs compare as numbers inside a line, not only at its start.
        node.update(order="az")
        self.assertEqual(
            sort_lines("item 9x\nitem 10x\nitem 2x", node)["text"],
            "item 2x\nitem 9x\nitem 10x",
        )
        # Case folding still works with natural numbers, keeping first copies.
        node.update(ignoreCase=True, unique=True)
        self.assertEqual(
            sort_lines("ITEM 2\nitem 2\nItem 10", node)["text"], "ITEM 2\nItem 10"
        )
        node.update(ignoreCase=False, unique=False)
        # Without the flag, spelling order puts 10 before 2.
        node.update(natural=False)
        self.assertEqual(
            sort_lines("page10\npage2", node)["text"], "page10\npage2"
        )

    def test_truncate_words_characters_and_marker(self):
        node = make_node("truncate", 0, 0)
        node.update(limit=3)
        self.assertEqual(
            truncate_text("one two three four", node), {"text": "one two three…"}
        )
        self.assertEqual(
            truncate_text("one two three", node),
            {"text": "one two three"},  # within the limit: exact passthrough
        )
        # Word mode keeps the original spacing of the surviving prefix.
        self.assertEqual(
            truncate_text("one,  two\n\nthree - four", node),
            {"text": "one,  two\n\nthree…"},
        )
        self.assertEqual(truncate_text("  \n  ", node), {"text": "  \n  "})  # no words at all
        self.assertEqual(truncate_text("one two  ", node), {"text": "one two  "})
        node.update(by="characters", limit=4)
        self.assertEqual(truncate_text("abcdef", node), {"text": "abcd…"})
        node.update(marker="")
        self.assertEqual(truncate_text("abcdef", node), {"text": "abcd"})
        node.update(limit=10)
        self.assertEqual(truncate_text("short", node), {"text": "short"})

    def test_normalize_each_option(self):
        node = make_node("normalize", 0, 0)
        messy = "  Keep  my words. \r\n\r\n\r\n  But tidy the edges.  \n"
        self.assertEqual(
            normalize_text(messy, node),
            {"text": "  Keep  my words.\n\n  But tidy the edges.\n"},
        )
        node.update(blanks="remove")
        self.assertEqual(
            normalize_text(messy, node),
            {"text": "  Keep  my words.\n  But tidy the edges.\n"},
        )
        node.update(blanks="keep")
        self.assertEqual(
            normalize_text(messy, node),
            {"text": "  Keep  my words.\n\n\n  But tidy the edges.\n"},
        )
        node.update(endings=False)
        self.assertIn("\r", normalize_text("old mac\rfile", node)["text"])
        node.update(
            endings=True,
            blanks="remove",
            tabs=True,
            tabSize=2,
            spaces=True,
            strip=True,
            endNewline=True,
        )
        self.assertEqual(
            normalize_text(" a\t b  \n\n\n c \n\n", node), {"text": "a b\nc\n"}
        )
        # Without Collapse spaces, leading indentation is left alone.
        node.update(spaces=False, strip=False)
        self.assertEqual(
            normalize_text("    keep  indent\n", node), {"text": "    keep  indent\n"}
        )
        self.assertEqual(normalize_text("fine", node), {"text": "fine\n"})
        self.assertEqual(normalize_text("", node), {"text": ""})

    def test_change_case_modes(self):
        node = make_node("case", 0, 0)
        self.assertEqual(change_case("Shh", node), {"text": "SHH"})
        node.update(letterCase="lower")
        self.assertEqual(change_case("ShH", node), {"text": "shh"})
        node.update(letterCase="title")
        self.assertEqual(
            change_case("don't well-known O'BRIEN", node),
            {"text": "Don't Well-Known O'brien"},
        )
        node.update(letterCase="sentence")
        self.assertEqual(
            change_case("hELLO wORLD. don't stop. ok", node),
            {"text": "Hello world. Don't stop. Ok"},
        )
        self.assertEqual(
            change_case("mp3s and jpegs: fine", node), {"text": "Mp3s and jpegs: fine"}
        )
        self.assertEqual(change_case("“yes!” he said", node), {"text": "“Yes!” He said"})
        self.assertEqual(change_case("", node), {"text": ""})

    def test_shuffle_seed_pick_and_unique(self):
        node = make_node("shuffle", 0, 0)
        node.update(seed="one")
        self.assertEqual(
            shuffle_lines("One  two\nThree, four five.\nSix.", node),
            {"text": "Three, four five.\nOne  two\nSix."},
        )
        self.assertEqual(  # the same seed draws the same order again
            shuffle_lines("One  two\nThree, four five.\nSix.", node),
            {"text": "Three, four five.\nOne  two\nSix."},
        )
        node.update(pick=2)
        drawn = shuffle_lines("a\nb\nc\nd\ne\n", node)["text"]
        self.assertEqual(len(drawn.splitlines()), 2)
        self.assertTrue(set(drawn.splitlines()) <= set("abcde"))
        self.assertTrue(drawn.endswith("\n"))  # a trailing newline survives
        node.update(pick=0, unique=True)
        self.assertEqual(
            sorted(shuffle_lines("x\nx\ny\nx\n", node)["text"].splitlines()),
            ["x", "y"],
        )
        node.update(unique=False, seed="", skipEmpty=True)
        drawn = shuffle_lines("a\n\n\nb\n\n  \nc\nd\n", node)["text"]
        self.assertEqual(sorted(drawn.splitlines()), ["a", "b", "c", "d"])
        node.update(skipEmpty=False)
        drawn = shuffle_lines("a\nb\nc\nd\ne\nf\ng\nh", node)["text"]
        self.assertEqual(sorted(drawn.splitlines()), list("abcdefgh"))
        self.assertEqual(shuffle_lines("", node), {"text": ""})

    def test_stats_report(self):
        report = text_stats("One two three.\nFour five!\n\nSix seven eight?")
        for line in (
            "Characters: 43",
            "Without spaces: 35",
            "Words: 8",
            "Lines: 4",
            "Sentences: 3",
            "Paragraphs: 2",
            "Reading time: under a minute",
        ):
            self.assertIn(line, report)
        two_hundred = " ".join(["w"] * 200)
        self.assertIn("Words: 200", text_stats(two_hundred))
        self.assertIn("Reading time: 1 min", text_stats(two_hundred))
        empty = text_stats("")
        self.assertIn("Words: 0", empty)
        self.assertIn("Lines: 0", empty)

    def test_wrap_folds_long_lines_only(self):
        node = make_node("wrap", 0, 0)
        node.update(wrapWidth=10)
        self.assertEqual(
            wrap_text("The quick brown fox jumps", node),
            {"text": "The quick\nbrown fox\njumps"},
        )
        # Lines within the width pass through with their original spacing.
        self.assertEqual(wrap_text("tiny  one", node), {"text": "tiny  one"})
        # A line longer than the width is re-wrapped with single spaces.
        self.assertEqual(wrap_text("short  line", node), {"text": "short line"})
        self.assertEqual(wrap_text("", node), {"text": ""})
        self.assertEqual(wrap_text("x\n", node), {"text": "x\n"})
        self.assertEqual(wrap_text("one\r\ntwo", node), {"text": "one\ntwo"})

    def test_wrap_break_long_words_and_reflow(self):
        node = make_node("wrap", 0, 0)
        node.update(wrapWidth=10, breakWords=True)
        self.assertEqual(
            wrap_text("supercalifragilistic", node), {"text": "supercalif\nragilistic"}
        )
        # Without breaking, an overlong word stands on its own row.
        node.update(breakWords=False)
        self.assertEqual(
            wrap_text("tiny supercalifragilistic end", node),
            {"text": "tiny\nsupercalifragilistic\nend"},
        )
        node.update(reflow=True)
        # Reflow joins consecutive nonblank lines; blank lines stay as breaks.
        self.assertEqual(
            wrap_text("a bb\ncc\ndd\n\neff gh", node), {"text": "a bb cc dd\n\neff gh"}
        )
        self.assertEqual(wrap_text("a\nb", node), {"text": "a b"})

    def test_number_lines_aligns_and_starts(self):
        node = make_node("number", 0, 0)
        self.assertEqual(
            number_lines("alpha\nbeta\ngamma", node),
            {"text": "1. alpha\n2. beta\n3. gamma"},
        )
        node.update(pad=False)
        self.assertEqual(number_lines("a\nb", node), {"text": "1. a\n2. b"})
        node.update(start=9, pad=True, separator=") ")
        self.assertEqual(number_lines("a\nb\nc", node), {"text": " 9) a\n10) b\n11) c"})
        # Blank lines keep their place; empty input has nothing to number.
        self.assertEqual(number_lines("", node), {"text": ""})
        # Padding comes from the highest number actually printed.
        self.assertEqual(number_lines("only\n", node), {"text": "9) only\n"})
        self.assertEqual(number_lines("\n\n", node), {"text": " 9) \n10) \n"})

    def test_word_frequency_counts_ranks_and_filters(self):
        node = make_node("wordfreq", 0, 0)
        node.update(top=0)
        sample = "The cat and the dog. Don't the cat!"
        # ignoreCase defaults on: The and the fold to one word.
        self.assertEqual(
            word_frequency(sample, node),
            {"text": "the: 3\ncat: 2\nand: 1\ndog: 1\ndon't: 1", "count": "5"},
        )
        node.update(top=2)
        self.assertEqual(word_frequency(sample, node)["text"], "the: 3\ncat: 2")
        node.update(top=0, minLength=4)
        self.assertEqual(word_frequency(sample, node), {"text": "don't: 1", "count": "1"})
        node.update(minLength=1, ignoreCase=False)
        # Case-sensitive: Cat/cat stay one word (same spelling), The splits off.
        self.assertEqual(
            word_frequency(sample, node)["text"],
            "cat: 2\nthe: 2\nDon't: 1\nThe: 1\nand: 1\ndog: 1",
        )
        node.update(rank="az", ignoreCase=True)
        self.assertEqual(word_frequency("b a b", node), {"text": "a: 1\nb: 2", "count": "2"})
        self.assertEqual(word_frequency("", node), {"text": "", "count": "0"})
        self.assertEqual(word_frequency("_ _", node)["text"], "")  # underscores are not words

    def test_compare_texts_reports_unified_changes(self):
        node = make_node("diff", 0, 0)
        a, b = "alpha\nbeta\ngamma\ndelta", "alpha\nBETA\ngamma\nepsilon"
        result = compare_texts(a, b, node)
        self.assertEqual(
            result["text"],
            "--- A\n+++ B\n@@ -1,4 +1,4 @@\n alpha\n-beta\n+BETA\n gamma\n-delta\n+epsilon",
        )
        self.assertEqual(result["count"], "4")  # two cuts and two additions
        node.update(context=0)
        self.assertEqual(
            compare_texts(a, b, node)["text"],
            "--- A\n+++ B\n@@ -2 +2 @@\n-beta\n+BETA\n@@ -4 +4 @@\n-delta\n+epsilon",
        )
        # Identical texts produce an empty report with zero changes.
        self.assertEqual(compare_texts("same", "same", node), {"text": "", "count": "0"})
        self.assertEqual(
            compare_texts("", "one line", node),
            {"text": "--- A\n+++ B\n@@ -0,0 +1 @@\n+one line", "count": "1"},
        )


class ToolWorkflows(unittest.TestCase):
    def setUp(self):
        self.store = isolated(self)

    def run_doc(self, doc):
        return execute(doc, root=self.store.root)

    def test_chain_and_fan_out(self):
        doc = tool_inputs()
        append(doc, "replace", "swap", 400, 0, pattern="  ", replacement=" ")
        append(doc, "extract", "pull", 400, 300, pattern=r"\w+", isRegex=True, separator="\n")
        append(doc, "stats", "count", 400, 600)
        append(doc, "display", "out", 780, 120)
        connect(doc, "source", "text", "swap", "text")
        connect(doc, "swap", "text", "pull", "text")
        connect(doc, "swap", "text", "count", "text")
        connect(doc, "pull", "text", "out", "text")
        _, values = self.run_doc(doc)
        self.assertEqual(values["swap"]["text"], "One two\nThree, four five.\n\nSix.")
        self.assertEqual(values["swap"]["count"], "1")
        self.assertEqual(values["pull"]["count"], "6")
        self.assertIn("Words: 6", values["count"]["text"])
        self.assertEqual(values["out"]["text"], values["pull"]["text"])
        swap = node_by_id(doc, "swap")
        self.assertEqual(ports(swap, True), ["text", "count"])
        self.assertEqual(ports(swap, False), ["text"])

    def test_counts_wire_as_plain_text(self):
        doc = tool_inputs()
        append(doc, "replace", "swap", 400, 0, pattern="o", replacement="0")
        append(doc, "display", "out", 780, 0)
        connect(doc, "source", "text", "swap", "text")
        connect(doc, "swap", "count", "out", "text")
        _, values = self.run_doc(doc)
        self.assertEqual(values["out"]["text"], "2")  # two lowercase o's; One starts uppercase
        # Tool ports are text: numbers cannot feed them.
        append(doc, "size", "dim", 0, 300)
        with self.assertRaises(WorkflowError):
            connect(doc, "dim", "width", "swap", "text")
        with self.assertRaises(WorkflowError):
            connect(doc, "swap", "count", "swap", "text")
        validate(doc)

    def test_unconfigured_nodes_fail_before_any_work(self):
        doc = tool_inputs()
        append(doc, "replace", "swap", 400, 0)
        append(doc, "extract", "pull", 400, 300, pattern="x")
        for key in ("swap", "pull"):
            connect(doc, "source", "text", key, "text")
        with self.assertRaises(WorkflowError):  # Replace Text has no pattern
            self.run_doc(doc)
        node_by_id(doc, "swap").update(pattern=" ", replacement=" ")  # identity swap
        node_by_id(doc, "pull").update(pattern="")  # now Extract has none
        with self.assertRaises(WorkflowError):
            self.run_doc(doc)
        node_by_id(doc, "pull").update(pattern="zzz")
        graph, values = self.run_doc(doc)
        self.assertEqual(values["pull"], {"text": "", "count": "0"})
        self.assertEqual(values["swap"]["text"], SAMPLE)
        self.assertEqual(values["swap"]["count"], "4")
        validate(graph)

    def test_sort_and_truncate_chain(self):
        doc = tool_inputs()
        append(doc, "sort", "lines", 400, 0, order="az")
        append(doc, "truncate", "trim", 400, 300, limit=3, by="words")
        append(doc, "display", "out", 780, 150)
        connect(doc, "source", "text", "lines", "text")
        connect(doc, "lines", "text", "trim", "text")
        connect(doc, "trim", "text", "out", "text")
        _, values = self.run_doc(doc)
        self.assertEqual(
            values["lines"]["text"], "\nOne  two\nSix.\nThree, four five."
        )
        self.assertEqual(values["trim"]["text"], "\nOne  two\nSix.…")
        self.assertEqual(values["out"]["text"], values["trim"]["text"])

    def test_normalize_case_and_shuffle_chain(self):
        doc = tool_inputs()
        append(doc, "normalize", "tidy", 400, 0, blanks="remove")
        append(doc, "case", "letters", 400, 300, letterCase="sentence")
        append(doc, "shuffle", "draw", 400, 600, seed="one")
        append(doc, "display", "out", 780, 150)
        connect(doc, "source", "text", "tidy", "text")
        connect(doc, "tidy", "text", "letters", "text")
        connect(doc, "letters", "text", "draw", "text")
        connect(doc, "draw", "text", "out", "text")
        _, values = self.run_doc(doc)
        self.assertEqual(values["tidy"]["text"], "One  two\nThree, four five.\nSix.")
        self.assertEqual(values["letters"]["text"], "One  two\nThree, four five.\nSix.")
        self.assertEqual(values["draw"]["text"], "Three, four five.\nOne  two\nSix.")
        self.assertEqual(values["out"]["text"], values["draw"]["text"])

    def test_wrap_number_and_wordfreq_chain(self):
        doc = tool_inputs()
        append(doc, "wrap", "fold", 400, 0, wrapWidth=20)
        append(doc, "number", "index", 400, 300, separator=", ", start=0)
        append(doc, "wordfreq", "tally", 400, 600, top=2, minLength=4)
        append(doc, "display", "out", 780, 150)
        connect(doc, "source", "text", "fold", "text")
        connect(doc, "fold", "text", "index", "text")
        connect(doc, "index", "text", "tally", "text")
        connect(doc, "tally", "text", "out", "text")
        graph, values = self.run_doc(doc)
        self.assertEqual(
            values["fold"]["text"],
            "One  two\nThree, four five.\n\nSix.",  # every line is already narrow
        )
        self.assertEqual(
            values["index"]["text"],
            "0, One  two\n1, Three, four five.\n2, \n3, Six.",
        )
        self.assertEqual(values["tally"]["count"], "3")
        # Ties fall back to A → Z, so five and four make the top two.
        self.assertEqual(values["tally"]["text"], "five: 1\nfour: 1")
        self.assertEqual(values["out"]["text"], values["tally"]["text"])
        tally = node_by_id(doc, "tally")
        self.assertEqual(ports(tally, True), ["text", "count"])
        validate(graph)
        # The distinct-count port wires as plain text like the other counters.
        append(doc, "display", "total", 780, 400)
        connect(doc, "tally", "count", "total", "text")
        _, values = self.run_doc(doc)
        self.assertEqual(values["total"]["text"], "3")

    def test_compare_texts_two_inputs_and_count_port(self):
        doc = blank()
        append(doc, "text", "draft", text="alpha\nbeta\ngamma")
        append(doc, "text", "revised", 0, 300, text="alpha\nBETA\ngamma")
        append(doc, "diff", "compare", 400, 150)
        append(doc, "display", "report", 780, 150)
        connect(doc, "draft", "text", "compare", "a")
        connect(doc, "revised", "text", "compare", "b")
        connect(doc, "compare", "text", "report", "text")
        graph, values = self.run_doc(doc)
        self.assertIn("-beta", values["compare"]["text"])
        self.assertIn("+BETA", values["compare"]["text"])
        self.assertEqual(values["compare"]["count"], "2")
        self.assertEqual(values["report"]["text"], values["compare"]["text"])
        node = node_by_id(doc, "compare")
        self.assertEqual(ports(node, True), ["text", "count"])
        self.assertEqual(ports(node, False), ["a", "b"])
        validate(graph)

    def test_field_validation(self):
        self.assertEqual(SEARCHERS, ("replace", "extract"))
        self.assertEqual(
            TEXT_TOOLS,
            (
                "replace",
                "extract",
                "stats",
                "sort",
                "truncate",
                "normalize",
                "case",
                "shuffle",
                "wrap",
                "number",
                "wordfreq",
                "diff",
            ),
        )
        for kind in TEXT_TOOLS:
            self.assertIn(kind, TITLES)
        doc = blank()
        append(doc, "replace", "swap", pattern="a", replacement="b", isRegex=True)
        append(
            doc,
            "extract",
            "pull",
            pattern="a",
            separator=", ",
            capture=2,
            ignoreCase=True,
            multiline=True,
        )
        append(doc, "sort", "lines", order="za", unique=True, ignoreCase=True)
        append(doc, "truncate", "trim", limit=50, by="characters", marker="…")
        append(
            doc,
            "normalize",
            "tidy",
            blanks="remove",
            tabs=True,
            tabSize=2,
            spaces=True,
            strip=True,
            endNewline=True,
        )
        append(doc, "case", "letters", letterCase="sentence")
        append(doc, "shuffle", "draw", seed="one", pick=3, unique=True, skipEmpty=True)
        append(doc, "wrap", "fold", wrapWidth=80, reflow=False, breakWords=True)
        append(doc, "number", "index", start=1, separator=". ", pad=True)
        append(doc, "wordfreq", "tally", top=25, minLength=1, ignoreCase=False, rank="count")
        append(doc, "diff", "compare", context=2)
        append(doc, "sort", "natural", order="az", natural=True)
        append(doc, "combine", "join", skipEmpty=True)
        validate(doc)
        for kind, extra in (
            ("replace", {"pattern": "a" * 10001}),
            ("replace", {"isRegex": 1}),
            ("extract", {"capture": 10}),
            ("extract", {"capture": -1}),
            ("extract", {"replacement": "no"}),
            ("extract", {"multiline": 1}),
            ("stats", {"pattern": "no"}),
            ("sort", {"order": "up"}),
            ("sort", {"unique": 1}),
            ("truncate", {"by": "bytes"}),
            ("truncate", {"limit": 0}),
            ("truncate", {"marker": "x" * 21}),
            ("normalize", {"blanks": "squash"}),
            ("normalize", {"tabSize": 9}),
            ("normalize", {"tabSize": 0}),
            ("normalize", {"trim": 1}),
            ("case", {"letterCase": "camel"}),
            ("case", {"letterCase": None}),
            ("shuffle", {"pick": -1}),
            ("shuffle", {"pick": 1.5}),
            ("shuffle", {"seed": "x" * 129}),
            ("shuffle", {"order": "az"}),
            ("shuffle", {"skipEmpty": 1}),
            ("text", {"seed": "13"}),
            ("stats", {"endNewline": True}),
            ("wrap", {"wrapWidth": 19}),
            ("wrap", {"wrapWidth": 201}),
            ("wrap", {"wrapWidth": 1.5}),
            ("wrap", {"reflow": 1}),
            ("wrap", {"breakWords": "yes"}),
            ("number", {"start": -1}),
            ("number", {"start": 1_000_001}),
            ("number", {"pad": 1}),
            ("wordfreq", {"top": -1}),
            ("wordfreq", {"minLength": 0}),
            ("wordfreq", {"minLength": 101}),
            ("wordfreq", {"rank": "frequency"}),
            ("wordfreq", {"ignoreCase": 1}),
            ("sort", {"ignoreCase": 1}),
            ("sort", {"natural": 1}),
            ("text", {"multiline": True}),
            ("diff", {"context": -1}),
            ("diff", {"context": 10}),
            ("diff", {"context": 1.5}),
            ("combine", {"skipEmpty": 1}),
        ):
            with self.subTest(kind=kind, extra=extra):
                doc = blank()
                node = {**make_node(kind, 0, 0), "id": "n", **extra}
                doc["nodes"].append(node)
                with self.assertRaises(WorkflowError):
                    validate(doc)
        doc = blank()
        append(doc, "text", "source", text="hi", pattern="a", isRegex=True)
        with self.assertRaises(WorkflowError):  # fields may not leak onto Text Input
            validate(doc)
        doc = blank()
        append(doc, "stats", "meter", ignoreCase=True)
        with self.assertRaises(WorkflowError):  # ignore case stays on search, sort and word frequency
            validate(doc)
        for kind, leak in (
            ("sort", {"wrapWidth": 80}),
            ("text", {"reflow": True}),
            ("shuffle", {"breakWords": True}),
            ("normalize", {"start": 1}),
            ("case", {"pad": True}),
            ("text", {"top": 5}),
            ("sort", {"minLength": 2}),
            ("shuffle", {"rank": "count"}),
            ("shuffle", {"natural": True}),
            ("sort", {"context": 2}),
        ):
            with self.subTest(kind=kind, leak=leak):
                doc = blank()
                node = {**make_node(kind, 0, 0), "id": "n", **leak}
                doc["nodes"].append(node)
                with self.assertRaises(WorkflowError):  # fields stay on their own kinds
                    validate(doc)


class ToolDesktop(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")
        cls.app.setStyleSheet(THEME)

    def setUp(self):
        self.window = Window(isolated(self))
        self.window.show()
        QTest.qWait(30)

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()

    def wait_run(self):
        for _ in range(150):
            QTest.qWait(10)
            if not self.window.running:
                return
        self.fail("Run did not finish")

    def test_cards_lite_and_inline_edits(self):
        w = self.window
        w.add_node("text")
        for kind in TEXT_TOOLS:
            w.add_node(kind)
        QTest.qWait(30)
        keys = {n["kind"]: n["id"] for n in w.doc["nodes"]}
        w.input_text(keys["text"], "draft")
        for kind in TEXT_TOOLS:
            w.wire(keys["text"], "text", keys[kind], "text")
        QTest.qWait(30)
        replace_card = w.view.cards[keys["replace"]].widget()
        by_name = {
            f.accessibleName(): f
            for f in replace_card.findChildren(QPlainTextEdit)
            if f.accessibleName()
        }
        by_name["Search for"].setPlainText("draft")
        by_name["Replace with"].setPlainText("version")
        node = node_by_id(w.doc, keys["replace"])
        self.assertEqual(node["pattern"], "draft")
        self.assertEqual(node["replacement"], "version")
        extract_card = w.view.cards[keys["extract"]].widget()
        field = next(
            f
            for f in extract_card.findChildren(QPlainTextEdit)
            if f.accessibleName() == "Search for"
        )
        field.setPlainText(r"\w+")
        w.patch(keys["extract"], {"isRegex": True})
        QTest.qWait(30)
        # The three new tools patch their inline controls immediately.
        from PyQt6.QtWidgets import QCheckBox, QComboBox, QLineEdit, QSpinBox

        case_card = w.view.cards[keys["case"]].widget()
        combo = next(
            c for c in case_card.findChildren(QComboBox) if c.accessibleName() == "Letter case"
        )
        combo.setCurrentIndex(2)  # Title Case
        self.assertEqual(node_by_id(w.doc, keys["case"])["letterCase"], "title")
        norm_card = w.view.cards[keys["normalize"]].widget()
        toggle = next(
            b for b in norm_card.findChildren(QCheckBox) if b.text() == "Tabs to spaces"
        )
        toggle.setChecked(True)
        self.assertTrue(node_by_id(w.doc, keys["normalize"])["tabs"])
        shuf_card = w.view.cards[keys["shuffle"]].widget()
        seed = next(
            f for f in shuf_card.findChildren(QLineEdit) if f.accessibleName() == "Shuffle seed"
        )
        seed.setText("one")
        self.assertEqual(node_by_id(w.doc, keys["shuffle"])["seed"], "one")
        # The three new tools patch their inline controls immediately.
        wrap_card = w.view.cards[keys["wrap"]].widget()
        spin = next(
            b for b in wrap_card.findChildren(QSpinBox) if b.accessibleName() == "Wrap width"
        )
        spin.setValue(24)
        self.assertEqual(node_by_id(w.doc, keys["wrap"])["wrapWidth"], 24)
        toggle = next(
            b for b in wrap_card.findChildren(QCheckBox) if b.text() == "Reflow paragraphs"
        )
        toggle.setChecked(True)
        self.assertTrue(node_by_id(w.doc, keys["wrap"])["reflow"])
        num_card = w.view.cards[keys["number"]].widget()
        spin = next(
            b for b in num_card.findChildren(QSpinBox) if b.accessibleName() == "Start number"
        )
        spin.setValue(0)
        self.assertEqual(node_by_id(w.doc, keys["number"])["start"], 0)
        field = next(
            f for f in num_card.findChildren(QLineEdit) if f.accessibleName() == "Number separator"
        )
        field.setText(") ")
        self.assertEqual(node_by_id(w.doc, keys["number"])["separator"], ") ")
        freq_card = w.view.cards[keys["wordfreq"]].widget()
        combo = next(
            c for c in freq_card.findChildren(QComboBox) if c.accessibleName() == "Report order"
        )
        combo.setCurrentIndex(1)  # A → Z
        self.assertEqual(node_by_id(w.doc, keys["wordfreq"])["rank"], "az")
        diff_card = w.view.cards[keys["diff"]].widget()
        spin = next(
            b for b in diff_card.findChildren(QSpinBox) if b.accessibleName() == "Context lines"
        )
        spin.setValue(0)
        self.assertEqual(node_by_id(w.doc, keys["diff"])["context"], 0)
        # Compare needs both inputs; wire the same source into A and B.
        w.wire(keys["text"], "text", keys["diff"], "a")
        w.wire(keys["text"], "text", keys["diff"], "b")
        w.run()
        self.wait_run()
        self.assertEqual(w.results[keys["replace"]]["text"], "version")
        self.assertEqual(w.results[keys["replace"]]["count"], "1")
        self.assertTrue(w.results[keys["extract"]]["count"].isdigit())
        self.assertIn("Words: 1", w.results[keys["stats"]]["text"])
        self.assertEqual(w.results[keys["sort"]]["text"], "draft")
        self.assertEqual(w.results[keys["truncate"]]["text"], "draft")
        self.assertEqual(w.results[keys["normalize"]]["text"], "draft")
        self.assertEqual(w.results[keys["case"]]["text"], "Draft")
        self.assertEqual(w.results[keys["shuffle"]]["text"], "draft")
        self.assertEqual(w.results[keys["wrap"]]["text"], "draft")
        self.assertEqual(w.results[keys["number"]]["text"], "0) draft")
        self.assertEqual(w.results[keys["wordfreq"]]["text"], "draft: 1")
        self.assertEqual(w.results[keys["wordfreq"]]["count"], "1")
        # A wired against itself: identical texts produce an empty diff.
        self.assertEqual(w.results[keys["diff"]]["text"], "")
        self.assertEqual(w.results[keys["diff"]]["count"], "0")
        w.patch(keys["truncate"], {"limit": 1})  # "draft" has one word: no cut
        QTest.qWait(20)
        w.run()
        self.wait_run()
        self.assertEqual(w.results[keys["truncate"]]["text"], "draft")
        w.switch(1)
        self.assertEqual(len(w.lite.widget().findChildren(QPlainTextEdit)), 13)
        w.switch(0)

    def test_extract_settings_dialog_separator_flow(self):
        from PyQt6.QtWidgets import QComboBox

        from nodeway.dialogs import Form, _pick_separator, extract_settings
        from nodeway.model import SEPARATORS

        w = self.window
        w.add_node("extract")
        node = w.doc["nodes"][0]
        node.update(separator="~", pattern="x")
        combo = QComboBox()
        combo.addItems([*SEPARATORS, "Custom…"])
        with patch("nodeway.dialogs.ask", return_value=" | "):
            _pick_separator(w, combo, "Custom…", "~")
        self.assertEqual(combo.property("custom"), " | ")
        # A named choice after a custom one must clear the stale custom value.
        _pick_separator(w, combo, "Comma", "~")
        self.assertIsNone(combo.property("custom"))
        # A custom entry matching a named separator selects that name instead.
        with patch("nodeway.dialogs.ask", return_value=" "):
            _pick_separator(w, combo, "Custom…", "~")
        self.assertIsNone(combo.property("custom"))
        self.assertEqual(combo.currentText(), "Space")
        # The accepted form returns a complete patch for the working copy.
        with patch.object(Form, "exec", return_value=True):
            result = extract_settings(w, node)
        self.assertEqual(
            result,
            {
                "pattern": "x",
                "isRegex": False,
                "ignoreCase": False,
                "multiline": False,
                "separator": "~",
                "capture": 0,
            },
        )

    def test_new_tool_settings_dialogs_return_patches(self):
        from nodeway.dialogs import (
            Form,
            diff_settings,
            number_settings,
            wrap_settings,
            wordfreq_settings,
        )

        w = self.window
        for kind, key in (
            ("wrap", "fold"),
            ("number", "index"),
            ("wordfreq", "tally"),
            ("diff", "compare"),
        ):
            w.add_node(kind)
            QTest.qWait(10)
        keys = {n["kind"]: n["id"] for n in w.doc["nodes"]}
        with patch.object(Form, "exec", return_value=True):
            self.assertEqual(
                wrap_settings(w, node_by_id(w.doc, keys["wrap"])),
                {"wrapWidth": 80, "reflow": False, "breakWords": False},
            )
            self.assertEqual(
                number_settings(w, node_by_id(w.doc, keys["number"])),
                {"start": 1, "separator": ". ", "pad": True},
            )
            self.assertEqual(
                wordfreq_settings(w, node_by_id(w.doc, keys["wordfreq"])),
                {"top": 25, "minLength": 1, "rank": "count", "ignoreCase": True},
            )
            self.assertEqual(
                diff_settings(w, node_by_id(w.doc, keys["diff"])), {"context": 1}
            )
        # Each dialog patches its own node through the Lite Settings button.
        with patch.object(Form, "exec", return_value=True):
            w.text_options(keys["number"])
        self.assertEqual(node_by_id(w.doc, keys["number"])["separator"], ". ")

    def test_example_opens_runs_and_reports(self):
        from nodeway.examples import open_example

        w = self.window
        w.open_doc(open_example("text-cleanup"))
        QTest.qWait(40)
        self.assertEqual(len(w.view.cards), 7)
        w.run()
        self.wait_run()
        clean = w.results["clean"]["text"]
        self.assertNotIn("  ", clean)
        self.assertNotIn("@example", clean)
        self.assertIn("[address]", clean)
        self.assertIn("\n\n", clean)  # paragraph structure survives the cleanup
        self.assertEqual(
            w.results["list"]["text"],
            "hiking.editor@example.com, map.room@example.org, map.room@example.org",
        )
        self.assertEqual(w.results["spaces"]["count"], "25")
        self.assertEqual(w.results["mask"]["count"], "3")
        self.assertEqual(w.results["addresses"]["count"], "3")
        report = w.results["measure"]["text"]
        for line in ("Words: 39", "Lines: 7", "Sentences: 3", "Paragraphs: 3"):
            self.assertIn(line, report)


if __name__ == "__main__":
    unittest.main()
