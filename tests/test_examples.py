"""Offline end-to-end tests of the actual bundled JSON, not simplified graphs."""

import os
import unittest
from copy import deepcopy
from unittest.mock import Mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtGui import QImage

from nodeway.context import context_text
from nodeway.conversation import history, turn
from nodeway.engine import execute, payload
from nodeway.examples import EXAMPLES, open_example
from nodeway.horde import generation_payload
from nodeway.images import decode, encode
from nodeway.model import WorkflowError, connect, node_by_id, validate
from nodeway.storage import ROOT, read_json
from tests.helpers import append, chat_test_inputs, isolated


def pixels(rgb):
    image = QImage(32, 18, QImage.Format.Format_RGB32)
    image.fill(rgb)
    return encode(image)


class Examples(unittest.TestCase):
    def test_read_only_graphs_are_never_installed_or_reused(self):
        store = isolated(self)
        self.assertEqual(len(EXAMPLES), 16)
        self.assertEqual({p.stem for p in ROOT.joinpath("examples").glob("*.json")}, set(EXAMPLES))
        for key in EXAMPLES:
            a, b = open_example(key), open_example(key)
            self.assertNotEqual(a["id"], b["id"])
            self.assertEqual(a["nodes"], b["nodes"])
            self.assertTrue(any(n["lite"] for n in a["nodes"]))
            self.assertFalse(any(n["kind"] == "save_image" for n in a["nodes"]))
        self.assertFalse(store.library)
        with self.assertRaises(WorkflowError):
            open_example("../config/settings")

    def test_text_templates_assembles_and_slices_offline(self):
        store = isolated(self)
        doc = open_example("text-templates")
        _, results = execute(doc, root=store.root)
        brief = results["brief"]["text"]
        self.assertEqual(
            brief,
            "Subject: a lone lighthouse on a storm-lit cliff\n"
            "Medium: ink and wash with dry brush\n"
            "Mood: stormy evening light",
        )
        self.assertEqual(results["displayed"]["text"], brief)
        # The slicer keeps the top two lines and counts them.
        self.assertEqual(
            results["top"]["text"],
            "Subject: a lone lighthouse on a storm-lit cliff\n"
            "Medium: ink and wash with dry brush",
        )
        self.assertEqual(results["top"]["count"], "2")
        self.assertEqual(results["short"]["text"], results["top"]["text"])
        for line in ("Words: 19", "Lines: 3", "Paragraphs: 1"):
            self.assertIn(line, results["report"]["text"])

    def test_word_counts_wraps_numbers_and_ranks_offline(self):
        store = isolated(self)
        doc = open_example("word-counts")
        _, results = execute(doc, root=store.root)
        numbered = results["numbered"].get("text", "")
        # Every wrapped line is numbered in order, aligned to two digits.
        self.assertTrue(numbered.startswith(" 1. Pine Ridge pocket guide, fourth pass"))
        self.assertIn("10. Carry the new map, the spare battery and a", numbered)
        self.assertEqual([line.split(". ")[0].strip() for line in numbered.splitlines()][1], "2")
        ranking = results["ranking"]["text"]
        self.assertTrue(ranking.startswith("before: 3"))  # the most common four-letter word
        self.assertEqual(results["tally"]["count"], "32")  # distinct words of four letters or more
        for line in ("Words: 57", "Lines: 7", "Sentences: 4", "Paragraphs: 3"):
            self.assertIn(line, results["report"]["text"])

    def test_tag_cleanup_splits_filters_and_rejoins_offline(self):
        store = isolated(self)
        doc = open_example("tag-cleanup")
        _, results = execute(doc, root=store.root)
        # Ten tags are cut apart; three unwanted ones are removed, three
        # repeats are dropped, and the rest is sorted and rejoined.
        self.assertEqual(results["split"]["count"], "10")
        self.assertEqual(results["clean"]["text"], "masterpiece\nbest quality\nmasterpiece\nsolo\nbest quality\ndetailed background\nsolo")
        self.assertEqual(results["clean"]["count"], "7")
        self.assertEqual(results["unique"]["count"], "3")
        self.assertEqual(
            results["preview"]["text"],
            "best quality, detailed background, masterpiece, solo",
        )
        self.assertIn("Words: 6", results["measure"]["text"])

    def test_file_diff_reports_every_change_offline(self):
        store = isolated(self)
        doc = open_example("file-diff")
        self.assertGreaterEqual(
            sum(1 for n in doc["nodes"] if n["kind"] == "read_text"), 2
        )
        _, results = execute(doc, root=store.root)
        changes = results["compare"]["text"].splitlines()
        self.assertEqual(results["compare"]["count"], "4")
        self.assertIn("-The lamp turns once every eight seconds.", changes)
        self.assertIn("+The lamp turns once every six seconds.", changes)
        self.assertIn("-The keeper logs the weather every hour.", changes)
        self.assertIn(
            "+The keeper logs the weather and the passing ships.", changes
        )
        self.assertEqual(results["report"]["text"], results["compare"]["text"])

    def test_random_prompt_parts_draws_and_measures_offline(self):
        store = isolated(self)
        doc = open_example("random-prompt")
        # A fixed seed makes the draw reproducible inside the offline suite.
        node_by_id(doc, "draw")["seed"] = "seed-one"
        _, results = execute(doc, root=store.root)
        artists = {
            "Ivan Aivazovsky",
            "Zdislav Beksinski",
            "Gustave Doré",
            "Kay Nielsen",
            "Theodor Kittelsen",
            "Arthur Rackham",
        }
        drawn = results["draw"]["text"].splitlines()
        self.assertEqual(len(drawn), 3)  # Pick keeps three of the six tidy lines
        self.assertTrue(set(drawn) <= artists)
        preview = results["preview"]["text"]
        self.assertTrue(preview.startswith("Artists:\n"))
        self.assertTrue(preview.endswith("\nSubject: a lone lighthouse on a storm-lit cliff"))
        self.assertEqual(preview.splitlines()[1:4], drawn)
        report = results["measure"]["text"]
        for line in (
            "Words: 15",  # Artists: + three two-word names + Subject: + seven words
            "Lines: 5",
            "Sentences: 1",
            "Paragraphs: 1",
            "Reading time: under a minute",
        ):
            self.assertIn(line, report)

    def test_prompt_order_and_persistent_task(self):
        store = isolated(self)
        doc = open_example("prompt-builder")
        node_by_id(doc, "task")["text"] = "Writing instruction 901"
        node_by_id(doc, "memo")["text"] = "Keep this memo."
        output, results = execute(doc, root=store.root)
        value = results["output"]["text"]
        self.assertEqual(value.split("\n\n")[2], "WRITING TASK\nWriting instruction 901")
        self.assertTrue(value.startswith("ROLE & IDENTITY\n"))
        self.assertIn("PROJECT DEFINITIONS", value)
        self.assertTrue(value.endswith("PERSISTENT MEMO\nKeep this memo."))
        store.write(output)
        path = store.export(output, "plan")
        template = {**output, "id": "saved-preset"}
        store.write(template, preset=True)
        for file in (path, store.library[doc["id"]][2], store.library["saved-preset"][2]):
            self.assertIn("Writing instruction 901", file.read_text(encoding="utf8"))
            self.assertEqual(node_by_id(read_json(file), "memo")["text"], "Keep this memo.")
        self.assertEqual(store.library[doc["id"]][0], output)
        self.assertIn("Writing instruction 901", node_by_id(output, "output")["text"])

    def test_anima_expands_real_list_and_runs_in_xml_order(self):
        names = ROOT.joinpath("wildcards", "artist.txt").read_text(encoding="utf8").splitlines()
        self.assertEqual(len(names), 100)
        self.assertEqual(len(set(names)), 100)
        self.assertIn("huke", names)
        doc = open_example("anima-variations")
        reply = "".join(f"<scene{i}>Subject {i}</scene{i}>" for i in (3, 2, 4, 1))
        request = Mock(return_value={"reply": reply, "thinking": "not a prompt"})
        jobs = []

        def generate(node, args, _credentials, **_):
            data = generation_payload(node, args)
            self.assertEqual(data["models"], ["Anima-Turbo-v1.1"])
            self.assertNotIn("negative", args)
            self.assertNotIn("###", data["prompt"])
            self.assertEqual(data["params"]["width"], 1024)
            jobs.append(data["prompt"])
            return pixels(len(jobs))

        output, values = execute(doc, request=request, generate=generate)
        self.assertEqual(request.call_count, 1)
        sent = request.call_args.args[1]
        self.assertEqual(sent["user"], node_by_id(doc, "seed")["text"])
        self.assertIn("only subjects", sent["system"])
        self.assertEqual(len(jobs), 4)
        for i, job in enumerate(jobs, 1):
            artist, scene = job.split(", ", 1)
            self.assertIn(artist, ["@" + name for name in names])
            self.assertEqual(scene, f"Subject {i}")
            self.assertEqual(values[f"art{i}_view"]["image"], pixels(i))
        self.assertFalse(any(n.get("image") for n in output["nodes"]))

    def test_incomplete_and_repeated_batches_do_not_call_horde(self):
        generate = Mock()
        doc = open_example("anima-variations")
        prefix = "<scene1>oak</scene1><scene2>elm</scene2><scene3>ash</scene3>"
        for last in ("", " OAK ", "maple###bad", "fir</scene4><scene4>oak"):
            with self.subTest(last=last), self.assertRaises(WorkflowError):
                reply = prefix + "<scene4>" + last + "</scene4>"
                execute(doc, request=Mock(return_value={"reply": reply}), generate=generate)
        generate.assert_not_called()

    def test_vision_examples_block_missing_images_and_keep_input_order(self):
        for count, key in enumerate(("image-to-krea", "style-and-content"), 1):
            doc = open_example(key)
            request = Mock(return_value={"reply": "<prompt>Golden light &amp; pine trees</prompt>"})
            generate = Mock(return_value=pixels(15))
            for i in range(count):
                with self.assertRaises(WorkflowError):
                    execute(doc, request=request, generate=generate)
                request.assert_not_called()
                node_by_id(doc, f"ref{i + 1}")["image"] = pixels(i + 1)
            _, values = execute(doc, request=request, generate=generate)
            self.assertEqual(request.call_count, 1)
            completion = payload(*request.call_args.args[:2])
            parts = completion["messages"][0]["content"]
            self.assertEqual([p["type"] for p in parts], ["image_url"] * count + ["text"])
            for i, part in enumerate(parts[:-1]):
                self.assertEqual(decode(part["image_url"]["url"]).pixel(0, 0) & 0xFFFFFF, i + 1)
            self.assertEqual(generate.call_count, 1)
            parameters = generation_payload(*generate.call_args.args[:2])
            self.assertEqual(parameters["models"], ["Krea2-Turbo_fp8"])
            self.assertEqual(parameters["prompt"], "Golden light & pine trees")
            self.assertEqual(values["final_view"]["image"], pixels(15))

    def test_context_preview_matches_history_including_post_and_vision(self):
        doc = chat_test_inputs()
        append(doc, "image", "photo", image=pixels(9))
        connect(doc, "photo", "image", "model", "image")
        node_by_id(doc, "history").update(historyLimit=1, postMessage="post only")
        old = [turn("user", "old question"), turn("assistant", "old answer")]
        turns = old + [turn("user", "new detail")]
        request = Mock(return_value={"reply": "answer", "thinking": ""})
        execute(doc, request=request, chat_only=True, history=history(turns))
        messages = payload(*request.call_args.args[:2])["messages"]
        self.assertEqual(len(messages), 3)
        self.assertEqual(messages[1]["content"][0]["text"], "new detail")
        self.assertEqual(messages[1]["content"][1]["type"], "image_url")
        self.assertEqual(messages[-1], {"role": "user", "content": "post only"})
        view = context_text(doc, old, "new detail")
        self.assertNotIn("old question", view)
        self.assertIn("new detail", view)
        self.assertIn("post only", view)
        self.assertNotIn("base64", view)
        self.assertEqual(len(turns), 3)

    def test_invalid_new_flags_rejected(self):
        for key, field, value in (
            ("history", "historyLimit", True),
            ("history", "historyLimit", 5001),
            ("reply", "sessionOnly", True),
            ("model", "promptCheck", True),
            ("persona", "required", 1),
        ):
            doc = deepcopy(chat_test_inputs())
            node_by_id(doc, key)[field] = value
            with self.assertRaises(WorkflowError):
                validate(doc)
