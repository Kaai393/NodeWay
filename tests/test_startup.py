"""Regression tests for empty, damaged and upgraded libraries."""

import unittest

from nodeway.model import WorkflowError, blank
from nodeway.storage import Store, read_json, save_json
from tests.helpers import isolated


class Startup(unittest.TestCase):
    def setUp(self):
        self.store = isolated(self)
        self.root = self.store.root

    def test_first_and_subsequent_launch_are_empty(self):
        for _ in range(2):
            self.store.load()
            self.assertFalse(self.store.library)
            self.assertIsNone(self.store.restore())
            self.assertFalse(list(self.root.rglob("*.json")))
        for name in (
            "workflows",
            "presets",
            "images",
            "logs",
            "chats",
            "config",
            "wildcards",
            "exports",
        ):
            self.assertTrue((self.root / name).is_dir())

    def test_existing_files_are_never_reseeded_or_replaced(self):
        doc = {**blank("Original work"), "id": "existing"}
        self.store.write(doc)
        self.store.load()
        self.assertEqual(list(self.store.library), ["existing"])
        self.assertEqual(self.store.restore(), doc)
        self.store.remove("existing")
        self.store.load()
        self.assertFalse(self.store.library)

    def test_invalid_library_member_and_recovery_dont_hide_good_files(self):
        doc = blank("Valid")
        self.store.write(doc)
        for path in [self.store.session_path, self.root / "workflows" / "invalid.json"]:
            path.write_text("{broken", encoding="utf8")
        with self.assertLogs("nodeway.storage", "ERROR"):
            self.store.load()
            self.assertEqual(self.store.restore(), doc)
        self.assertEqual(len(self.store.library), 1)

    def test_portable_export_and_session(self):
        work = blank("Unicode café")
        for i in (1, 2):
            path = self.store.export(work, "copy.json")
            self.assertEqual(path.parent, self.root / "exports")
            self.assertEqual(read_json(path), work)
            self.assertEqual(len(list(path.parent.glob("*.json"))), i)
        for invalid in ["../outside", "..\\outside.json", "a/b", "/etc/test", "x:y"]:
            with self.assertRaises(WorkflowError):
                self.store.export(work, invalid)
        save_json(self.store.session_path, work)
        self.assertEqual(Store(self.root).restore(), work)

    def test_redirected_data_directory_is_rejected(self):
        folder = self.root / "workflows"
        folder.rmdir()
        try:
            folder.symlink_to(self.root / "config", target_is_directory=True)
        except OSError:
            self.skipTest("Symlinks are unavailable")
        with self.assertRaises(WorkflowError):
            Store(self.root)


if __name__ == "__main__":
    unittest.main()
