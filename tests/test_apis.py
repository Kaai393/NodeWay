import base64
import json
import unittest
from threading import Event
from unittest.mock import Mock, patch

from nodeway.conversation import history, turn, with_response
from nodeway.engine import execute, payload
from nodeway.horde import ANONYMOUS, generate_image, generation_payload, read_image
from nodeway.model import WorkflowError, connect, make_node, node_by_id, validate
from nodeway.remote import api_base, fetch_models
from tests.helpers import chat_test_inputs, isolated, request_test_inputs


class Requests(unittest.TestCase):
    def setUp(self):
        self.store = isolated(self)
        self.chat = chat_test_inputs()
        self.store.write(self.chat)
        self.sample = request_test_inputs()
        # Only the transport is under test. Image processing has separate pixel tests.
        self.image = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n").decode()

    def test_private_settings_and_transcript(self):
        self.store.save_settings(
            {"url": "https://example.org/v1", "Horde": "private", "Custom": "session"}
        )
        self.assertEqual(
            self.store.settings(), {"url": "https://example.org/v1", "Horde": "private"}
        )
        turns = [turn("user", "First"), turn("assistant", "Previous")]
        updated = with_response(turns, "Replacement", 1)
        self.store.save_chat("chat", updated)
        self.assertEqual(self.store.chat("chat"), updated)
        self.assertEqual(history(updated)[1]["content"], "Replacement")
        self.assertEqual(history(updated, 1), history(turns[:1]))
        self.assertEqual(turns[1]["variants"], ["Previous"])
        with self.assertRaises(WorkflowError):
            self.store.save_chat("../unsafe", [])
        exported = self.store.library["chat"][2].read_text(encoding="utf8")
        for item in ("private", "session", "Replacement"):
            self.assertNotIn(item, exported)
        self.store.remove("chat")
        self.assertFalse(self.store.chat_path("chat").exists())

    def test_multi_pass(self):
        turns = [turn("user", "u1"), turn("assistant", "a1"), turn("user", "u2")]
        h = node_by_id(self.chat, "history")
        h.update(postRole="system", postMessage="Post")
        other = make_node("llm", 760, 35)
        self.chat["nodes"].extend([other, make_node("anima", 0, 100)])
        connect(self.chat, "history", "history", other["id"], "history")
        connect(self.chat, "model", "reply", other["id"], "user")
        connect(self.chat, other["id"], "reply", "reply", "text")
        calls = []

        def request(node, inputs, _):
            calls.append(payload(node, inputs)["messages"])
            return {"reply": "Draft" if len(calls) == 1 else "Complete", "thinking": ""}

        doc, results = execute(self.chat, request=request, chat_only=True, history=history(turns))
        self.assertEqual(
            [m["role"] for m in calls[0]], ["system", "user", "assistant", "user", "system"]
        )
        self.assertEqual([m["content"] for m in calls[1]], ["u1", "a1", "u2", "Post", "Draft"])
        self.assertEqual(results["reply"]["text"], "Complete")
        self.assertNotIn("Complete", json.dumps(doc))
        self.assertEqual(len(turns), 3)
        with self.assertRaises(WorkflowError):
            connect(self.chat, "history", "history", "reply", "text")
        with self.assertRaises(WorkflowError):
            connect(self.chat, "persona", "text", "model", "history")
        h["postRole"] = "user"
        connect(self.chat, "persona", "text", "history", "post")
        self.assertEqual(
            execute(self.chat, request=request, chat_only=True)[1]["history"]["history"][0]["role"],
            "user",
        )

    def test_models_and_urls(self):
        for invalid in [
            "http://example.org",
            "https://user:pwd@example.org/v1",
            "file:///demo",
            "https://example.org?key=test",
        ]:
            with self.assertRaises(WorkflowError):
                api_base({"url": invalid})
        cfg = {"url": "https://example.org/edge/v1/chat/completions/", "Custom": "test-key"}
        with patch("nodeway.remote.build_opener") as client:
            response = client.return_value.open.return_value.__enter__.return_value
            response.read.return_value = b'{"data":[{"id":"Y"},{"id":"A"},{"id":"A"}]}'
            self.assertEqual(fetch_models(cfg), ["A", "Y"])
            req = client.return_value.open.call_args.args[0]
            self.assertEqual(req.full_url, "https://example.org/edge/v1/models")
            self.assertEqual(req.get_header("Authorization"), "Bearer test-key")
            self.assertEqual(req.get_method(), "GET")
            response.read.return_value = b'{"data":[]}'
            with self.assertRaises(WorkflowError):
                fetch_models(cfg)

    def test_horde_workflow(self):
        for kind, model in [("anima", "Anima-Turbo-v1.1"), ("krea", "Krea2-Turbo_fp8")]:
            node = make_node(kind, 0, 0)
            defaults = generation_payload(node, {"text": "Sky"}, True)
            self.assertEqual(defaults["models"], [model])
            self.assertEqual(defaults["prompt"], "Sky")
            self.assertTrue(defaults["shared"] and defaults["allow_downgrade"])
            self.assertEqual(
                defaults["params"],
                {
                    "sampler_name": "er_sde",
                    "scheduler": "simple",
                    "n": 1,
                    "steps": 8,
                    "cfg_scale": 1,
                    "width": 1024,
                    "height": 1024,
                },
            )
            node.update(seed="303", width=768, replaceUnsafe=False)
            queued = [
                {"id": "abc-123"},
                {"done": False, "queue_position": 1, "wait_time": 3},
                {"done": True},
                {"generations": [{"img": self.image.split(",")[1]}]},
            ]
            stop = Mock()
            stop.wait.return_value = False
            with patch("nodeway.horde.exchange", side_effect=queued) as api:
                img = generate_image(
                    node, {"text": "Sky", "negative": "clouds"}, {"Horde": "secret"}, cancel=stop
                )
                self.assertEqual(img, self.image)
                self.assertEqual(
                    [c.args[0].split("generate/")[1] for c in api.call_args_list],
                    ["async", "check/abc-123", "check/abc-123", "status/abc-123"],
                )
                args = api.call_args_list[0].args
                self.assertEqual(args[2]["apikey"], "secret")
                self.assertEqual(args[3]["prompt"], "Sky###clouds")
                self.assertFalse(args[3]["replacement_filter"] or args[3]["shared"])
                self.assertEqual(args[3]["params"]["seed"], "303")
                self.assertEqual(args[3]["params"]["width"], 768)
                self.assertNotIn("apikey", api.call_args_list[-1].args[2])

    def test_horde_failure_and_cancel(self):
        node = make_node("krea", 0, 0)
        with self.assertRaises(WorkflowError):
            generation_payload(node, {})
        stop = Event()
        stop.set()
        with patch("nodeway.horde.exchange", return_value={"id": "123-abc"}) as api:
            with self.assertRaisesRegex(WorkflowError, "cancelled"):
                generate_image(node, {"text": "Sky"}, {"Horde": ANONYMOUS}, cancel=stop)
            self.assertEqual(api.call_args.kwargs["method"], "DELETE")
        stop = Mock()
        stop.wait.return_value = False
        with (
            patch(
                "nodeway.horde.exchange",
                side_effect=[{"id": "123-abc"}, {"done": True, "faulted": True}, {}],
            ),
            self.assertRaisesRegex(WorkflowError, "could not complete"),
        ):
            generate_image(node, {"text": "Sky"}, {}, cancel=stop)
        for bad in [
            {"img": "!"},
            {"img": "https://example.org/bad"},
            {"img": self.image, "censored": True},
        ]:
            with self.assertRaises(WorkflowError):
                read_image(bad)
        with patch(
            "nodeway.horde.exchange", return_value=base64.b64decode(self.image.split(",")[1])
        ) as host:
            self.assertEqual(read_image({"img": "https://cdn.r2.dev/object"}), self.image)
            self.assertEqual(len(host.call_args.args), 2)
        for change in [{"width": 53}, {"height": 8000}, {"steps": -1}, {"apikey": "secret"}]:
            node = {**make_node("anima", 0, 0), **change}
            with self.assertRaises(WorkflowError):
                validate({**self.sample, "nodes": [node], "links": []})

    def test_image_to_vision_and_legacy_provider(self):
        vision = {**make_node("llm", 1200, 0), "provider": "OpenAI", "completionTokens": True}
        graph = {**self.sample, "nodes": [*self.sample["nodes"], vision]}
        connect(graph, "art", "image", vision["id"], "image")
        connect(graph, "scene", "text", vision["id"], "user")
        request = Mock(return_value={"reply": "Caption", "thinking": ""})
        render = Mock(return_value=self.image)
        doc, _ = execute(graph, request=request, generate=render)
        self.assertEqual(vision["provider"], "OpenAI")
        self.assertEqual(doc["nodes"][-1]["provider"], "Custom")
        args = request.call_args.args
        body = payload(args[0], args[1])
        self.assertEqual(body["messages"][0]["content"][1]["image_url"]["url"], self.image)
        self.assertEqual(body["max_completion_tokens"], 1024)
        render.assert_called_once()

    def test_request_error_redaction(self):
        from urllib.error import HTTPError

        with (
            patch("nodeway.remote.build_opener") as client,
            self.assertLogs("nodeway.remote", "ERROR") as logs,
        ):
            client.return_value.open.side_effect = HTTPError(
                "https://example.org", 401, "secret-value", {}, None
            )
            with self.assertRaises(WorkflowError) as error:
                fetch_models({"url": "https://example.org", "Custom": "secret-value"})
        self.assertIn("401", str(error.exception))
        self.assertNotIn("secret-value", str(error.exception) + str(logs.output))
