"""Offline coverage for the twenty-seven local text tools."""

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
    dedupe_lines,
    escape_text,
    extract_matches,
    filter_lines,
    fill_template,
    indent_lines,
    join_lines,
    list_filter,
    normalize_text,
    number_lines,
    replace_text,
    reverse_lines,
    shuffle_lines,
    slice_lines,
    sort_lines,
    split_text,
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

    def test_extract_skips_optional_groups_that_did_not_match(self):
        node = make_node("extract", 0, 0)
        # An optional group that skipped a match is a position without content:
        # it joins nothing instead of crashing the run.
        node.update(pattern=r"(a)(x)?", isRegex=True, capture=2)
        self.assertEqual(extract_matches("a ax a", node), {"text": "x", "count": "1"})
        node.update(pattern=r"(\w)-(\d+)?", capture=2)
        self.assertEqual(
            extract_matches("v1- and v2-3", node), {"text": "3", "count": "1"}
        )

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

    def test_sort_length_orders_fall_back_to_spelling(self):
        node = make_node("sort", 0, 0)
        node.update(order="short")
        self.assertEqual(
            sort_lines("banana\nkiwi\napple\nfig\n", node)["text"].splitlines(),
            ["fig", "kiwi", "apple", "banana"],
        )
        node.update(order="long")
        self.assertEqual(
            sort_lines("banana\nkiwi\napple\nfig\n", node)["text"].splitlines(),
            ["banana", "apple", "kiwi", "fig"],
        )
        # Equally long lines fall back to A → Z in either direction, and
        # Ignore case only changes the comparison, never the spelling.
        node.update(order="short", ignoreCase=True)
        self.assertEqual(
            sort_lines("bb\nAA\naa\nAA\n", node)["text"].splitlines(),
            ["AA", "aa", "AA", "bb"],
        )
        # Natural numbers breaks ties between equally long lines.
        node.update(order="short", ignoreCase=False, natural=True)
        self.assertEqual(
            sort_lines("a10\na2\nbb\na1\n", node)["text"].splitlines(),
            ["a1", "a2", "bb", "a10"],
        )
        # Unique and length order combine: the first copy wins before sorting.
        node.update(order="long", natural=False, unique=True, ignoreCase=True)
        self.assertEqual(
            sort_lines("bb\nAA\naa\nAA\ncc\n", node)["text"].splitlines(),
            ["AA", "bb", "cc"],
        )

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
        # A curly apostrophe joins the word exactly like the straight one.
        self.assertEqual(
            change_case("don’t well—known o’brien", node),
            {"text": "Don’t Well—Known O’brien"},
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
        # A blank-only list leaves nothing to terminate: no lone newline out.
        node.update(skipEmpty=True)
        self.assertEqual(shuffle_lines("\n \n\n", node), {"text": ""})

    def test_stats_report(self):
        report = text_stats("One two three.\nFour five!\n\nSix seven eight?")
        for line in (
            "Characters: 43",
            "Without whitespace: 35",
            "Words: 8",
            "Distinct words: 8",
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
        self.assertIn("Distinct words: 0", empty)
        # Distinct words fold case, so The, the and CAT, cat count once.
        folded = text_stats("The cat and the dog met a CAT")
        self.assertIn("Words: 8", folded)
        self.assertIn("Distinct words: 6", folded)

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

    def test_fill_template_slots_repeats_and_keep(self):
        node = make_node("template", 0, 0)
        self.assertEqual(
            fill_template("{a} and {a} meet {b}.", {"a": "Ada", "b": "Grace"}, node),
            {"text": "Ada and Ada meet Grace."},
        )
        # An unwired slot becomes empty; a repeat of it is empty as well.
        self.assertEqual(fill_template("A: {a} B: {b}", {"a": "x"}, node)["text"], "A: x B: ")
        # Keep prints unwired placeholders as written, for visible drafts.
        node.update(keepUnused=True)
        self.assertEqual(
            fill_template("A: {a} B: {b} {c} {d}", {"a": "x"}, node)["text"],
            "A: x B: {b} {c} {d}",
        )
        # Braces that are not one of the four placeholders are data.
        self.assertEqual(fill_template("{e} {a} {} {word}", {"a": "x"}, node)["text"], "{e} x {} {word}")
        # A wired value is never rescanned, so a brace inside prints as written.
        node.update(keepUnused=False)
        self.assertEqual(fill_template("{a}!", {"a": "use {b} here"}, node)["text"], "use {b} here!")
        # An empty pattern or empty text stays empty.
        self.assertEqual(fill_template("", {"a": "x"}, node), {"text": ""})
        self.assertEqual(fill_template("plain text", {}, node), {"text": "plain text"})

    def test_slice_lines_modes_and_edges(self):
        node = make_node("slice", 0, 0)
        lines = "one\ntwo\nthree\nfour\nfive"
        self.assertEqual(slice_lines(lines, node)["text"], "one\ntwo\nthree\nfour\nfive")
        node.update(sliceCount=2)
        self.assertEqual(
            slice_lines(lines, node), {"text": "one\ntwo", "count": "2"},
        )
        node.update(mode="last")
        self.assertEqual(slice_lines(lines, node), {"text": "four\nfive", "count": "2"})
        # A slice bigger than the text keeps every line; 0 keeps nothing.
        node.update(sliceCount=99)
        self.assertEqual(slice_lines(lines, node)["count"], "5")
        node.update(sliceCount=0)
        self.assertEqual(slice_lines(lines, node), {"text": "", "count": "0"})
        node.update(mode="skip", sliceCount=2)
        self.assertEqual(slice_lines(lines, node)["text"], "three\nfour\nfive")
        node.update(sliceCount=0)  # skipping nothing keeps everything
        self.assertEqual(slice_lines(lines, node)["count"], "5")
        node.update(mode="every", sliceCount=2)
        self.assertEqual(slice_lines(lines, node)["text"], "one\nthree\nfive")
        node.update(sliceCount=1)
        self.assertEqual(slice_lines(lines, node)["count"], "5")
        node.update(sliceCount=0)  # step 0 behaves like step 1
        self.assertEqual(slice_lines(lines, node)["count"], "5")
        # Blank lines are spacing: skipping them changes the count and the cut.
        node.update(mode="first", sliceCount=3, skipEmpty=True)
        self.assertEqual(
            slice_lines("a\n\nb\n \nc\nd\n", node), {"text": "a\nb\nc\n", "count": "3"},
        )
        # A trailing newline survives, as in the other line tools.
        self.assertTrue(slice_lines("a\nb\nc\n", node)["text"].endswith("\n"))
        self.assertEqual(slice_lines("", node), {"text": "", "count": "0"})
        # Keeping nothing leaves nothing to terminate: no lone newline out.
        self.assertEqual(slice_lines("a\nb\n", {**node, "sliceCount": 0}), {"text": "", "count": "0"})

    def test_indent_lines_add_remove_and_blanks(self):
        node = make_node("indent", 0, 0)
        self.assertEqual(
            indent_lines("a\n\n  b\n", node),
            {"text": "    a\n\n      b\n"},
        )
        # Blank lines keep their place and never gain trailing spaces.
        self.assertEqual(indent_lines("\n", node), {"text": "\n"})
        self.assertEqual(indent_lines("", node), {"text": ""})
        node.update(dedent=True)
        # A line with less indentation than requested loses only what it has.
        self.assertEqual(
            indent_lines("    a\n b\nc\n  \n", node),
            {"text": "a\nb\nc\n  \n"},
        )
        node.update(indentWidth=2)
        self.assertEqual(
            indent_lines("    a\n b\nc", node),
            {"text": "  a\nb\nc"},
        )
        node.update(indentWidth=16, dedent=False)
        self.assertEqual(indent_lines("x", node), {"text": "                x"})

    def test_escape_text_xml_json_and_quotes(self):
        node = make_node("escape", 0, 0)
        # & is escaped first, in one pass, so entities are never escaped twice.
        self.assertEqual(
            escape_text("Tom & Jerry <b>&amp;</b>", node),
            {"text": "Tom &amp; Jerry &lt;b&gt;&amp;amp;&lt;/b&gt;", "count": "6"},
        )
        self.assertEqual(escape_text("plain text", node), {"text": "plain text", "count": "0"})
        self.assertEqual(escape_text("", node), {"text": "", "count": "0"})
        node.update(escapeQuotes=True)
        self.assertEqual(
            escape_text('\"it\" & \'so\'', node),
            {"text": "&quot;it&quot; &amp; &apos;so&apos;", "count": "5"},
        )
        node.update(escapeMode="json", escapeQuotes=False)
        self.assertEqual(
            escape_text('line1\nline2\t"q" \\ \x01', node),
            {"text": 'line1\\nline2\\t\\"q\\" \\\\ \\u0001', "count": "6"},
        )
        # Quotes are always part of a JSON string; the switch changes nothing.
        node.update(escapeQuotes=True)
        self.assertEqual(escape_text('"', node), {"text": '\\"', "count": "1"})
        # Unicode text passes through untouched.
        self.assertEqual(escape_text("don’t — 中", node), {"text": "don’t — 中", "count": "0"})

    def test_join_lines_separator_skip_and_trim(self):
        node = make_node("join", 0, 0)
        # The default separator is a comma and a space.
        self.assertEqual(
            join_lines("red\nblue\ngreen", node),
            {"text": "red, blue, green", "count": "3"},
        )
        node.update(separator=" | ")
        self.assertEqual(
            join_lines("red\nblue\ngreen\n", node),
            {"text": "red | blue | green", "count": "3"},
        )
        # The joined result is one string: the source's trailing newline is
        # part of the line structure the join replaces, not a terminator.
        node.update(separator="")
        self.assertEqual(join_lines("a\nb", node), {"text": "ab", "count": "2"})
        # Blank lines are spacing: skipped on request, kept otherwise.
        node.update(separator="\n", skipEmpty=True)
        self.assertEqual(
            join_lines("a\n\n \nb\n", node),
            {"text": "a\nb", "count": "2"},
        )
        node.update(skipEmpty=False)
        # A newline separator keeps the blank line's place between the parts.
        self.assertEqual(join_lines("a\n\nb\n", node), {"text": "a\n\nb", "count": "3"})
        # Trim takes only spaces and tabs from each line's ends.
        node.update(separator=", ", trim=True, skipEmpty=False)
        self.assertEqual(
            join_lines(" padded \n\ttabs\t\n", node),
            {"text": "padded, tabs", "count": "2"},
        )
        # Empty text joins to an empty string with zero parts.
        self.assertEqual(join_lines("", node), {"text": "", "count": "0"})

    def test_dedupe_lines_keeps_first_copy(self):
        node = make_node("dedupe", 0, 0)
        self.assertEqual(
            dedupe_lines("a\nb\na\nB\n", node),
            {"text": "a\nb\nB\n", "count": "1"},
        )
        # Case folding compares without changing the kept line's spelling.
        node.update(ignoreCase=True)
        self.assertEqual(
            dedupe_lines("The\nthe\nTHE\ndot\nThe\n", node),
            {"text": "The\ndot\n", "count": "3"},
        )
        # Blank lines are ordinary lines: the first blank survives, a
        # different-width blank is distinct, later same-width blanks repeat.
        node.update(ignoreCase=False)
        self.assertEqual(
            dedupe_lines("a\n\n \nb\n\n", node),
            {"text": "a\n\n \nb\n", "count": "1"},
        )
        # No trailing newline in, no trailing newline out.
        self.assertEqual(dedupe_lines("x\nx", node), {"text": "x", "count": "1"})
        self.assertEqual(dedupe_lines("", node), {"text": "", "count": "0"})
        self.assertEqual(dedupe_lines("solo", node), {"text": "solo", "count": "0"})

    def test_reverse_lines_flips_order(self):
        node = make_node("reverse", 0, 0)
        self.assertEqual(
            reverse_lines("one\ntwo\nthree\n", node),
            {"text": "three\ntwo\none\n", "count": "3"},
        )
        self.assertEqual(reverse_lines("solo", node), {"text": "solo", "count": "1"})
        self.assertEqual(reverse_lines("", node), {"text": "", "count": "0"})
        # Blank lines are spacing: flip only the rows that carry content.
        node.update(skipEmpty=True)
        self.assertEqual(
            reverse_lines("a\n\nb\n \nc\n", node),
            {"text": "c\nb\na\n", "count": "3"},
        )
        self.assertEqual(reverse_lines("\n \n", node), {"text": "", "count": "0"})

    def test_wrap_keeps_whitespace_only_lines_in_place(self):
        node = make_node("wrap", 0, 0)
        node.update(wrapWidth=10)
        # A whitespace-only line longer than the width is blank spacing with
        # no words to fold: it keeps its place instead of vanishing.
        self.assertEqual(
            wrap_text("a\n" + " " * 30 + "\nb\n", node),
            {"text": "a\n" + " " * 30 + "\nb\n"},
        )
        # A line with words still folds, exactly as before.
        self.assertEqual(
            wrap_text("one two three\n" + " " * 30 + "\nfour", node)["text"].splitlines()[0],
            "one two",
        )

    def test_list_filter_shared_except_and_case(self):
        node = make_node("listfilter", 0, 0)
        self.assertEqual(
            list_filter("red\ngreen\nblue\nred\n", "green\nblue\n", node),
            {"text": "green\nblue\n", "count": "2"},
        )
        # Except drops exactly the listed lines and keeps everything else.
        node.update(mode="except")
        self.assertEqual(
            list_filter("red\ngreen\nblue\nred\n", "green\nblue\n", node),
            {"text": "red\nred\n", "count": "2"},
        )
        # Ignore case compares without changing the kept lines.
        node.update(mode="shared", ignoreCase=True)
        self.assertEqual(
            list_filter("Red\nGREEN\nblue\n", "red\ngreen\n", node),
            {"text": "Red\nGREEN\n", "count": "2"},
        )
        # The list's blank lines are never entries, but the text's blanks are
        # ordinary lines: they cannot be listed, so Shared drops them and
        # Except keeps them.
        node.update(ignoreCase=False)
        self.assertEqual(
            list_filter("a\n\nb\n", "\na\n \n", node), {"text": "a\n", "count": "1"}
        )
        node.update(mode="except")
        self.assertEqual(
            list_filter("a\n\nb\n", "a\n", node), {"text": "\nb\n", "count": "2"}
        )
        # An empty list keeps nothing in Shared mode and everything in Except.
        node.update(mode="shared")
        self.assertEqual(list_filter("a\nb\n", "", node), {"text": "", "count": "0"})
        node.update(mode="except")
        self.assertEqual(list_filter("a\nb\n", "", node), {"text": "a\nb\n", "count": "2"})
        # No trailing newline in, no trailing newline out. Repeated lines of
        # the text are each tested, so both copies survive a shared match.
        node.update(mode="shared")
        self.assertEqual(list_filter("x\nx", "x", node), {"text": "x\nx", "count": "2"})
        self.assertEqual(list_filter("x\ny", "x", node), {"text": "x", "count": "1"})

    def test_split_text_separator_trim_and_empties(self):
        node = make_node("split", 0, 0)
        # The bare comma splits lists with or without spaces; trim cleans up.
        self.assertEqual(
            split_text("red, blue ,green", node),
            {"text": "red\nblue\ngreen", "count": "3"},
        )
        # Empty parts — the gaps between neighboring separators — are dropped.
        self.assertEqual(
            split_text("a,b,,c,", node), {"text": "a\nb\nc", "count": "3"}
        )
        node.update(keepEmpty=True)
        self.assertEqual(
            split_text("a,b,,c,", node), {"text": "a\nb\n\nc\n", "count": "5"}
        )
        # Trim takes line breaks too, so a blank-line separator keeps paragraphs.
        node.update(separator="\n\n", keepEmpty=False)
        self.assertEqual(
            split_text("para one\n\n\n\npara two", node),
            {"text": "para one\npara two", "count": "2"},
        )
        # Without trim the parts keep their exact spacing at the ends.
        node.update(separator=",", trim=False, keepEmpty=False)
        self.assertEqual(
            split_text("a , b", node), {"text": "a \n b", "count": "2"}
        )
        # A final newline is a terminator, not an empty part.
        node.update(trim=True)
        self.assertEqual(split_text("a,b\n", node), {"text": "a\nb", "count": "2"})
        self.assertEqual(split_text("", node), {"text": "", "count": "0"})
        self.assertEqual(split_text("no separator", node)["count"], "1")
        # The empty separator cannot cut anything: the run stops with a message.
        node.update(separator="")
        with self.assertRaises(WorkflowError):
            split_text("abc", node)

    def test_filter_lines_keeps_removes_and_anchors(self):
        node = make_node("filter", 0, 0)
        node.update(pattern="todo")
        self.assertEqual(
            filter_lines("keep\nTODO: fix\nkeep too\ntodo list\n", node),
            {"text": "todo list\n", "count": "1"},
        )
        # Ignore case compares without changing the lines.
        node.update(ignoreCase=True)
        self.assertEqual(
            filter_lines("keep\nTODO: fix\nkeep too\ntodo list\n", node),
            {"text": "TODO: fix\ntodo list\n", "count": "2"},
        )
        # Remove matching lines keeps everything else instead.
        node.update(invert=True)
        self.assertEqual(
            filter_lines("keep\nTODO: fix\nkeep too\ntodo list\n", node),
            {"text": "keep\nkeep too\n", "count": "2"},
        )
        # Each line is searched on its own: ^ and $ anchor at its ends.
        node.update(pattern=r"^\d+$", isRegex=True, invert=False, ignoreCase=False)
        self.assertEqual(
            filter_lines("123\nabc\n45\nx1\n", node),
            {"text": "123\n45\n", "count": "2"},
        )
        # Literal mode finds exactly what is typed, and an empty pattern is
        # an error, exactly as in Replace Text.
        node.update(pattern="[a]", isRegex=False)
        self.assertEqual(
            filter_lines("[a]\na\n", node), {"text": "[a]\n", "count": "1"}
        )
        node.update(pattern="")
        with self.assertRaises(WorkflowError):
            filter_lines("abc", node)
        # A pattern that matches nothing keeps nothing, and no lone newline
        # survives when every line is dropped.
        node.update(pattern="zzz")
        self.assertEqual(filter_lines("a\nb\n", node), {"text": "", "count": "0"})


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

    def test_fill_template_slice_chain_and_count_port(self):
        doc = blank()
        append(doc, "text", "who", text="lighthouse")
        append(doc, "text", "how", 0, 200, text="ink and wash")
        append(doc, "text", "what", 0, 400, text="a storm-lit cliff")
        append(doc, "template", "form", 380, 120, text="Subject: {a}\nStyle: {b}\nPlace: {c}")
        append(doc, "slice", "trim", 700, 120, mode="first", sliceCount=2)
        append(doc, "display", "out", 1020, 120)
        append(doc, "display", "solo", 1020, 380)
        connect(doc, "who", "text", "form", "a")
        connect(doc, "how", "text", "form", "b")
        connect(doc, "what", "text", "form", "c")
        connect(doc, "form", "text", "trim", "text")
        connect(doc, "trim", "text", "out", "text")
        connect(doc, "trim", "count", "solo", "text")
        _, values = self.run_doc(doc)
        self.assertEqual(
            values["form"]["text"],
            "Subject: lighthouse\nStyle: ink and wash\nPlace: a storm-lit cliff",
        )
        self.assertEqual(values["trim"]["text"], "Subject: lighthouse\nStyle: ink and wash")
        self.assertEqual(values["trim"]["count"], "2")
        self.assertEqual(values["out"]["text"], values["trim"]["text"])
        self.assertEqual(values["solo"]["text"], "2")
        form, trim = (node_by_id(doc, key) for key in ("form", "trim"))
        self.assertEqual(ports(form, False), ["a", "b", "c", "d"])
        self.assertEqual(ports(trim, True), ["text", "count"])
        # A number output cannot feed a text input.
        with self.assertRaises(WorkflowError):
            connect(doc, "trim", "count", "trim", "text")
        validate(doc)

    def test_fill_template_with_blank_pattern_and_unwired_slots(self):
        doc = blank()
        append(doc, "text", "only", text="one text")
        append(doc, "template", "form", 380, 60, text="Start: {a} — end: {d}")
        append(doc, "display", "out", 700, 60)
        connect(doc, "only", "text", "form", "a")
        connect(doc, "form", "text", "out", "text")
        _, values = self.run_doc(doc)
        self.assertEqual(values["form"]["text"], "Start: one text — end: ")
        node_by_id(doc, "form")["keepUnused"] = True
        _, values = self.run_doc(doc)
        self.assertEqual(values["form"]["text"], "Start: one text — end: {d}")
        node_by_id(doc, "form")["text"] = ""
        _, values = self.run_doc(doc)
        self.assertEqual(values["form"]["text"], "")

    def test_indent_and_escape_chain_with_count_port(self):
        doc = tool_inputs()
        append(doc, "escape", "markup", 400, 0, escapeQuotes=True)
        append(doc, "indent", "shift", 700, 0, indentWidth=2)
        append(doc, "display", "out", 1000, 0)
        append(doc, "display", "solo", 1000, 300)
        connect(doc, "source", "text", "markup", "text")
        connect(doc, "markup", "text", "shift", "text")
        connect(doc, "shift", "text", "out", "text")
        connect(doc, "markup", "count", "solo", "text")
        _, values = self.run_doc(doc)
        # One  two\nThree, four five.\n\nSix. — only the comma-side <> & would escape;
        # the sample has none, so the count is zero and the text passes through.
        self.assertEqual(values["markup"]["count"], "0")
        self.assertEqual(
            values["shift"]["text"],
            "  One  two\n  Three, four five.\n\n  Six.",
        )
        self.assertEqual(values["solo"]["text"], "0")
        markup, shift = (node_by_id(doc, key) for key in ("markup", "shift"))
        self.assertEqual(ports(markup, True), ["text", "count"])
        self.assertEqual(ports(shift, True), ["text"])
        self.assertEqual(ports(markup, False), ["text"])
        # Escaping user text before wrapping it in tags keeps & and < readable.
        append(doc, "text", "title", 0, 600, text="Tom & Jerry <lighthouse keeper>")
        tag = append(doc, "combine", "tag", 700, 300, separator="\n")
        tag["entries"] = [{"id": "body", "prefix": "<title>", "postfix": "</title>"}]
        append(doc, "xml", "parser", 1000, 300, tags=["title"])
        connect(doc, "title", "text", "markup", "text")
        connect(doc, "markup", "text", "tag", "body")
        connect(doc, "tag", "text", "parser", "text")
        _, values = self.run_doc(doc)
        self.assertEqual(values["markup"]["count"], "3")  # &, < and > from the keeper line
        self.assertEqual(values["parser"]["title"], "Tom & Jerry <lighthouse keeper>")
        validate(doc)

    def test_dedupe_reverse_join_chain_with_count_port(self):
        # A list with repeated, case-varied and blank rows becomes one tag line.
        doc = blank()
        append(doc, "text", "log", text="first\nFIRST\nsecond\n\nfirst\nthird\n")
        append(doc, "dedupe", "unique", 400, 0, ignoreCase=True)
        append(doc, "reverse", "flip", 700, 0, skipEmpty=True)
        append(doc, "join", "merge", 1000, 0, separator=", ")
        append(doc, "display", "out", 1300, 0)
        append(doc, "display", "solo", 1300, 300)
        connect(doc, "log", "text", "unique", "text")
        connect(doc, "unique", "text", "flip", "text")
        connect(doc, "flip", "text", "merge", "text")
        connect(doc, "merge", "text", "out", "text")
        connect(doc, "unique", "count", "solo", "text")
        _, values = self.run_doc(doc)
        # Dedupe keeps first, second, the first blank and third (case folded):
        # FIRST and the second first are repeats, so two lines are removed.
        # Reverse then skips the blank and flips the order; join assembles one
        # comma-separated tag line.
        self.assertEqual(values["unique"]["text"], "first\nsecond\n\nthird\n")
        self.assertEqual(values["unique"]["count"], "2")
        self.assertEqual(values["flip"]["text"], "third\nsecond\nfirst\n")
        self.assertEqual(values["flip"]["count"], "3")
        self.assertEqual(values["merge"]["text"], "third, second, first")
        self.assertEqual(values["merge"]["count"], "3")
        self.assertEqual(values["out"]["text"], "third, second, first")
        self.assertEqual(values["solo"]["text"], "2")
        unique, flip, merge = (node_by_id(doc, key) for key in ("unique", "flip", "merge"))
        self.assertEqual(ports(unique, True), ["text", "count"])
        self.assertEqual(ports(flip, True), ["text", "count"])
        self.assertEqual(ports(merge, True), ["text", "count"])
        self.assertEqual(ports(merge, False), ["text"])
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

    def test_split_filter_chain_with_count_ports(self):
        doc = blank()
        append(doc, "text", "tags", text="red, green, red , blue, GREEN")
        append(doc, "split", "cut", 400, 0, separator=",")
        append(doc, "filter", "pick", 700, 0, pattern="red", ignoreCase=True)
        append(doc, "display", "out", 1000, 0)
        append(doc, "display", "counted", 1000, 300)
        connect(doc, "tags", "text", "cut", "text")
        connect(doc, "cut", "text", "pick", "text")
        connect(doc, "pick", "text", "out", "text")
        connect(doc, "pick", "count", "counted", "text")
        _, values = self.run_doc(doc)
        # Split trims each part and drops empties; filter keeps the red tags.
        # The split result carries no trailing newline, so neither does the
        # filtered one.
        self.assertEqual(values["cut"]["text"], "red\ngreen\nred\nblue\nGREEN")
        self.assertEqual(values["cut"]["count"], "5")
        self.assertEqual(values["pick"]["text"], "red\nred")
        self.assertEqual(values["pick"]["count"], "2")
        self.assertEqual(values["counted"]["text"], "2")
        cut, pick = (node_by_id(doc, key) for key in ("cut", "pick"))
        self.assertEqual(ports(cut, True), ["text", "count"])
        self.assertEqual(ports(pick, True), ["text", "count"])
        self.assertEqual(ports(pick, False), ["text"])
        validate(doc)
        # The empty separator cannot cut: the run stops locally with a message.
        node_by_id(doc, "cut").update(separator="")
        with self.assertRaises(WorkflowError):
            self.run_doc(doc)

    def test_list_filter_two_inputs_and_count_port(self):
        doc = blank()
        append(doc, "text", "tags", text="red\ngreen\nblue\nred\n")
        append(doc, "text", "blocklist", x=0, y=300, text="red")
        append(doc, "listfilter", "sift", 400, 0, mode="except")
        append(doc, "display", "out", 700, 0)
        append(doc, "display", "counted", 700, 300)
        connect(doc, "tags", "text", "sift", "text")
        connect(doc, "blocklist", "text", "sift", "list")
        connect(doc, "sift", "text", "out", "text")
        connect(doc, "sift", "count", "counted", "text")
        _, values = self.run_doc(doc)
        self.assertEqual(values["sift"]["text"], "green\nblue\n")
        self.assertEqual(values["sift"]["count"], "2")
        self.assertEqual(values["counted"]["text"], "2")
        sift = node_by_id(doc, "sift")
        self.assertEqual(ports(sift, True), ["text", "count"])
        self.assertEqual(ports(sift, False), ["text", "list"])
        # An unwired list stops the run locally before any other work.
        doc["links"] = [e for e in doc["links"] if e["to"] != "sift" or e["input"] != "list"]
        with self.assertRaises(WorkflowError):
            self.run_doc(doc)

    def test_sort_length_chain(self):
        doc = blank()
        append(doc, "text", "notes", text="elephant\ncat\ndog\nhippopotamus")
        append(doc, "sort", "short", 400, 0, order="short")
        append(doc, "display", "out", 700, 0)
        connect(doc, "notes", "text", "short", "text")
        connect(doc, "short", "text", "out", "text")
        _, values = self.run_doc(doc)
        # Shortest first: cat and dog (3), elephant (8), hippopotamus (12).
        self.assertEqual(values["short"]["text"], "cat\ndog\nelephant\nhippopotamus")
        node_by_id(doc, "short").update(order="long")
        _, values = self.run_doc(doc)
        self.assertEqual(values["short"]["text"], "hippopotamus\nelephant\ncat\ndog")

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
                "filter",
                "listfilter",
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
                "template",
                "slice",
                "indent",
                "join",
                "dedupe",
                "reverse",
                "escape",
                "split",
                "jsonfmt",
                "jsonget",
                "mdtext",
                "repeat",
                "pad",
                "interleave",
                "hash",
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
        append(doc, "sort", "bylength", order="short")
        append(doc, "sort", "byheight", order="long", natural=True)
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
        append(doc, "template", "form", keepUnused=True)
        append(doc, "slice", "clip", mode="every", sliceCount=3, skipEmpty=True)
        append(doc, "indent", "shift", indentWidth=16, dedent=True)
        append(doc, "escape", "markup", escapeMode="json", escapeQuotes=True)
        append(doc, "join", "merge", separator=" ", skipEmpty=True, trim=True)
        append(doc, "split", "cut", separator=";", trim=False, keepEmpty=True)
        append(
            doc,
            "filter",
            "pick",
            pattern="todo",
            isRegex=True,
            ignoreCase=True,
            invert=True,
        )
        append(doc, "listfilter", "sift", mode="except", ignoreCase=True)
        append(doc, "dedupe", "unique", ignoreCase=True)
        append(doc, "reverse", "flip", skipEmpty=True)
        append(doc, "jsonfmt", "tidy-json", jsonIndent=0, sortKeys=True)
        append(doc, "repeat", "again", times=5, separator=" ")
        append(doc, "pad", "table", padWidth=12, padAlign="start", padChar=".")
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
            ("template", {"keepUnused": 1}),
            ("template", {"keepUnused": None}),
            ("slice", {"mode": "middle"}),
            ("slice", {"sliceCount": -1}),
            ("slice", {"sliceCount": 1_000_001}),
            ("slice", {"sliceCount": 1.5}),
            ("slice", {"skipEmpty": 1}),
            ("indent", {"indentWidth": 0}),
            ("indent", {"indentWidth": 17}),
            ("indent", {"indentWidth": 1.5}),
            ("indent", {"dedent": 1}),
            ("escape", {"escapeMode": "csv"}),
            ("escape", {"escapeQuotes": "yes"}),
            ("jsonfmt", {"jsonIndent": 3}),
            ("jsonfmt", {"jsonIndent": "2"}),
            ("jsonfmt", {"jsonIndent": -2}),
            ("jsonfmt", {"sortKeys": "yes"}),
            ("repeat", {"times": 0}),
            ("repeat", {"times": -2}),
            ("repeat", {"times": 1001}),
            ("repeat", {"times": 1.5}),
            ("repeat", {"separator": "x" * 10001}),
            ("pad", {"padWidth": 0}),
            ("pad", {"padWidth": 201}),
            ("pad", {"padWidth": 1.5}),
            ("pad", {"padAlign": "middle"}),
            ("pad", {"padChar": ""}),
            ("pad", {"padChar": "ab"}),
            ("pad", {"padChar": "\n"}),
            ("pad", {"padChar": None}),
            ("interleave", {"skipEmpty": 1}),
            ("interleave", {"seed": "13"}),
            ("interleave", {"with": "typed text"}),
            ("join", {"trim": 1}),
            ("join", {"skipEmpty": "yes"}),
            ("dedupe", {"ignoreCase": 1}),
            ("reverse", {"skipEmpty": 1}),
            ("split", {"keepEmpty": 1}),
            ("split", {"trim": 1}),
            ("split", {"skipEmpty": True}),
            ("split", {"separator": "x" * 10001}),
            ("filter", {"pattern": "a" * 10001}),
            ("filter", {"isRegex": 1}),
            ("filter", {"invert": 1}),
            ("filter", {"multiline": True}),
            ("filter", {"replacement": "no"}),
            ("sort", {"order": "widest"}),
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
            ("slice", {"keepUnused": True}),
            ("template", {"mode": "first"}),
            ("template", {"sliceCount": 2}),
            ("wrap", {"sliceCount": 2}),
            ("stats", {"mode": "first"}),
            ("text", {"keepUnused": True}),
            ("escape", {"dedent": True}),
            ("indent", {"escapeMode": "xml"}),
            ("indent", {"sliceCount": 2}),
            ("slice", {"indentWidth": 4}),
            ("template", {"escapeQuotes": True}),
            ("join", {"endings": True}),
            ("dedupe", {"skipEmpty": True}),
            ("reverse", {"pick": 3}),
            ("reverse", {"trim": True}),
            ("slice", {"trim": True}),
            ("join", {"keepEmpty": True}),
            ("split", {"invert": True}),
            ("split", {"pattern": "a"}),
            ("split", {"isRegex": True}),
            ("filter", {"keepEmpty": True}),
            ("filter", {"skipEmpty": True}),
            ("filter", {"capture": 1}),
            ("slice", {"mode": "shared"}),
            ("listfilter", {"mode": "both"}),
            ("listfilter", {"sliceCount": 2}),
            ("listfilter", {"pattern": "a"}),
            ("listfilter", {"invert": True}),
            ("text", {"invert": True}),
            ("text", {"keepEmpty": True}),
            ("text", {"with": "leak"}),
            ("repeat", {"with": "leak"}),
            ("pad", {"with": "leak"}),
            ("listfilter", {"with": "leak"}),
            ("diff", {"with": "leak"}),
            ("join", {"keepUnused": True}),
            ("join", {"jsonIndent": 2}),
            ("join", {"sortKeys": True}),
            ("escape", {"jsonIndent": 0}),
            ("text", {"sortKeys": True}),
            ("sort", {"times": 3}),
            ("escape", {"times": 2}),
            ("jsonfmt", {"escapeMode": "json"}),
            ("repeat", {"escapeQuotes": True}),
            ("join", {"padWidth": 10}),
            ("join", {"padAlign": "end"}),
            ("join", {"padChar": "."}),
            ("pad", {"escapeMode": "xml"}),
            ("sort", {"padWidth": 10}),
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
        w.add_node("text")  # a second source, holding real JSON for Format JSON
        QTest.qWait(30)
        nodes = w.doc["nodes"]
        json_source = nodes[-1]["id"]
        keys = {n["kind"]: n["id"] for n in nodes if n["id"] != json_source}
        w.input_text(keys["text"], "draft")
        w.input_text(json_source, '{"word":"draft","z":1,"a":2}')
        for kind in TEXT_TOOLS:
            # Fill Template takes a, b, c and d instead of a single text input;
            # Filter By List also reads a second connected list; Interleave
            # Lines weaves against a second text; Format JSON reads the JSON
            # source instead of the plain draft.
            if kind == "template":
                w.wire(keys["text"], "text", keys[kind], "a")
            elif kind == "listfilter":
                w.wire(keys["text"], "text", keys[kind], "text")
                w.wire(keys["text"], "text", keys[kind], "list")
            elif kind == "interleave":
                w.wire(keys["text"], "text", keys[kind], "text")
                w.wire(keys["text"], "text", keys[kind], "with")
            elif kind == "jsonfmt":
                w.wire(json_source, "text", keys[kind], "text")
            elif kind == "jsonget":
                w.wire(json_source, "text", keys[kind], "text")
            else:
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
        template_card = w.view.cards[keys["template"]].widget()
        body = next(
            f for f in template_card.findChildren(QPlainTextEdit) if f.accessibleName() == "Template body"
        )
        body.setPlainText("Keep {a} here")
        self.assertEqual(node_by_id(w.doc, keys["template"])["text"], "Keep {a} here")
        keep = next(
            b for b in template_card.findChildren(QCheckBox) if b.text() == "Keep unwired placeholders"
        )
        keep.setChecked(True)
        self.assertTrue(node_by_id(w.doc, keys["template"])["keepUnused"])
        slice_card = w.view.cards[keys["slice"]].widget()
        combo = next(
            c for c in slice_card.findChildren(QComboBox) if c.accessibleName() == "Slice mode"
        )
        combo.setCurrentIndex(1)  # Last lines
        self.assertEqual(node_by_id(w.doc, keys["slice"])["mode"], "last")
        spin = next(
            b for b in slice_card.findChildren(QSpinBox) if b.accessibleName() == "Slice count"
        )
        spin.setValue(1)
        self.assertEqual(node_by_id(w.doc, keys["slice"])["sliceCount"], 1)
        indent_card = w.view.cards[keys["indent"]].widget()
        spin = next(
            b for b in indent_card.findChildren(QSpinBox) if b.accessibleName() == "Indent spaces"
        )
        spin.setValue(2)
        self.assertEqual(node_by_id(w.doc, keys["indent"])["indentWidth"], 2)
        toggle = next(
            b
            for b in indent_card.findChildren(QCheckBox)
            if b.text() == "Remove indentation"
        )
        toggle.setChecked(True)
        self.assertTrue(node_by_id(w.doc, keys["indent"])["dedent"])
        escape_card = w.view.cards[keys["escape"]].widget()
        combo = next(
            c for c in escape_card.findChildren(QComboBox) if c.accessibleName() == "Escape mode"
        )
        combo.setCurrentIndex(1)  # JSON string
        self.assertEqual(node_by_id(w.doc, keys["escape"])["escapeMode"], "json")
        toggle = next(
            b for b in escape_card.findChildren(QCheckBox) if b.text() == "Escape quotes"
        )
        toggle.setChecked(True)
        self.assertTrue(node_by_id(w.doc, keys["escape"])["escapeQuotes"])
        # The three newest tools patch their inline controls immediately too.
        join_card = w.view.cards[keys["join"]].widget()
        combo = next(
            c for c in join_card.findChildren(QComboBox) if c.accessibleName() == "Join separator"
        )
        self.assertEqual(combo.currentText(), "Comma")  # the default ", " separator
        toggle = next(b for b in join_card.findChildren(QCheckBox) if b.text() == "Trim line ends")
        toggle.setChecked(True)
        self.assertTrue(node_by_id(w.doc, keys["join"])["trim"])
        toggle = next(
            b for b in join_card.findChildren(QCheckBox) if b.text() == "Skip empty lines"
        )
        toggle.setChecked(True)
        self.assertTrue(node_by_id(w.doc, keys["join"])["skipEmpty"])
        dedupe_card = w.view.cards[keys["dedupe"]].widget()
        toggle = next(b for b in dedupe_card.findChildren(QCheckBox) if b.text() == "Ignore case")
        toggle.setChecked(True)
        self.assertTrue(node_by_id(w.doc, keys["dedupe"])["ignoreCase"])
        reverse_card = w.view.cards[keys["reverse"]].widget()
        toggle = next(
            b for b in reverse_card.findChildren(QCheckBox) if b.text() == "Skip empty lines"
        )
        toggle.setChecked(True)
        self.assertTrue(node_by_id(w.doc, keys["reverse"])["skipEmpty"])
        # The two newest tools patch their inline controls immediately too.
        split_card = w.view.cards[keys["split"]].widget()
        combo = next(
            c for c in split_card.findChildren(QComboBox) if c.accessibleName() == "Split separator"
        )
        self.assertEqual(combo.currentText(), "Comma")  # the default "," separator
        # Choosing a named separator patches the node; the signal is what the
        # real combo emits on a user pick.
        combo.textActivated.emit("New line")
        self.assertEqual(node_by_id(w.doc, keys["split"])["separator"], "\n")
        toggle = next(
            b for b in split_card.findChildren(QCheckBox) if b.text() == "Keep empty parts"
        )
        toggle.setChecked(True)
        self.assertTrue(node_by_id(w.doc, keys["split"])["keepEmpty"])
        toggle = next(
            b for b in split_card.findChildren(QCheckBox) if b.text() == "Trim parts"
        )
        toggle.setChecked(False)
        self.assertFalse(node_by_id(w.doc, keys["split"])["trim"])
        filter_card = w.view.cards[keys["filter"]].widget()
        field = next(
            f
            for f in filter_card.findChildren(QPlainTextEdit)
            if f.accessibleName() == "Search for"
        )
        field.setPlainText("a")
        self.assertEqual(node_by_id(w.doc, keys["filter"])["pattern"], "a")
        toggle = next(
            b for b in filter_card.findChildren(QCheckBox) if b.text() == "Remove matching lines"
        )
        toggle.setChecked(True)
        self.assertTrue(node_by_id(w.doc, keys["filter"])["invert"])
        toggle.setChecked(False)
        self.assertFalse(node_by_id(w.doc, keys["filter"])["invert"])
        sift_card = w.view.cards[keys["listfilter"]].widget()
        combo = next(
            c for c in sift_card.findChildren(QComboBox) if c.accessibleName() == "List filter mode"
        )
        combo.setCurrentIndex(1)  # Not in list
        self.assertEqual(node_by_id(w.doc, keys["listfilter"])["mode"], "except")
        toggle = next(b for b in sift_card.findChildren(QCheckBox) if b.text() == "Ignore case")
        toggle.setChecked(True)
        self.assertTrue(node_by_id(w.doc, keys["listfilter"])["ignoreCase"])
        # The two 1.22 tools patch their inline controls immediately too.
        json_card = w.view.cards[keys["jsonfmt"]].widget()
        combo = next(
            c for c in json_card.findChildren(QComboBox) if c.accessibleName() == "JSON style"
        )
        combo.setCurrentIndex(0)  # Compact
        self.assertEqual(node_by_id(w.doc, keys["jsonfmt"])["jsonIndent"], 0)
        toggle = next(b for b in json_card.findChildren(QCheckBox) if b.text() == "Sort keys")
        toggle.setChecked(True)
        self.assertTrue(node_by_id(w.doc, keys["jsonfmt"])["sortKeys"])
        toggle.setChecked(False)
        repeat_card = w.view.cards[keys["repeat"]].widget()
        spin = next(
            b for b in repeat_card.findChildren(QSpinBox) if b.accessibleName() == "Repeat times"
        )
        spin.setValue(3)
        self.assertEqual(node_by_id(w.doc, keys["repeat"])["times"], 3)
        # The 1.23 tool patches its inline controls immediately too.
        pad_card = w.view.cards[keys["pad"]].widget()
        spin = next(
            b for b in pad_card.findChildren(QSpinBox) if b.accessibleName() == "Pad width"
        )
        spin.setValue(10)
        self.assertEqual(node_by_id(w.doc, keys["pad"])["padWidth"], 10)
        combo = next(
            c for c in pad_card.findChildren(QComboBox) if c.accessibleName() == "Pad align"
        )
        combo.setCurrentIndex(1)  # Pad start
        self.assertEqual(node_by_id(w.doc, keys["pad"])["padAlign"], "start")
        combo.setCurrentIndex(2)  # Center
        self.assertEqual(node_by_id(w.doc, keys["pad"])["padAlign"], "center")
        combo.setCurrentIndex(1)  # the run below keeps padding from the start
        field = next(
            f for f in pad_card.findChildren(QLineEdit) if f.accessibleName() == "Pad character"
        )
        field.setText(".")
        self.assertEqual(node_by_id(w.doc, keys["pad"])["padChar"], ".")
        # The 1.24 tool patches its inline control immediately too.
        weave_card = w.view.cards[keys["interleave"]].widget()
        toggle = next(
            b for b in weave_card.findChildren(QCheckBox) if b.text() == "Skip empty lines"
        )
        toggle.setChecked(True)
        self.assertTrue(node_by_id(w.doc, keys["interleave"])["skipEmpty"])
        toggle.setChecked(False)
        # The 1.26 tool patches its inline controls immediately too.
        jsonget_card = w.view.cards[keys["jsonget"]].widget()
        field = next(
            f for f in jsonget_card.findChildren(QLineEdit) if f.accessibleName() == "JSON key path"
        )
        field.setText("word")
        self.assertEqual(node_by_id(w.doc, keys["jsonget"])["jsonPath"], "word")
        combo = next(
            c
            for c in jsonget_card.findChildren(QComboBox)
            if c.accessibleName() == "Missing key behavior"
        )
        combo.setCurrentIndex(1)  # Leave empty
        self.assertEqual(node_by_id(w.doc, keys["jsonget"])["jsonMissing"], "empty")
        combo.setCurrentIndex(0)  # the run below stops on a missing key again
        toggle = next(
            b for b in jsonget_card.findChildren(QCheckBox) if b.text() == "Array items as lines"
        )
        toggle.setChecked(True)
        self.assertTrue(node_by_id(w.doc, keys["jsonget"])["jsonArrayLines"])
        toggle.setChecked(False)
        field.clear()  # the run below keeps the whole-document default path
        # Compare needs both inputs; wire the same source into A and B.
        w.wire(keys["text"], "text", keys["diff"], "a")
        w.wire(keys["text"], "text", keys["diff"], "b")
        # Slice reads the filled pattern: its text input is rewired to the template.
        w.wire(keys["template"], "text", keys["slice"], "text")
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
        self.assertEqual(w.results[keys["template"]]["text"], "Keep draft here")
        self.assertEqual(w.results[keys["slice"]]["text"], "Keep draft here")
        self.assertEqual(w.results[keys["slice"]]["count"], "1")
        # Indent and escape read the raw draft; dedent leaves nothing to remove.
        self.assertEqual(w.results[keys["indent"]]["text"], "draft")
        self.assertEqual(w.results[keys["escape"]]["text"], "draft")
        self.assertEqual(w.results[keys["escape"]]["count"], "0")
        # The single-line draft joins to itself, has no repeats and flips to itself.
        self.assertEqual(w.results[keys["join"]]["text"], "draft")
        self.assertEqual(w.results[keys["join"]]["count"], "1")
        self.assertEqual(w.results[keys["dedupe"]]["text"], "draft")
        self.assertEqual(w.results[keys["dedupe"]]["count"], "0")
        self.assertEqual(w.results[keys["reverse"]]["text"], "draft")
        self.assertEqual(w.results[keys["reverse"]]["count"], "1")
        # A wired against itself: identical texts produce an empty diff.
        self.assertEqual(w.results[keys["diff"]]["text"], "")
        self.assertEqual(w.results[keys["diff"]]["count"], "0")
        # The single-line draft splits to one part and survives its own filter.
        self.assertEqual(w.results[keys["split"]]["text"], "draft")
        self.assertEqual(w.results[keys["split"]]["count"], "1")
        self.assertEqual(w.results[keys["filter"]]["text"], "draft")
        self.assertEqual(w.results[keys["filter"]]["count"], "1")
        # The list is the draft itself, so Not-in-list drops the only line.
        self.assertEqual(w.results[keys["listfilter"]]["text"], "")
        self.assertEqual(w.results[keys["listfilter"]]["count"], "0")
        # The JSON source is minified after the inline style change to Compact.
        self.assertEqual(
            w.results[keys["jsonfmt"]]["text"], '{"word":"draft","z":1,"a":2}'
        )
        self.assertEqual(w.results[keys["jsonfmt"]]["count"], "3")
        # The empty key path hands the whole JSON document over as one value.
        self.assertEqual(
            w.results[keys["jsonget"]]["text"], '{"word":"draft","z":1,"a":2}'
        )
        self.assertEqual(w.results[keys["jsonget"]]["count"], "1")
        # Three copies of the one-word draft, separated by new lines.
        self.assertEqual(w.results[keys["repeat"]]["text"], "draft\ndraft\ndraft")
        self.assertEqual(w.results[keys["repeat"]]["count"], "3")
        # The one-word draft is padded to width 10 from the start with dots.
        self.assertEqual(w.results[keys["pad"]]["text"], ".....draft")
        self.assertEqual(w.results[keys["pad"]]["count"], "1")
        # The draft woven against itself alternates into two identical rows.
        self.assertEqual(w.results[keys["interleave"]]["text"], "draft\ndraft")
        self.assertEqual(w.results[keys["interleave"]]["count"], "2")
        w.patch(keys["truncate"], {"limit": 1})  # "draft" has one word: no cut
        QTest.qWait(20)
        w.run()
        self.wait_run()
        self.assertEqual(w.results[keys["truncate"]]["text"], "draft")
        w.switch(1)
        self.assertEqual(len(w.lite.widget().findChildren(QPlainTextEdit)), 31)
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
        # A cancelled custom ask restores the previous row instead of leaving
        # "Custom…" standing for an unapplied choice.
        combo.setCurrentText("Comma")
        with patch("nodeway.dialogs.ask", return_value=None):
            _pick_separator(w, combo, "Custom…", "~")
        self.assertEqual(combo.currentText(), "Comma")
        self.assertIsNone(combo.property("custom"))
        # A row that already holds a custom value keeps it after a cancel.
        combo.setCurrentText("Custom…")
        combo.setProperty("custom", "|")
        with patch("nodeway.dialogs.ask", return_value=None):
            _pick_separator(w, combo, "Custom…", "~")
        self.assertEqual(combo.property("custom"), "|")
        self.assertEqual(combo.currentText(), "Custom…")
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
            dedupe_settings,
            diff_settings,
            escape_settings,
            filter_settings,
            hash_settings,
            indent_settings,
            interleave_settings,
            join_settings,
            jsonfmt_settings,
            listfilter_settings,
            number_settings,
            pad_settings,
            repeat_settings,
            reverse_settings,
            slice_settings,
            split_settings,
            template_settings,
            wrap_settings,
            wordfreq_settings,
        )

        w = self.window
        for kind, key in (
            ("wrap", "fold"),
            ("number", "index"),
            ("wordfreq", "tally"),
            ("diff", "compare"),
            ("template", "form"),
            ("slice", "trim"),
            ("indent", "shift"),
            ("escape", "markup"),
            ("join", "merge"),
            ("dedupe", "unique"),
            ("reverse", "flip"),
            ("split", "cut"),
            ("filter", "pick"),
            ("listfilter", "sift"),
            ("jsonfmt", "pretty"),
            ("repeat", "again"),
            ("pad", "table"),
            ("interleave", "weave"),
            ("hash", "seal"),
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
            self.assertEqual(
                template_settings(w, node_by_id(w.doc, keys["template"])),
                {"keepUnused": False},
            )
            self.assertEqual(
                slice_settings(w, node_by_id(w.doc, keys["slice"])),
                {"mode": "first", "sliceCount": 5, "skipEmpty": False},
            )
            self.assertEqual(
                indent_settings(w, node_by_id(w.doc, keys["indent"])),
                {"indentWidth": 4, "dedent": False},
            )
            self.assertEqual(
                escape_settings(w, node_by_id(w.doc, keys["escape"])),
                {"escapeMode": "xml", "escapeQuotes": False, "escapeDecode": None},
            )
            self.assertEqual(
                join_settings(w, node_by_id(w.doc, keys["join"])),
                {"separator": ", ", "skipEmpty": False, "trim": False},
            )
            self.assertEqual(
                dedupe_settings(w, node_by_id(w.doc, keys["dedupe"])), {"ignoreCase": False},
            )
            self.assertEqual(
                reverse_settings(w, node_by_id(w.doc, keys["reverse"])),
                {"skipEmpty": False},
            )
            self.assertEqual(
                split_settings(w, node_by_id(w.doc, keys["split"])),
                {"separator": ",", "trim": True, "keepEmpty": False},
            )
            self.assertEqual(
                filter_settings(w, node_by_id(w.doc, keys["filter"])),
                {"pattern": "", "isRegex": False, "ignoreCase": False, "invert": False},
            )
            self.assertEqual(
                listfilter_settings(w, node_by_id(w.doc, keys["listfilter"])),
                {"mode": "shared", "ignoreCase": False},
            )
            self.assertEqual(
                jsonfmt_settings(w, node_by_id(w.doc, keys["jsonfmt"])),
                {"jsonIndent": 2, "sortKeys": False},
            )
            self.assertEqual(
                repeat_settings(w, node_by_id(w.doc, keys["repeat"])),
                {"times": 2, "separator": "\n"},
            )
            self.assertEqual(
                pad_settings(w, node_by_id(w.doc, keys["pad"])),
                {"padWidth": 24, "padAlign": "end", "padChar": " "},
            )
            self.assertEqual(
                interleave_settings(w, node_by_id(w.doc, keys["interleave"])),
                {"skipEmpty": False},
            )
            self.assertEqual(
                hash_settings(w, node_by_id(w.doc, keys["hash"])),
                {"hashAlgo": "sha256", "hashUpper": False},
            )
        # Each dialog patches its own node through the Lite Settings button.
        with patch.object(Form, "exec", return_value=True):
            w.text_options(keys["number"])
        self.assertEqual(node_by_id(w.doc, keys["number"])["separator"], ". ")
        with patch.object(Form, "exec", return_value=True):
            w.text_options(keys["slice"])
        self.assertEqual(node_by_id(w.doc, keys["slice"])["sliceCount"], 5)
        with patch.object(Form, "exec", return_value=True):
            w.text_options(keys["join"])
        self.assertEqual(node_by_id(w.doc, keys["join"])["separator"], ", ")
        self.assertTrue(node_by_id(w.doc, keys["join"])["lite"])
        with patch.object(Form, "exec", return_value=True):
            w.text_options(keys["split"])
        self.assertEqual(node_by_id(w.doc, keys["split"])["separator"], ",")
        with patch.object(Form, "exec", return_value=True):
            w.text_options(keys["filter"])
        self.assertEqual(node_by_id(w.doc, keys["filter"])["invert"], False)
        with patch.object(Form, "exec", return_value=True):
            w.text_options(keys["listfilter"])
        self.assertEqual(node_by_id(w.doc, keys["listfilter"])["mode"], "shared")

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
