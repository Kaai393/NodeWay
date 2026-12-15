import unittest

from nodeway.conversation import turn
from nodeway.model import WorkflowError, blank
from nodeway.storage import Store, read_json, save_json
from tests.helpers import isolated


class LibraryFolders(unittest.TestCase):
    def setUp(self):
        self.store = isolated(self)
        self.root = self.store.root

    def test_nested_move_rename_save_and_reload(self):
        s = self.store
        source = s.create_folder("workflows", "Worlds")
        child = s.create_folder(source, "Cities")
        doc = blank("Tokyo")
        key = doc["id"]
        s.write(doc, folder=child)
        s.save_chat(key, [turn("user", "Hello!")])
        old = s.library[key][2]
        new = s.rename_folder(source, "世界")
        self.assertFalse(old.exists())
        self.assertEqual(s.folder_of(key), new + "/Cities")
        doc["name"] = "東京"
        s.write(doc)
        s.load()
        self.assertIn("workflows/世界/Cities", s.folders)
        self.assertEqual(read_json(s.library[key][2])["name"], "東京")
        s.move(key, "workflows")
        self.assertEqual(s.library[key][2].parent, self.root / "workflows")
        s.remove_folder(new + "/Cities")
        s.remove_folder(new)
        s.load()
        self.assertEqual(s.chat(key)[0]["variants"], ["Hello!"])
        self.assertEqual(s.library[key][0], doc)

    def test_preset_is_independent_and_cannot_be_moved_into_workflows(self):
        folder = self.store.create_folder("presets", "Writing")
        doc = blank("Outline")
        self.store.write(doc, True, folder)
        s = Store(self.root)
        s.load()
        self.assertIsNone(s.restore())
        self.assertEqual(s.folder_of(doc["id"]), folder)
        self.assertTrue(s.library[doc["id"]][1])
        with self.assertRaises(WorkflowError):
            s.move(doc["id"], "workflows")
        with self.assertRaises(WorkflowError):
            s.write(blank(), False, folder)
        s.move(doc["id"], "presets")
        s.remove_folder(folder)
        self.assertTrue(s.library[doc["id"]][2].is_file())

    def test_portable_names_collisions_and_empty_only_deletion(self):
        s = self.store
        for name in [
            "",
            "../bad",
            "sub/path",
            "..",
            "C:\\outside",
            ".dot",
            "NUL",
            "con.txt",
            "end.",
            "x:y",
        ]:
            with self.subTest(name=name), self.assertRaises(WorkflowError):
                s.create_folder("workflows", name)
        for path in ["presets/../config", "config", "workflows//x", "/tmp", "workflows/."]:
            with self.assertRaises(WorkflowError):
                s.folder_path(path)
        folder = s.create_folder("workflows", "Saved")
        with self.assertRaises(WorkflowError):
            s.create_folder("workflows", "saved")
        doc = blank()
        s.write(doc)
        key = doc["id"]
        copy = self.root / folder / (key + ".json")
        save_json(copy, blank("Other file"))
        with self.assertRaises(WorkflowError):
            s.move(key, folder)
        self.assertEqual(read_json(copy)["name"], "Other file")
        for path in [folder, "workflows", "presets"]:
            with self.assertRaises(WorkflowError):
                s.remove_folder(path)
        with self.assertRaises(WorkflowError):
            s.rename_folder("presets", "renamed")

    def test_links_are_ignored_on_scan_and_checked_again_on_save(self):
        s = self.store
        folder = s.create_folder("workflows", "Safe")
        doc = blank()
        s.write(doc, folder=folder)
        path = self.root / folder
        path.rename(self.root / "backup")
        try:
            path.symlink_to(self.root / "backup", target_is_directory=True)
        except OSError:
            self.skipTest("Links unavailable")
        with self.assertRaises(WorkflowError):
            s.write(doc)
        with self.assertRaises(WorkflowError):
            s.move(doc["id"], "workflows")
        with self.assertLogs("nodeway.storage", "ERROR"):
            s.load()
        self.assertNotIn(folder, s.folders)
        self.assertFalse(s.library)
