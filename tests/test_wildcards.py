"""Wildcards banks: offline graph, format roundtrip and the bank nodes."""

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from nodeway.engine import execute
from nodeway.model import WorkflowError, blank, connect, make_node, validate
from nodeway.wildcards import (
    apply_bank,
    bank_text,
    build_graph,
    columns,
    list_banks,
    parse_bank,
    scan_bank,
    segments,
)
from tests.helpers import append, isolated


def make_bank(root):
    bank = root / "wildcards"
    (bank / "colors").mkdir(parents=True)
    (bank / "artist.txt").write_text("huke\nwlop\n", encoding="utf8")
    (bank / "colors/warm.txt").write_text("warm red\n\nwarm orange\n", encoding="utf8")
    (bank / "prompt.txt").write_text(
        "__artist__ in {gold|silver} __colors/warm__\n__missing__\n", encoding="utf8"
    )
    return bank


class GraphTests(unittest.TestCase):
    def setUp(self):
        self.store = isolated(self)
        self.bank = make_bank(self.store.root)

    def test_scan_resolves_columns_and_flags_broken_links(self):
        cards = scan_bank(self.store.root)
        self.assertEqual([card.name for card in cards], ["artist", "colors/warm", "prompt"])
        graph = build_graph(cards)
        self.assertEqual(
            graph.edges, {("prompt", "artist"): 1, ("prompt", "colors/warm"): 1}
        )
        self.assertEqual(graph.broken["prompt"]["missing"], 1)
        # prompt refers to the others, so it must sit left of both of them.
        order = [name for column in columns(graph) for name in column]
        self.assertLess(order.index("prompt"), order.index("artist"))
        self.assertLess(order.index("prompt"), order.index("colors/warm"))
        weights = {card.name: graph.inbound[card.name] for card in cards}
        self.assertEqual(weights["artist"], 1)
        self.assertEqual(weights["prompt"], 0)

    def test_list_banks_includes_folders_that_hold_files(self):
        self.assertEqual(list_banks(self.store.root), ["", "colors"])

    def test_segments_split_choices_and_references(self):
        self.assertEqual(
            segments("a __colors/warm__ b {gold|{deep|pale}} c"),
            [
                ("a ", "text"),
                ("__colors/warm__", "ref"),
                (" b ", "text"),
                ("{gold|{deep|pale}}", "choice"),
                (" c", "text"),
            ],
        )


class FormatTests(unittest.TestCase):
    def setUp(self):
        self.store = isolated(self)
        make_bank(self.store.root)

    def test_roundtrip_keeps_every_line_and_escaping(self):
        text, cards = bank_text(self.store.root)
        self.assertIn("# NodeWay wildcards bank: wildcards", text)
        plan = parse_bank(text)
        self.assertEqual(set(plan.files), {card.name for card in cards})
        report = apply_bank(self.store.root, "", plan)
        self.assertEqual(report.files, 3)
        self.assertEqual(report.deleted_files, 0)
        again = bank_text(self.store.root)[0]
        self.assertEqual(again, text)

    def test_escape_restores_hash_and_backslash_lines(self):
        text = bank_text(self.store.root)[0].replace(
            "## FILE: prompt\n",
            "## FILE: prompt\n\\# tag\n\\\\back\n",
        )
        plan = parse_bank(text)
        self.assertIn("# tag", plan.files["prompt"])
        self.assertIn("\\back", plan.files["prompt"])

    def test_deletions_remove_files_and_folders_safely(self):
        text = (
            "# NodeWay wildcards bank: wildcards\n\n"
            "## FILE: style\n__artist__ {gold|silver}\n## END FILE\n\n"
            "## DELETE FILE: artist\n## DELETE FOLDER: colors\n"
        )
        plan = parse_bank(text)
        report = apply_bank(self.store.root, "", plan)
        self.assertEqual((report.files, report.deleted_files, report.deleted_folders), (1, 1, 1))
        names = {path.relative_to(self.store.root / "wildcards").as_posix()
                 for path in self.store.root.rglob("wildcards/**/*") if path.is_file()}
        self.assertEqual(names, {"prompt.txt", "style.txt"})
        self.assertEqual(report.missing, [])

    def test_conflicts_and_escape_attempts_are_rejected(self):
        with self.assertRaises(WorkflowError):
            parse_bank(bank_text(self.store.root)[0], "colors")
        with self.assertRaises(WorkflowError):
            parse_bank("# NodeWay wildcards bank: wildcards\n\n## FILE: a\nx\n## FILE: b\ny\n")
        with self.assertRaises(WorkflowError):
            parse_bank("# NodeWay wildcards bank: wildcards\n\n## FILE: ../evil\nx\n## END FILE\n")
        both = (
            "# NodeWay wildcards bank: wildcards\n\n## FILE: a\nx\n## END FILE\n\n"
            "## DELETE FILE: a\n"
        )
        with self.assertRaises(WorkflowError):
            parse_bank(both)
        plan = parse_bank(
            "# NodeWay wildcards bank: wildcards\n\n## FILE: a\nx\n## END FILE\n"
        )
        plan.delete_files.append("a")
        with self.assertRaises(WorkflowError):
            apply_bank(self.store.root, "", plan)
        # A file written inside a folder marked for deletion names that folder
        # in the error, instead of tripping over an undefined loop variable.
        nested = (
            "# NodeWay wildcards bank: wildcards\n\n"
            "## FILE: colors/deep\nx\n## END FILE\n\n## DELETE FOLDER: colors\n"
        )
        with self.assertRaisesRegex(WorkflowError, "inside folder 'colors'"):
            apply_bank(self.store.root, "", nested and parse_bank(nested))

    def test_delete_without_permission_is_refused(self):
        plan = parse_bank(
            "# NodeWay wildcards bank: wildcards\n\n## DELETE FILE: artist\n"
        )
        with self.assertRaises(WorkflowError):
            apply_bank(self.store.root, "", plan, allow_delete=False)


