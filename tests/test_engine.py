import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from nodeway.engine import completion, execute, parse_xml, payload
from nodeway.model import WorkflowError, blank, connect, make_node, node_by_id, validate
from nodeway.storage import Store, save_json


class Workflows(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.directory.name))
        self.store.load()

    def tearDown(self):
        self.directory.cleanup()

    def test_examples(self):
        self.assertEqual(len(self.store.library), 10)
        for doc, _, _ in self.store.library.values():
            result, _ = execute(
                doc,
                request=lambda *args: {"reply": "Yes", "thinking": "Steps"},
                generate=lambda *args, **kwargs: "data:image/webp;base64,AAAA",
            )
            validate(result)
            if doc["id"] in ("story", "prompt", "extract"):
                self.assertEqual(doc, result)

    def test_combine_and_fanout(self):
        doc = self.store.library["story"][0]
        extra = make_node("display", -42, 78)
        doc["nodes"].append(extra)
        connect(doc, "join", "text", extra["id"], "text")
        join = node_by_id(doc, "join")
        join["entries"].reverse()
        join["entries"][0].update(prefix="(", postfix=")")
        join["separator"] = " / "
        result, outputs = execute(doc)
        text = node_by_id(result, "story")["text"]
        self.assertTrue(text.startswith("(Mara "))
        self.assertIn(") / The lighthouse", text)
        self.assertEqual(text, outputs[extra["id"]]["text"])
        self.assertNotEqual(text, node_by_id(doc, "story")["text"])

    def test_image_caption_is_text_not_vision_data(self):
        doc = self.store.library["story"][0]
        pic = make_node("image", 0, 300)
        pic["text"] = "The sky turned gold."
        doc["nodes"].append(pic)
        connect(doc, pic["id"], "caption", "join", "b")
        _, result = execute(doc)
        self.assertTrue(result["story"]["text"].endswith(pic["text"]))
        self.assertEqual(result[pic["id"]]["image"], "")
        with self.assertRaises(WorkflowError):
            connect(doc, pic["id"], "image", "join", "b")

    def test_invalid_connections_are_atomic(self):
        doc = self.store.library["story"][0]
        doc["nodes"].append(make_node("image", 0, 0))
        with self.assertRaises(WorkflowError):
            connect(doc, doc["nodes"][-1]["id"], "image", "join", "a")
        with self.assertRaises(WorkflowError):
            connect(doc, "join", "text", "join", "a")
        self.assertEqual(len(doc["links"]), 3)
        validate(doc)

    def test_xml(self):
        xml = '<p>Hello <a href="x">you</a></p><p><![CDATA[&]]></p>'
        self.assertEqual(
            parse_xml(xml, ["other"], False), {"p": "Hello you\n&", "a": "you", "other": ""}
        )
        self.assertNotIn("a", parse_xml(xml, [], True))
        with self.assertRaises(WorkflowError):
            parse_xml("<!DOCTYPE foo><x/>", [], True)
        with self.assertRaises(WorkflowError):
            parse_xml("<broken>", [], False)

    def test_chat(self):
        n = make_node("llm", 0, 0)
        self.assertEqual(
            payload(n, {"system": "context"})["messages"],
            [{"role": "system", "content": "context"}],
        )
        data = payload(n, {"user": "look", "image": "data:image/png;base64,AAAA"})
        self.assertEqual(data["messages"][0]["content"][1]["type"], "image_url")
        with self.assertRaises(WorkflowError):
            payload(n, {})
        with patch("nodeway.remote.build_opener") as client:
            response = client.return_value.open.return_value.__enter__.return_value
            response.read.return_value = json.dumps(
                {"choices": [{"message": {"content": "reply", "reasoning_content": "notes"}}]}
            ).encode()
            result = completion(
                n, {"user": "hello"}, {"Custom": "test-only", "url": "https://example.org/v1"}
            )
            self.assertEqual(result, {"reply": "reply", "thinking": "notes"})

    def test_session_and_presets(self):
        doc = blank("日本語")
        self.store.write(doc, preset=True)
        self.store.remove("story")
        save_json(self.store.session_path, doc)
        self.store.load()
        self.assertNotIn("story", self.store.library)
        self.assertTrue(self.store.library[doc["id"]][1])
        self.assertEqual(self.store.restore(), doc)
        with self.assertRaises(WorkflowError):
            validate({**doc, "id": "../bad-path"})
        with self.assertRaises(WorkflowError):
            validate({**doc, "apiKey": "not allowed"})


if __name__ == "__main__":
    unittest.main()
