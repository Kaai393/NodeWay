import json
import unittest
from io import BytesIO
from unittest.mock import Mock, patch

from PIL import Image, PngImagePlugin
from PyQt6.QtGui import QColor, QImage

from nodeway.engine import execute, payload
from nodeway.horde import ANONYMOUS, generate_image, generation_payload
from nodeway.images import data_url, decode, encode, image_bytes, png_chunks
from nodeway.metadata import read_metadata, strip_metadata, write_parameters
from nodeway.model import (
    VISION_PORTS,
    WorkflowError,
    blank,
    connect,
    make_node,
    validate,
)
from nodeway.storage import read_json
from tests.helpers import append, isolated


def sample(color=80):
    image = QImage(144, 98, QImage.Format.Format_ARGB32)
    image.fill(QColor(32, color, 78, 164))
    return encode(image)


def annotated(**fields):
    info = PngImagePlugin.PngInfo()
    for name, value in fields.items():
        info.add_text(name, value, zip=True)
    data = BytesIO()
    Image.new("RGBA", (16, 72), (30, 50, 98, 128)).save(data, format="PNG", pnginfo=info)
    return data_url(data.getvalue())


class Generation(unittest.TestCase):
    def test_moss_default_and_anonymous_opt_out(self):
        node = make_node("moss", 0, 0)
        inputs = {"text": "Coral sea", "negative": "clouds"}
        data = generation_payload(node, inputs)
        self.assertEqual(data["models"], ["MOSS-Image-SFT"])
        self.assertTrue(data["allow_downgrade"] and data["shared"] and data["slow_workers"])
        self.assertEqual(
            data["params"],
            {
                "steps": 25,
                "cfg_scale": 2.5,
                "width": 1024,
                "height": 1024,
                "n": 1,
                "sampler_name": "er_sde",
                "scheduler": "simple",
            },
        )
        img = sample()
        stop = Mock()
        stop.wait.return_value = False
        for enabled, key in [(False, ANONYMOUS), (True, "TEST-SECRET")]:
            node.update(writeMetadata=enabled, useAnonymous=not enabled)
            with patch(
                "nodeway.horde.exchange",
                side_effect=[
                    {"id": "testing"},
                    {"done": True},
                    {"generations": [{"img": img, "seed": "98175", "worker_name": "not-for-png"}]},
                ],
            ) as api:
                value = generate_image(node, inputs, {"Horde": "TEST-SECRET"}, cancel=stop)
            self.assertEqual(api.call_args_list[0].args[2]["apikey"], key)
            fields = read_metadata(value)
            if enabled:
                self.assertEqual(fields["prompt"], "Coral sea")
                self.assertEqual(fields["negative"], "clouds")
                self.assertIn(
                    "Seed: 98175, Size: 144x98, Model: MOSS-Image-SFT", fields["metadata"]
                )
                self.assertNotIn("TEST-SECRET", fields["metadata"])
                self.assertNotIn("not-for-png", fields["metadata"])
            else:
                self.assertEqual(img, value)
                self.assertEqual(fields["metadata"], "")

    def test_unicode_roundtrip_and_removal_without_pixel_change(self):
        store = isolated(self)
        graph = blank()
        append(graph, "text", "t", text="\u591c\nReflection")
        gen = append(graph, "moss", "request", writeMetadata=True)
        for kind in ("read_metadata", "strip_metadata", "display", "save_image"):
            append(graph, kind, kind)
        connect(graph, "t", "text", "request", "text")
        connect(graph, "request", "image", "read_metadata", "image")
        connect(graph, "request", "image", "strip_metadata", "image")
        connect(graph, "read_metadata", "prompt", "display", "text")
        connect(graph, "strip_metadata", "image", "save_image", "image")
        inputs = {"text": "\u591c\nReflection", "negative": "fog\nblur"}
        value = write_parameters(sample(), generation_payload(gen, inputs), {"seed": 123})
        graph, out = execute(graph, root=store.root, generate=Mock(return_value=value))
        store.write(graph)
        saved = read_json(store.library[graph["id"]][2])
        self.assertNotIn("image", saved["nodes"][1])
        self.assertEqual(out["display"]["text"], inputs["text"])
        self.assertEqual(out["read_metadata"]["negative"], "fog\nblur")
        clean = out["strip_metadata"]["image"]
        self.assertEqual(decode(clean), decode(value))
        self.assertFalse(any(read_metadata(clean).values()))
        target = store.root / "images" / out["save_image"]["filename"]
        chunks = [name for name, record in png_chunks(target.read_bytes())]
        self.assertTrue(set(chunks) <= {b"IHDR", b"IDAT", b"IEND", b"PLTE", b"tRNS"})
        self.assertIn("parameters", read_metadata(value)["metadata"])

    def test_comfy_api_and_ui_workflow_and_cycle(self):
        graph = {
            "4": {"inputs": {"positive": ["9", 0], "negative": ["12", 0]}},
            "9": {"inputs": {"text": ["5", 0]}},
            "5": {"inputs": {"value": "cloudscape"}},
            "12": {"inputs": {"text": "noise"}},
        }
        result = read_metadata(annotated(prompt=json.dumps(graph)))
        self.assertEqual((result["prompt"], result["negative"]), ("cloudscape", "noise"))
        graph["5"]["inputs"]["value"] = ["9", 0]
        result = read_metadata(annotated(prompt=json.dumps(graph)))
        self.assertEqual(result["prompt"], "")
        workflow = {
            "nodes": [
                {"id": 14, "inputs": [{"name": "positive", "link": 1}]},
                {"id": 16, "widgets_values": ["foggy morning"]},
            ],
            "links": [[1, 16, 0, 14, 4, "CONDITIONING"]],
        }
        self.assertEqual(
            read_metadata(annotated(workflow=json.dumps(workflow)))["prompt"], "foggy morning"
        )

    def test_exif_comment_and_invalid_images(self):
        data = BytesIO()
        exif = Image.Exif()
        exif[37510] = b"UNICODE\0" + "Rain\nNegative prompt: sun\nSteps: 25".encode("utf-16-be")
        Image.new("RGB", (48, 32), "#880012").save(data, format="JPEG", exif=exif)
        value = data_url(data.getvalue(), "jpeg")
        fields = read_metadata(value)
        self.assertEqual((fields["prompt"], fields["negative"]), ("Rain", "sun"))
        self.assertFalse(any(read_metadata(strip_metadata(value)).values()))
        for fn in (read_metadata, strip_metadata):
            with self.assertRaises(WorkflowError):
                fn(data_url(b"broken"))


