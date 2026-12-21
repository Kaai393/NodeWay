import json
import unittest
from unittest.mock import patch

from nodeway.engine import completion, execute, parse_xml, payload
from nodeway.model import WorkflowError, blank, connect, make_node, node_by_id, validate
from nodeway.storage import save_json
from tests.helpers import append, isolated, join_test_inputs


class Workflows(unittest.TestCase):
    def setUp(self):
        self.store = isolated(self)

    def test_legacy_text_defaults_to_literal(self):
        doc = join_test_inputs()
        for n in doc["nodes"]:
            n.pop("dynamicPrompts", None)
        doc["nodes"][0]["text"] = "{one|two}"
        result, _ = execute(doc)
        self.assertEqual(node_by_id(result, "out")["text"], "{one|two}\n\nB")

    def test_combine_and_fanout(self):
        doc = join_test_inputs()
        extra = make_node("display", -42, 78)
        doc["nodes"].append(extra)
        connect(doc, "join", "text", extra["id"], "text")
        join = node_by_id(doc, "join")
        join["entries"].reverse()
        join["entries"][0].update(prefix="(", postfix=")")
        join["separator"] = " / "
        result, outputs = execute(doc)
        text = node_by_id(result, "out")["text"]
        self.assertEqual(text, "(B) / A")
        self.assertEqual(text, outputs[extra["id"]]["text"])
        self.assertNotIn("text", node_by_id(doc, "out"))

    def test_combine_skips_empty_rows(self):
        doc = join_test_inputs()
        join = node_by_id(doc, "join")
        node_by_id(doc, "right")["text"] = "  "
        join["entries"][1].update(prefix="[", postfix="]")
        join["separator"] = " | "
        _, outputs = execute(doc)
        # By default a blank part keeps its row, prefix, spacing and separator.
        self.assertEqual(outputs["out"]["text"], "A | [  ]")
        join["skipEmpty"] = True
        _, outputs = execute(doc)
        self.assertEqual(outputs["out"]["text"], "A")
        # Blank means empty or whitespace-only; a real value still joins.
        node_by_id(doc, "right")["text"] = "B"
        _, outputs = execute(doc)
        self.assertEqual(outputs["out"]["text"], "A | [B]")

    def test_read_and_save_text_files(self):
        doc = blank()
        append(doc, "read_text", "source", text="line one\nline two")
        append(doc, "save_text", "out", 400, 0)
        append(doc, "display", "view", 780, 0)
        connect(doc, "source", "text", "out", "text")
        connect(doc, "out", "text", "view", "text")
        graph, results = execute(doc, root=self.store.root)
        # The embedded text passes through, and a real file was written.
        self.assertEqual(results["view"]["text"], "line one\nline two")
        self.assertEqual(results["source"]["text"], "line one\nline two")
        filename = results["out"]["filename"]
        self.assertTrue(filename.startswith("Text-"))
        self.assertTrue(filename.endswith(".txt"))
        written = (self.store.root / "exports" / filename).read_text(encoding="utf-8")
        self.assertEqual(written, "line one\nline two")
        # A second run writes another file instead of overwriting the first.
        _, results = execute(doc, root=self.store.root)
        self.assertNotEqual(results["out"]["filename"], filename)
        # Without a wired, nonempty value the run stops with a clear message.
        doc = blank()
        append(doc, "save_text", "out", 0, 0)
        with self.assertRaises(WorkflowError):
            execute(doc, root=self.store.root)
        append(doc, "text", "blank", text="   ")
        connect(doc, "blank", "text", "out", "text")
        with self.assertRaises(WorkflowError):  # whitespace-only is not saved
            execute(doc, root=self.store.root)

    def test_image_caption_is_text_not_vision_data(self):
        doc = join_test_inputs()
        pic = make_node("image", 0, 300)
        pic["text"] = "The sky turned gold."
        doc["nodes"].append(pic)
        connect(doc, pic["id"], "caption", "join", "b")
        _, result = execute(doc)
        self.assertTrue(result["out"]["text"].endswith(pic["text"]))
        self.assertEqual(result[pic["id"]]["image"], "")
        with self.assertRaises(WorkflowError):
            connect(doc, pic["id"], "image", "join", "b")

    def test_invalid_connections_are_atomic(self):
        doc = join_test_inputs()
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
        self.assertTrue(self.store.library[doc["id"]][1])
        save_json(self.store.session_path, doc)
        self.store.load()
        self.assertEqual(len(self.store.library), 1)
        self.assertTrue(self.store.library[doc["id"]][1])
        self.assertEqual(self.store.restore(), doc)
        with self.assertRaises(WorkflowError):
            validate({**doc, "id": "../bad-path"})
        with self.assertRaises(WorkflowError):
            validate({**doc, "apiKey": "not allowed"})


if __name__ == "__main__":
    unittest.main()
