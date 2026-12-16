"""Check the shipped 1.8 graphs against the real payloads with no paid calls."""

import unittest
from unittest.mock import Mock, patch

from nodeway.conversation import history, send_branch, turn
from nodeway.engine import execute, payload
from nodeway.examples import open_example
from nodeway.horde import generation_payload
from nodeway.images import decode, image_bytes
from nodeway.model import WorkflowError, node_by_id
from nodeway.tavern import load_card, write_card
from tests.helpers import isolated
from tests.test_examples import pixels


class NewWorkflows(unittest.TestCase):
    def test_style_uses_two_ordered_references_or_no_call(self):
        doc = open_example("compare-style")
        text = "Edges: A uses crisp contours whereas B uses soft transitions."
        request, generate = Mock(return_value={"reply": text}), Mock()
        for a, b in (("", ""), (pixels(1), ""), (pixels(7), pixels(7))):
            node_by_id(doc, "ref1")["image"] = a
            node_by_id(doc, "ref2")["image"] = b
            with self.assertRaises(WorkflowError):
                execute(doc, request=request, generate=generate)
            request.assert_not_called()
        node_by_id(doc, "ref2")["image"] = pixels(2)
        output, values = execute(doc, request=request, generate=generate)
        request.assert_called_once()
        parts = payload(*request.call_args.args[:2])["messages"][0]["content"]
        self.assertEqual([part["type"] for part in parts], ["image_url", "image_url", "text"])
        self.assertEqual(
            [decode(part["image_url"]["url"]).pixel(0, 0) & 0xFFFFFF for part in parts[:2]], [7, 2]
        )
        for word in (
            "subject-independently",
            "A vs B",
            "Never review the images separately",
            "medium",
            "art direction",
        ):
            self.assertIn(word, parts[2]["text"])
        self.assertEqual(node_by_id(output, "report")["text"], text)
        self.assertEqual(values["report"]["text"], text)
        generate.assert_not_called()

    def test_card_png_to_checked_anima_batch_and_previews(self):
        store = isolated(self)
        doc = open_example("illustrate-a-card")
        fields = {
            "name": "Indigo",
            "description": "Silver braid",
            "personality": "Curious",
            "scenario": "Maps the coast",
            "system_prompt": "do not transmit this field",
        }
        card = write_card({"image": pixels(0x415BA3), "stFields": fields}, {})
        path = store.root / "portrait.png"
        path.write_bytes(image_bytes(card)[0])
        node_by_id(doc, "card").update(load_card(path))
        output_images = []
        prompts = []

        def generate(node, args, credentials, **kwargs):
            data = generation_payload(node, args)
            self.assertEqual(data["models"], ["Anima-Turbo-v1.1"])
            self.assertEqual([data["params"][dim] for dim in ("width", "height")], [896, 1152])
            self.assertEqual(data["params"]["steps"], 8)
            self.assertNotIn("image", args)
            prompts.append(data["prompt"])
            return pixels(len(prompts))

        reply = "".join(f"<scene{i}>Indigo &amp; the coast {i}</scene{i}>" for i in [4, 1, 3, 2])
        response = {"choices": [{"message": {"content": reply}}]}
        with patch("nodeway.engine.exchange", return_value=response) as send:
            graph, values = execute(
                doc,
                {"url": "https://example.invalid/v1"},
                root=store.root,
                generate=generate,
                generated=lambda n, img: output_images.append(img),
            )
        send.assert_called_once()
        self.assertTrue(send.call_args.args[0].endswith("/v1/chat/completions"))
        system, user = send.call_args.args[3]["messages"]
        self.assertIn("Never recreate", system["content"])
        photo, words = user["content"]
        self.assertEqual(photo["type"], "image_url")
        image = photo["image_url"]["url"]
        self.assertEqual(decode(image).pixel(0, 0) & 0xFFFFFF, 0x415BA3)
        self.assertNotIn(b"chara", image_bytes(image)[0])
        self.assertNotIn(b"ccv3", image_bytes(image)[0])
        for key, text in fields.items():
            if key == "system_prompt":
                self.assertNotIn(text, words["text"])
            else:
                self.assertIn(text, words["text"])
        self.assertEqual(prompts, [f"Indigo & the coast {i}" for i in range(1, 5)])
        self.assertEqual(output_images, [pixels(i) for i in range(1, 5)])
        for i in range(1, 5):
            self.assertEqual(values[f"art{i}_view"]["image"], pixels(i))
            self.assertNotIn("image", node_by_id(graph, f"art{i}_view"))
        self.assertFalse(list((store.root / "images").iterdir()))

    def test_missing_card_or_portrait_and_malformed_xml_stop_before_jobs(self):
        doc = open_example("illustrate-a-card")
        request, generate = Mock(), Mock()
        card = node_by_id(doc, "card")
        for fields in ({}, {"name": "Indigo"}):
            card["stFields"] = fields
            with self.assertRaises(WorkflowError):
                execute(doc, request=request, generate=generate)
            request.assert_not_called()
        card["image"] = pixels(123)
        for last in ("", "  fIrSt  ", "bad###negative", "<unclosed>"):
            request.return_value = {
                "reply": "<scene1>First</scene1><scene2>B</scene2><scene3>C</scene3>"
                + f"<scene4>{last}</scene4>"
            }
            with self.assertRaises(WorkflowError):
                execute(doc, request=request, generate=generate)
            generate.assert_not_called()

    def test_chat_transcript_sent_once_and_reply_returned(self):
        graph = open_example("simple-chat")
        self.assertEqual(
            [n["kind"] for n in send_branch(graph)], ["text", "history", "llm", "return"]
        )
        turns = [turn("user", "First"), turn("assistant", "Second"), turn("user", "Third")]
        request = Mock(return_value={"reply": "Fourth", "thinking": "private"})
        _, values = execute(graph, request=request, history=history(turns), chat_only=True)
        request.assert_called_once()
        messages = payload(*request.call_args.args[:2])["messages"]
        self.assertEqual(
            messages[0], {"role": "system", "content": node_by_id(graph, "system")["text"]}
        )
        self.assertEqual(messages[1:], history(turns))
        self.assertEqual(values["response"]["text"], "Fourth")