class Vision(unittest.TestCase):
    def test_five_ordered_sanitized_images_and_prefill(self):
        graph = blank()
        model = append(graph, "llm", "request", imageCount=5, prefill="Start")
        for index in reversed(range(5)):
            port = VISION_PORTS[index]
            picture = write_parameters(
                sample(index), generation_payload(make_node("anima", 0, 0), {"text": "private"}), {}
            )
            append(graph, "image", port, image=picture)
            connect(graph, port, "image", "request", port)
        for first in (True, False):
            model["imagesFirst"] = first
            call = Mock(return_value={"reply": "ok", "thinking": ""})
            execute(graph, request=call)
            node, args, _ = call.call_args.args
            messages = payload(node, {**args, "user": "Describe"})["messages"]
            self.assertEqual(messages[-1], {"role": "assistant", "content": "Start"})
            parts = messages[-2]["content"]
            self.assertEqual(parts.pop(-1 if first else 0), {"type": "text", "text": "Describe"})
            self.assertEqual(len(parts), 5)
            for i, part in enumerate(parts):
                data = part["image_url"]["url"]
                self.assertEqual(decode(data).pixelColor(0, 0).green(), i)
                self.assertNotIn(b"parameters", image_bytes(data)[0])
            transcript = [{"role": "user", "content": "Describe"}]
            body = payload(node, {**args, "history": transcript})
            self.assertEqual(len(body["messages"]), 2)
            self.assertEqual(transcript[0]["content"], "Describe")

    def test_vision_attaches_to_user_before_post_history(self):
        graph = blank()
        append(graph, "history", "h", postMessage="After the question", postRole="user")
        append(graph, "llm", "m", imagesFirst=True)
        append(graph, "image", "i", image=sample())
        connect(graph, "h", "history", "m", "history")
        connect(graph, "i", "image", "m", "image")
        call = Mock(return_value={"reply": "ok", "thinking": ""})
        transcript = [{"role": "user", "content": "Question"}]
        execute(graph, history=transcript, request=call)
        node, args, _ = call.call_args.args
        parts = payload(node, args)["messages"]
        self.assertEqual(parts[0]["content"][1], {"type": "text", "text": "Question"})
        self.assertEqual(parts[1]["content"], "After the question")
        self.assertEqual(len(transcript), 1)

    def test_socket_limits_and_legacy_port(self):
        graph = blank()
        model = append(graph, "llm", "m")
        del model["imageCount"], model["imagesFirst"]
        append(graph, "image", "i")
        connect(graph, "i", "image", "m", "image")
        validate(graph)
        for count in (0, True, 6, 2.5):
            with self.assertRaises(WorkflowError):
                model["imageCount"] = count
                validate(graph)
        model["imageCount"] = 5
        with self.assertRaises(WorkflowError):
            connect(graph, "i", "image", "m", "image6")
        connect(graph, "i", "image", "m", "image5")
        model["imageCount"] = 4
        with self.assertRaises(WorkflowError):
            validate(graph)