class NodeTests(unittest.TestCase):
    def setUp(self):
        self.store = isolated(self)
        make_bank(self.store.root)

    def doc(self, **fields):
        doc = blank()
        node = append(doc, "wildcards_read", "read", **fields)
        self.assertEqual(node["kind"], "wildcards_read")
        return doc

    def test_read_node_exports_the_whole_bank(self):
        _, values = execute(self.doc(), root=self.store.root)
        self.assertEqual(values["read"]["count"], "3")
        self.assertIn("## FILE: colors/warm", values["read"]["text"])
        self.assertIn("__artist__ in {gold|silver}", values["read"]["text"])

    def test_read_node_exports_one_bank_subfolder(self):
        doc = self.doc(bank="colors")
        validate(doc)
        _, values = execute(doc, root=self.store.root)
        self.assertEqual(values["read"]["count"], "1")
        self.assertNotIn("## FILE: artist", values["read"]["text"])

    def test_write_node_rewrites_the_bank_from_connected_text(self):
        doc = blank()
        append(doc, "wildcards_write", "write", bank="colors")
        text = bank_text(self.store.root, "colors")[0]
        doc["nodes"].append({**make_node("text", 0, 0), "id": "t", "text": text})
        connect(doc, "t", "text", "write", "text")
        validate(doc)
        _, values = execute(doc, root=self.store.root)
        self.assertEqual(values["write"]["files"], "1")
        self.assertIn("entries", values["write"]["report"])
        warm = self.store.root / "wildcards/colors/warm.txt"
        self.assertEqual(warm.read_text(encoding="utf8"), "warm red\n\nwarm orange\n")

    def test_write_node_requires_matching_bank_and_delete_consent(self):
        doc = blank()
        append(doc, "text", "t", text="# NodeWay wildcards bank: other\n\n## FILE: a\nx\n## END FILE\n")
        append(doc, "wildcards_write", "write")
        connect(doc, "t", "text", "write", "text")
        with self.assertRaisesRegex(WorkflowError, "bank 'other'"):
            execute(doc, root=self.store.root)
        marker = "# NodeWay wildcards bank: wildcards\n\n## DELETE FILE: artist\n"
        doc["nodes"][0]["text"] = marker
        doc["nodes"][1]["allowDelete"] = False
        with self.assertRaisesRegex(WorkflowError, "deletion"):
            execute(doc, root=self.store.root)

    def test_only_one_write_node_per_bank_per_run(self):
        doc = blank()
        text = bank_text(self.store.root)[0]
        append(doc, "text", "t", text=text)
        append(doc, "wildcards_write", "first")
        append(doc, "wildcards_write", "second")
        connect(doc, "t", "text", "first", "text")
        connect(doc, "t", "text", "second", "text")
        with self.assertRaisesRegex(WorkflowError, "one Write Wildcards Bank node"):
            execute(doc, root=self.store.root)

    def test_validation_rejects_bad_bank_names_and_stray_switches(self):
        doc = blank()
        append(doc, "wildcards_read", "read", bank="../escape")
        with self.assertRaises(WorkflowError):
            validate(doc)
        doc = blank()
        append(doc, "wildcards_read", "read", allowDelete=True)
        with self.assertRaises(WorkflowError):
            validate(doc)
        doc = blank()
        append(doc, "text", "t", bank="colors")
        with self.assertRaises(WorkflowError):
            validate(doc)
        doc = blank()
        append(doc, "wildcards_write", "write", bank="colors", allowDelete=False)
        validate(doc)
        self.assertIn("bank", doc["nodes"][0])


if __name__ == "__main__":
    unittest.main()
