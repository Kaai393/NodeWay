"""Stable Horde adapters, sampler metadata and v1 migration, without submitting jobs."""

import copy
import unittest
from unittest.mock import Mock, patch

from nodeway.engine import execute
from nodeway.horde import AGENT, fetch_samplers, generation_payload
from nodeway.model import (
    LORA_PORTS,
    TITLES,
    WorkflowError,
    blank,
    connect,
    make_node,
    node_by_id,
    validate,
)
from tests.helpers import append, isolated


class Adapters(unittest.TestCase):
    def setUp(self):
        self.doc = blank()
        append(self.doc, "text", "prompt", text="Harbor")
        append(self.doc, "text", "negative", text="fog")
        self.request = append(self.doc, "anima", "render")
        connect(self.doc, "prompt", "text", "render", "text")
        connect(self.doc, "negative", "text", "render", "negative")

    def render(self):
        payloads = {}

        def capture(node, args, credentials, **kwargs):
            payloads[node["kind"]] = generation_payload(node, args)
            return ""

        execute(self.doc, generate=capture)
        return payloads

    def test_five_adapters_by_slot_not_creation_order_and_fanout(self):
        append(self.doc, "krea", "second", sampler="k_euler")
        connect(self.doc, "prompt", "text", "second", "text")
        self.assertEqual(len(LORA_PORTS), 5)
        for i in range(5, 0, -1):
            key = f"style{i}"
            append(
                self.doc,
                "lora",
                key,
                loraName=f" {i} ",
                isVersion=i == 1,
                modelWeight=0.7,
                clipWeight=-0.5,
                triggerWords=f"  word{i}  " if i != 2 else "",
            )
            connect(self.doc, key, "lora", "render", f"lora{i}")
        connect(self.doc, "style4", "lora", "second", "lora5")
        payloads = self.render()
        self.assertEqual(payloads["anima"]["prompt"], "Harbor, word1, word3, word4, word5###fog")
        loras = payloads["anima"]["params"]["loras"]
        self.assertEqual([x["name"] for x in loras], list("12345"))
        self.assertEqual(loras[0], {"name": "1", "is_version": True, "clip": -0.5, "model": 0.7})
        self.assertEqual(payloads["krea"]["params"]["loras"], [loras[3]])
        self.assertEqual(payloads["krea"]["prompt"], "Harbor, word4")
        self.assertEqual(payloads["krea"]["params"]["sampler_name"], "k_euler")
        self.assertEqual(payloads["anima"]["params"]["sampler_name"], "er_sde")
        self.assertEqual(node_by_id(self.doc, "prompt")["text"], "Harbor")

    def test_bypass_and_disconnected_adapters_are_optional(self):
        append(self.doc, "lora", "unused")
        style = append(self.doc, "lora", "style", loraEnabled=False, triggerWords="dots")
        connect(self.doc, "style", "lora", "render", "lora3")
        data = self.render()["anima"]
        self.assertNotIn("loras", data["params"])
        self.assertEqual(data["prompt"], "Harbor###fog")
        style.update(loraName="Ink", loraEnabled=True)
        data = generation_payload(self.request, {"text": "Harbor###rain", "lora3": style})
        self.assertEqual(data["prompt"], "Harbor, dots###rain")
        self.assertEqual(data["params"]["loras"][0]["name"], "Ink")

    def test_only_lora_ports_accept_adapters_and_no_sixth_slot(self):
        append(self.doc, "lora", "style", loraName="Brush")
        original = copy.deepcopy(self.doc)
        for source, output, target in [
            ("style", "lora", "text"),
            ("style", "lora", "lora6"),
            ("prompt", "text", "lora1"),
            ("style", "lora", "width"),
        ]:
            with self.assertRaises(WorkflowError):
                connect(self.doc, source, output, "render", target)
        self.assertEqual(original, self.doc)
        with self.assertRaisesRegex(WorkflowError, "5 LoRAs"):
            generation_payload(self.request, {"text": "test", "lora6": {}})

    def test_bad_adapter_rejected_before_submission(self):
        style = append(self.doc, "lora", "style")
        connect(self.doc, "style", "lora", "render", "lora2")
        with patch("nodeway.horde.exchange") as http:
            for fields in [
                {"loraName": " "},
                {"loraName": "Ink", "isVersion": True},
                {"loraName": "123", "triggerWords": "bad###delimiter"},
            ]:
                style.update(fields)
                with self.assertRaisesRegex(WorkflowError, "LoRA 2"):
                    execute(self.doc)
            http.assert_not_called()

    def test_adapter_field_bounds_and_unknown_fields(self):
        for patch_data in [
            {"loraName": "a" * 256},
            {"loraEnabled": 1},
            {"isVersion": 1},
            {"clipWeight": 5.01},
            {"modelWeight": -5.01},
            {"clipWeight": True},
            {"modelWeight": float("nan")},
            {"triggerWords": "a" * 2001},
            {"apiKey": "x"},
        ]:
            node = {**make_node("lora", 0, 0), **patch_data}
            with self.assertRaises(WorkflowError):
                validate({**blank(), "nodes": [node]})
        for bad in ("k_euler\n", 10, "z" * 65, "/not_an_id"):
            self.request["sampler"] = bad
            with self.assertRaises(WorkflowError):
                validate(self.doc)

    def test_save_and_reload_preserves_sampler_and_lora(self):
        store = isolated(self)
        self.request["sampler"] = "DDIM"
        append(self.doc, "lora", "style", triggerWords="grain", loraName="1234", isVersion=True)
        connect(self.doc, "style", "lora", "render", "lora4")
        store.write(self.doc, preset=True)
        store.load()
        self.assertEqual(store.library[self.doc["id"]][0], self.doc)

    def test_sampler_contract_no_key_and_incompatible_pairs_filtered(self):
        catalog = {
            "samplers": {"er_sde": {}, "DDIM": {}, "bad id": {}, "foo": {}, "bar": None},
            "hard_constraints": {
                "rejected_sampler_scheduler_pairings": [
                    {"sampler": "foo", "scheduler": "simple"},
                    {"sampler": "DDIM", "scheduler": "karras"},
                ]
            },
        }
        with patch("nodeway.horde.exchange", return_value=catalog) as api:
            self.assertEqual(fetch_samplers(), ["DDIM", "er_sde"])
            api.assert_called_once_with(
                "https://aihorde.net/api/v2/status/sampler_constraints",
                "Horde samplers",
                AGENT,
                timeout=20,
            )
            self.assertEqual(set(AGENT), {"Client-Agent"})
            for invalid in ({}, {"samplers": []}, {"samplers": {"bad/name": {}}}):
                api.return_value = invalid
                with self.assertRaises(WorkflowError):
                    fetch_samplers()

    def test_old_manual_preview_stays_local(self):
        self.assertNotIn("generate", TITLES)
        graph = blank()
        append(graph, "text", "source", text="never transmit this")
        image = "data:image/png;base64,iVBORw0KGgo="
        append(graph, "image", "preview", label="Image Generation", image=image)
        card = node_by_id(graph, "preview")
        card["kind"] = "generate"
        append(graph, "llm", "next")
        graph["links"] = [
            {"from": "source", "port": "text", "to": "preview", "input": "text"},
            {"from": "preview", "port": "image", "to": "next", "input": "image"},
        ]
        render = Mock()
        request = Mock(return_value={"reply": "ok", "thinking": ""})
        updated, results = execute(graph, request=request, generate=render)
        render.assert_not_called()
        self.assertEqual(results["preview"]["image"], image)
        self.assertEqual(request.call_args.args[1], {"image": image})
        self.assertEqual(updated["links"], graph["links"][1:])
        self.assertEqual(node_by_id(updated, "preview")["kind"], "image")
        self.assertEqual(node_by_id(updated, "preview")["label"], "Image Input")
        self.assertEqual(card["kind"], "generate")
