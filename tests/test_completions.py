"""OpenAI-compatible request contracts. All transports here are simulated."""

import json
import unittest
from unittest.mock import patch

from nodeway.dialogs import parse_stops, stop_lines
from nodeway.engine import completion, execute, payload
from nodeway.model import WorkflowError, blank, connect, make_node, validate
from nodeway.remote import api_base, fetch_models
from tests.helpers import append, isolated


class Completions(unittest.TestCase):
    def setUp(self):
        self.url = "https://api.example.org/instance/v1"
        self.cfg = {"url": self.url + "/chat/completions/", "Custom": "test-secret"}
        self.doc = blank()
        self.prompt = append(self.doc, "text", "prompt", text="Chapter 1\n\n  ")
        self.model = append(self.doc, "text_completion", "model", model=" writer ")
        append(self.doc, "display", "output")
        connect(self.doc, "prompt", "text", "model", "prompt")
        connect(self.doc, "model", "text", "output", "text")

    def test_full_text_request_and_result_via_graph(self):
        self.model.update(
            maxTokens=200,
            suffix="\nThe end.",
            temperature=0,
            topP=0.9,
            bestOf=3,
            frequencyPenalty=-0.2,
            presencePenalty=0.5,
            completionSeed=0,
            echo=True,
            stop=["Chapter 2", "\n\n"],
            logprobs=0,
            topK=50,
            minP=0.05,
            repetitionPenalty=1.1,
        )
        probs = {"tokens": ["At"], "token_logprobs": [-0.76]}
        body = {"choices": [{"text": "  At dawn.\n", "logprobs": probs}]}
        with patch("nodeway.remote.build_opener") as opener:
            http = opener.return_value.open
            http.return_value.__enter__.return_value.read.return_value = json.dumps(body).encode()
            updated, results = execute(self.doc, self.cfg)
            request = http.call_args.args[0]
            self.assertEqual(request.full_url, self.url + "/completions")
            self.assertEqual(request.get_method(), "POST")
            self.assertEqual(request.get_header("Authorization"), "Bearer test-secret")
            self.assertEqual(
                json.loads(request.data),
                {
                    "model": "writer",
                    "stream": False,
                    "prompt": "Chapter 1\n\n  ",
                    "suffix": "\nThe end.",
                    "temperature": 0,
                    "max_tokens": 200,
                    "top_p": 0.9,
                    "frequency_penalty": -0.2,
                    "presence_penalty": 0.5,
                    "best_of": 3,
                    "echo": True,
                    "seed": 0,
                    "stop": ["Chapter 2", "\n\n"],
                    "logprobs": 0,
                    "top_k": 50,
                    "min_p": 0.05,
                    "repetition_penalty": 1.1,
                },
            )
        self.assertEqual(results["output"]["text"], "  At dawn.\n")
        self.assertEqual(json.loads(results["model"]["logprobs"]), probs)
        self.assertNotIn("test-secret", json.dumps(updated))
        self.assertNotIn("example.org", json.dumps(updated))
        self.assertNotIn("At dawn.", json.dumps(self.doc))

    def test_minimal_text_body_and_suffix_wire_precedence(self):
        self.model.pop("maxTokens")
        self.model["suffix"] = "local"
        append(self.doc, "text", "suffix", text="")
        connect(self.doc, "suffix", "text", "model", "suffix")
        with patch("nodeway.engine.exchange", return_value={"choices": [{"text": "A"}]}) as api:
            _, values = execute(self.doc, self.cfg)
            self.assertEqual(values["model"], {"text": "A", "logprobs": ""})
            self.assertEqual(
                api.call_args.args[3],
                {
                    "model": "writer",
                    "prompt": self.prompt["text"],
                    "stream": False,
                },
            )
            self.doc["nodes"][-1]["text"] = "wired"
            execute(self.doc, self.cfg)
            self.assertEqual(api.call_args.args[3]["suffix"], "wired")

    def test_prefill_follows_history_user_and_vision_without_altering_history(self):
        model = {**make_node("llm", 0, 0), "prefill": "Answer:\n  "}
        history = [{"role": "user", "content": "before"}, {"role": "assistant", "content": "yes"}]
        inputs = {"system": "context", "history": history, "user": "describe", "image": "img"}
        messages = payload(model, inputs)["messages"]
        self.assertEqual(
            [m["role"] for m in messages], ["system", "user", "assistant", "user", "assistant"]
        )
        self.assertEqual(messages[-2]["content"][-1]["image_url"]["url"], "img")
        self.assertEqual(messages[-1], {"role": "assistant", "content": "Answer:\n  "})
        self.assertEqual(len(history), 2)
        self.assertEqual(payload(model, {**inputs, "prefill": ""})["messages"], messages[:-1])
        self.assertEqual(payload(model, {"system": "sys"})["messages"][-1], messages[-1])

    def test_prefill_wired_and_response_is_not_duplicated(self):
        graph = blank()
        append(graph, "text", "user", text="test")
        append(graph, "text", "start", text="ready\n")
        append(graph, "llm", "chat", prefill="stored")
        connect(graph, "start", "text", "chat", "prefill")
        connect(graph, "user", "text", "chat", "user")
        result = {"choices": [{"message": {"content": "done", "reasoning": "note"}}]}
        cfg = {"url": self.url + "/completions"}
        with patch("nodeway.engine.exchange", return_value=result) as api:
            _, values = execute(graph, cfg)
            self.assertEqual(api.call_args.args[0], self.url + "/chat/completions")
            self.assertEqual(
                api.call_args.args[3]["messages"][-1], {"role": "assistant", "content": "ready\n"}
            )
        self.assertEqual(values["chat"], {"reply": "done", "thinking": "note"})

    def test_model_discovery_from_either_full_endpoint(self):
        for suffix in ("", "/", "/chat/completions/", "/completions", "/completions/"):
            cfg = {"url": self.url + suffix}
            self.assertEqual(api_base(cfg), self.url)
            with patch("nodeway.remote.exchange", return_value={"data": [{"id": "a"}]}) as api:
                self.assertEqual(fetch_models(cfg), ["a"])
                self.assertEqual(api.call_args.args[0], self.url + "/models")

    def test_new_settings_round_trip(self):
        store = isolated(self)
        self.model.update(suffix="\nB", bestOf=10, stop=["!", "\n", "\\n", "  "], completionSeed=-9)
        append(self.doc, "llm", "chat", prefill="A\n")
        self.assertEqual(parse_stops(stop_lines(self.model["stop"])), self.model["stop"])
        with self.assertRaises(WorkflowError):
            parse_stops("1\n2\n3\n4\n5")
        store.write(self.doc)
        store.load()
        self.assertEqual(store.library[self.doc["id"]][0], self.doc)

    def test_invalid_options_and_ports(self):
        for fields in [
            {"stop": ["!"] * 5},
            {"stop": [""]},
            {"stop": "no"},
            {"suffix": {}},
            {"maxTokens": False},
            {"temperature": float("inf")},
            {"bestOf": 21},
            {"logprobs": 6},
            {"echo": 1},
            {"completionSeed": 2**63},
            {"topP": -0.1},
            {"effort": "high"},
            {"prefill": "chat only"},
            {"frequencyPenalty": 3},
            {"repetitionPenalty": 0},
            {"topK": 1.5},
            {"apiKey": "secret"},
        ]:
            invalid = {**self.model, **fields}
            with self.assertRaises(WorkflowError):
                validate({**blank(), "nodes": [invalid]})
        chat = {**make_node("llm", 0, 0), "prefill": [1]}
        with self.assertRaises(WorkflowError):
            validate({**blank(), "nodes": [chat]})
        append(self.doc, "history", "history")
        with self.assertRaises(WorkflowError):
            connect(self.doc, "history", "history", "model", "prompt")

    def test_missing_prompt_model_or_malformed_response(self):
        with patch("nodeway.engine.exchange") as api:
            with self.assertRaisesRegex(WorkflowError, "prompt"):
                completion(self.model, {}, self.cfg)
            with self.assertRaisesRegex(WorkflowError, "model"):
                completion({**self.model, "model": " "}, {"prompt": "ok"}, self.cfg)
            api.assert_not_called()
            for body in (
                {},
                {"choices": []},
                {"choices": [{"text": 20}]},
                {"choices": [{"message": {}}]},
            ):
                api.return_value = body
                with self.assertRaises(WorkflowError):
                    execute(self.doc, self.cfg)
