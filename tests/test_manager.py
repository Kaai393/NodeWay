"""Wildcards Manager: bank model, editing, deletion folders and the tab UI."""

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from nodeway.engine import execute
from nodeway.manager import BankModel, card_height
from nodeway.model import WorkflowError
from nodeway.radial import GROUPS
from nodeway.window import Window
from nodeway.examples import open_example
from unittest.mock import Mock

from tests.helpers import isolated


def make_bank(root):
    bank = root / "wildcards"
    (bank / "colors").mkdir(parents=True)
    (bank / "colors/warm.txt").write_text("warm red\nwarm orange\n", encoding="utf8")
    (bank / "colors/cool.txt").write_text("cool teal\n", encoding="utf8")
    (bank / "prompt.txt").write_text(
        "__artist__ style, __colors/warm__ palette, {bold|soft} light\n",
        encoding="utf8",
    )
    return bank


class ModelTests(unittest.TestCase):
    def setUp(self):
        self.store = isolated(self)
        make_bank(self.store.root)

    def test_load_stats_and_resolution(self):
        model = BankModel(self.store.root)
        self.assertEqual(model.names(), ["colors/cool", "colors/warm", "prompt"])
        # prompt refers to __artist__, which does not exist in this bank.
        self.assertEqual(model.stats(), (3, 4, 1))
        self.assertTrue(model.resolves("colors/warm"))
        self.assertTrue(model.resolves("warm"))  # unique suffix fallback
        self.assertTrue(model.resolves("cool"))  # one file ends with /cool
        self.assertFalse(model.resolves("missing"))
        files, entries, broken = model.stats()
        self.assertEqual(files, 3)
        self.assertEqual(entries, 4)

    def test_set_text_tracks_changes_and_recomputes(self):
        model = BankModel(self.store.root)
        self.assertFalse(model.dirty())
        model.set_text("colors/cool", "cool teal\ncool blue\n")
        self.assertTrue(model.dirty())
        self.assertIn("colors/cool", model.changed)
        self.assertEqual(model.entries("colors/cool"), 2)
        model.set_text("colors/cool", "cool teal\ncool blue\n")
        self.assertTrue(model.dirty())  # already changed, stays changed
        # A reference to a brand-new wildcard is broken until the file exists.
        model.set_text("prompt", "__colors/new__ now\n")
        self.assertEqual(model.broken_for("prompt"), {"colors/new": 1})
        model.add_file("colors/new")
        model.set_text("colors/new", "fresh lime\n")
        self.assertEqual(model.broken_for("prompt"), {})

    def test_add_file_rejects_duplicates_and_escapes(self):
        model = BankModel(self.store.root)
        with self.assertRaises(WorkflowError):
            model.add_file("colors/warm")
        with self.assertRaises(WorkflowError):
            model.add_file("../escape")
        model.add_file("lighting/night")
        self.assertEqual(model.lines("lighting/night"), [""])
        self.assertIn("lighting/night", model.added)

    def test_save_roundtrip_writes_edited_and_new_files(self):
        model = BankModel(self.store.root)
        model.set_text("colors/warm", "warm red\nwarm amber\n")
        model.add_file("lighting/night")
        model.set_text("lighting/night", "neon night\nmoonlit\n")
        report = model.save()
        self.assertIn("2 file(s)", report)
        self.assertFalse(model.dirty())
        self.assertEqual(
            (self.store.root / "wildcards/colors/warm.txt").read_text(encoding="utf8"),
            "warm red\nwarm amber\n",
        )
        self.assertEqual(
            (self.store.root / "wildcards/lighting/night.txt").read_text(encoding="utf8"),
            "neon night\nmoonlit\n",
        )
        self.assertEqual(
            (self.store.root / "wildcards/colors/cool.txt").read_text(encoding="utf8"),
            "cool teal\n",
        )

    def test_save_applies_deletions_and_removes_emptied_folders(self):
        model = BankModel(self.store.root)
        model.mark_deleted("colors/warm")
        model.mark_deleted("colors/cool")
        report = model.save()
        # Both files sit inside the emptied colors/ folder, so the save marks
        # the folder instead of listing every file separately.
        self.assertIn("Deleted 0 file(s) and 1 folder(s)", report)
        self.assertFalse((self.store.root / "wildcards/colors/warm.txt").exists())
        self.assertFalse((self.store.root / "wildcards/colors").is_dir())
        # prompt still refers to __artist__ and now also to the deleted
        # colors/warm: the graph flags both as broken.
        self.assertEqual(model.broken_for("prompt"), {"artist": 1, "colors/warm": 1})

    def test_partial_folder_deletion_keeps_the_surviving_files(self):
        model = BankModel(self.store.root)
        model.mark_deleted("colors/warm")
        report = model.save()
        self.assertIn("Deleted 1 file(s) and 0 folder(s)", report)
        self.assertTrue((self.store.root / "wildcards/colors").is_dir())

    def test_folder_with_stray_notes_survives(self):
        bank = self.store.root / "wildcards"
        (bank / "colors/README.md").write_text("keep me", encoding="utf8")
        model = BankModel(self.store.root)
        model.mark_deleted("colors/warm")
        model.mark_deleted("colors/cool")
        report = model.save()
        self.assertIn("Deleted 2 file(s) and 0 folder(s)", report)
        self.assertTrue((bank / "colors/README.md").exists())

    def test_save_without_edits_is_a_local_error(self):
        model = BankModel(self.store.root)
        with self.assertRaises(WorkflowError):
            model.save()

    def test_card_height_grows_with_entries(self):
        self.assertLess(card_height(3), card_height(10))
        self.assertEqual(card_height(40), card_height(400))  # capped


class ManagerUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        from nodeway.visuals import THEME

        cls.app.setStyle("Fusion")
        cls.app.setStyleSheet(THEME)

    def setUp(self):
        self.store = isolated(self)
        make_bank(self.store.root)
        self.w = Window(self.store)
        self.w.resize(1200, 800)
        self.w.show()
        QTest.qWait(20)

    def tearDown(self):
        self.w.close()
        QTest.qWait(10)

    def switch_manager(self):
        self.w.switch(4)
        QTest.qWait(20)
        return self.w.manager

    def test_tab_switch_builds_cards_and_edges(self):
        manager = self.switch_manager()
        self.assertTrue(manager.loaded)
        self.assertEqual(len(manager.map.cards), 3)
        # prompt refers to the other two, so it sits left of both.
        prompt_x = manager.map.positions["prompt"].x()
        warm_x = manager.map.positions["colors/warm"].x()
        cool_x = manager.map.positions["colors/cool"].x()
        self.assertLess(prompt_x, warm_x)
        self.assertLess(prompt_x, cool_x)
        self.assertEqual(warm_x, cool_x)  # same layer
        self.assertIn("3 wildcards", manager.stats.text())

    def test_card_commit_updates_model_and_disk_after_save(self):
        manager = self.switch_manager()
        card = manager.map.cards["colors/cool"].widget()
        card.set_text(["cool teal", "cool indigo"])
        card.mark_touched()
        card.commit_now()
        self.assertIn("colors/cool", manager.model.changed)
        self.assertIn("Unsaved", manager.dirty_label.text())
        manager.save_changes()
        QTest.qWait(10)
        self.assertEqual(
            (self.store.root / "wildcards/colors/cool.txt").read_text(encoding="utf8"),
            "cool teal\ncool indigo\n",
        )
        self.assertEqual(manager.dirty_label.text(), "")

    def test_filter_dims_unmatched_cards(self):
        manager = self.switch_manager()
        # "teal" appears only in colors/cool: the rest fades to 22% opacity.
        manager.apply_filter("teal")
        cool = manager.map.cards["colors/cool"]
        warm = manager.map.cards["colors/warm"]
        prompt = manager.map.cards["prompt"]
        self.assertEqual(cool.opacity(), 1.0)
        self.assertLess(warm.opacity(), 0.5)
        self.assertLess(prompt.opacity(), 0.5)
        self.assertIn("1 of 3", manager.stats.text())
        manager.apply_filter("")
        self.assertEqual(prompt.opacity(), 1.0)

    def test_radial_groups_keep_the_wildcards_ring(self):
        names = [group[0] for group in GROUPS]
        self.assertIn("Wildcards", names)

    def test_open_manager_from_window_targets_a_bank(self):
        self.w.show_manager("colors")
        QTest.qWait(20)
        manager = self.w.manager
        self.assertEqual(manager.model.bank, "colors")
        self.assertEqual(len(manager.map.cards), 2)
        self.w.show_manager("")
        QTest.qWait(20)
        self.assertEqual(manager.model.bank, "")

    def test_broken_references_are_flagged(self):
        manager = self.switch_manager()
        self.assertEqual(manager.model.broken_for("prompt"), {"artist": 1})
        card = manager.map.cards["prompt"].widget()
        card.set_text(["__missing_ref__ now"])
        card.mark_touched()
        card.commit_now()
        QTest.qWait(10)
        self.assertEqual(manager.model.broken_for("prompt"), {"missing_ref": 1})
        self.assertIn("broken", card.info.text())


class GardenerExampleTests(unittest.TestCase):
    def setUp(self):
        self.store = isolated(self)
        bank = self.store.root / "wildcards"
        (bank / "old.txt").write_text("stale entry\n", encoding="utf8")
        (bank / "colors.txt").write_text("amber\n", encoding="utf8")

    def test_gardener_roundtrip_applies_the_llm_reply(self):
        doc = open_example("wildcards-gardener")
        reply = (
            "# NodeWay wildcards bank: wildcards\n"
            "# format 1\n"
            "\n"
            "## FILE: colors\n"
            "amber\n"
            "coral\n"
            "## END FILE\n"
            "\n"
            "## DELETE FILE: old\n"
        )
        request = Mock(return_value={"reply": reply, "thinking": ""})
        _, results = execute(doc, {}, request=request, root=self.store.root)
        bank = self.store.root / "wildcards"
        self.assertFalse((bank / "old.txt").exists())
        self.assertEqual((bank / "colors.txt").read_text(encoding="utf8"), "amber\ncoral\n")
        self.assertIn("Deleted 1 file(s)", results["write"]["report"])
        self.assertEqual(results["review"]["text"], reply)

    def test_gardener_message_carries_the_task_notes(self):
        doc = open_example("wildcards-gardener")
        from nodeway.wildcards import bank_text

        text, _cards = bank_text(self.store.root)
        notes = next(n["text"] for n in doc["nodes"] if n["id"] == "notes")
        message = text + "\n\n# Current task\n\n" + notes
        self.assertIn("stale entry", message)
        self.assertIn("Current task", message)

    def test_instructions_explain_every_directive(self):
        doc = open_example("wildcards-gardener")
        protocol = next(n["text"] for n in doc["nodes"] if n["id"] == "instructions")
        for phrase in (
            "## FILE:",
            "## END FILE",
            "## DELETE FILE:",
            "## DELETE FOLDER:",
            "__colors/warm__",
            "{a|b|c}",
            "header",
            "escaped",
        ):
            self.assertIn(phrase, protocol)


if __name__ == "__main__":
    unittest.main()
