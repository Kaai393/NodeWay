"""Regression tests for clean, damaged, interrupted and upgrade installs."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from nodeway.model import blank
from nodeway.storage import Store, read_json, save_json


class Startup(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.store = Store(self.root)

    def test_bundled_art_is_present_on_clean_launch(self):
        self.store.load()
        self.assertTrue(self.store.library["illustrate"][0]["nodes"][-1]["image"].startswith(
            "data:image/webp;base64,"
        ))
        self.assertEqual(self.store.restore()["id"], "story")

    def test_missing_or_truncated_preview_is_not_a_startup_dependency(self):
        original = Path.open
        def simulate(path, *args, **kwargs):
            if path.name == "valley.webp":
                path = self.root / "missing.webp"
            return original(path, *args, **kwargs)
        for damaged in (False, True):
            with self.subTest(damaged=damaged):
                if damaged:
                    (self.root / "missing.webp").write_bytes(b"RIFF")
                store = Store(self.root / str(damaged))
                with patch.object(Path, "open", simulate), self.assertLogs("nodeway.storage", "WARNING"):
                    store.load()
                self.assertNotIn("image", store.library["illustrate"][0]["nodes"][-1])
                self.assertEqual(store.restore()["id"], "story")
                store.load()
                self.assertIn("chat", store.library)

    def test_bad_manifest_and_recovery_do_not_hide_saved_workflows(self):
        doc = blank("Original work")
        self.store.write(doc)
        self.store.session_path.write_text("{broken", encoding="utf-8")
        with patch("nodeway.storage.read_json", side_effect=lambda p: {} if p.name == "examples.json" else read_json(p)):
            with self.assertLogs("nodeway.storage", "ERROR"):
                self.store.load()
                self.assertEqual(self.store.restore(), doc)

    def test_interrupted_install_never_overwrites_existing_work(self):
        doc = {**blank("User story"), "id": "story"}
        self.store.write(doc)
        self.store.load()
        self.assertEqual(self.store.library["story"][0], doc)
        self.assertIn("illustrate", self.store.library)

    def test_upgrade_respects_deleted_examples(self):
        save_json(self.root / "config/examples.json", {"installed": True})
        self.store.load()
        self.assertNotIn("story", self.store.library)
        self.assertIn("illustrate", self.store.library)
        self.store.remove("illustrate")
        self.store.load()
        self.assertNotIn("illustrate", self.store.library)


if __name__ == "__main__":
    unittest.main()
