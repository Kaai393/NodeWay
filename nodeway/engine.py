"""Single-pass workflow execution and optional remote chat-completion transport."""

from __future__ import annotations

import copy
import logging
import re
from xml.dom import minidom
from xml.parsers.expat import ExpatError

from .conversation import chat_branch
from .horde import generate_image
from .images import decode, input_value, save_images
from .model import (
    HORDE_MODELS,
    IMAGE_KINDS,
    IMAGE_VIEWS,
    WorkflowError,
    clean_tags,
    order,
    validate,
)
from .prompts import expand
from .remote import api_base, authorization, exchange
from .storage import ROOT
from .tavern import read_outputs, vision_pixels, write_card

log = logging.getLogger(__name__)
LIMIT = 2_000_000


def parse_xml(text: str, tags: list[str], first_level: bool) -> dict[str, str]:
    """Parse a fragment, including multiple roots. Never accept a DTD or entity declaration."""
    if re.search(r"<!\s*(?:DOCTYPE|ENTITY)\b", text, flags=re.IGNORECASE):
        raise WorkflowError("XML document types and custom entities are disabled.")
    fragment = re.sub(r"^\s*<\?xml\b[^?]*\?>", "", text, count=1)
    try:
        document = minidom.parseString("<nw-root>" + fragment + "</nw-root>")
    except (ExpatError, RecursionError, ValueError) as exc:
        raise WorkflowError(
            "Malformed XML. Check that tags match and special characters are escaped."
        ) from exc
    found = {tag: [] for tag in tags}
    total = 0
    stack = [(document.documentElement, 0)]
    while stack:
        element, depth = stack.pop()
        if depth > 100:
            raise WorkflowError("XML is nested too deeply.")
        stack.extend(
            (c, depth + 1) for c in reversed(element.childNodes) if c.nodeType == c.ELEMENT_NODE
        )
        if depth == 0 or (first_level and depth != 1):
            continue
        parts, todo = [], [element]
        while todo:
            child = todo.pop()
            if child.nodeType in (child.TEXT_NODE, child.CDATA_SECTION_NODE):
                total += len(child.data)
                if total > LIMIT:
                    raise WorkflowError("XML result exceeds the text limit.")
                parts.append(child.data)
            else:
                todo.extend(reversed(child.childNodes))
        found.setdefault(element.tagName, []).append("".join(parts))
        if len(found) > 200:
            raise WorkflowError("Too many XML outputs. Try first-level tags only.")
    document.unlink()
    clean_tags(",".join(found))
    return {key: "\n".join(items) for key, items in found.items()}


def payload(node: dict, inputs: dict) -> dict:
    messages = []
    if inputs.get("system"):
        messages.append({"role": "system", "content": inputs["system"]})
    messages.extend(inputs.get("history", []))
    prompt, image = inputs.get("user", ""), inputs.get("image", "")
    if prompt or image:
        content = prompt
        if image:
            content = [{"type": "text", "text": prompt}] if prompt else []
            content.append({"type": "image_url", "image_url": {"url": image}})
        messages.append({"role": "user", "content": content})
    if not messages:
        raise WorkflowError("Connect a message, chat history or an image.")
    if not node["model"].strip():
        raise WorkflowError("Set the model in request settings.")
    data = {"model": node["model"].strip(), "messages": messages, "stream": False}
    if "maxTokens" in node:
        data["max_completion_tokens" if node.get("completionTokens") else "max_tokens"] = node[
            "maxTokens"
        ]
    if "temperature" in node:
        data["temperature"] = node["temperature"]
    if "topP" in node:
        data["top_p"] = node["topP"]
    if node.get("jsonMode"):
        data["response_format"] = {"type": "json_object"}
    if node.get("effort"):
        data["reasoning_effort"] = node["effort"]
    return data


def completion(node: dict, inputs: dict, credentials: dict) -> dict:
    data = payload(node, inputs)
    endpoint = api_base(credentials) + "/chat/completions"
    log.info("Requesting chat completion")
    response = exchange(endpoint, "Chat completion", authorization(credentials), data)
    try:
        msg = response["choices"][0]["message"]
        reply = msg.get("content") or ""
        thinking = msg.get("reasoning_content") or msg.get("reasoning") or ""
        if not all(isinstance(s, str) for s in (reply, thinking)) or not (reply or thinking):
            raise WorkflowError("The API returned no readable completion.")
        log.info("Chat completion received")
        return {"reply": reply, "thinking": thinking}
    except (TypeError, KeyError, IndexError, AttributeError):
        raise WorkflowError("Unexpected chat completion format. Check your endpoint.") from None


def execute(
    doc: dict,
    credentials=None,
    report=lambda node: None,
    request=completion,
    *,
    root=ROOT,
    history=None,
    chat_only=False,
    generate=generate_image,
    cancel=None,
    progress=lambda message: None,
) -> tuple[dict, dict]:
    """Return an updated copy plus per-port results. No partial edits on failure."""
    graph = validate(copy.deepcopy(doc))
    needed = {n["id"] for n in chat_branch(graph)} if chat_only else None
    if sum(n["kind"] == "return" for n in graph["nodes"]) > 1:
        raise WorkflowError("Use only one Return Chat Response node per workflow.")
    results = {}
    pending_images = {}
    links = {}
    for link in graph["links"]:
        links.setdefault(link["to"], []).append(link)
    budget = 0
    for node in order(graph):
        key, kind = node["id"], node["kind"]
        if needed is not None and key not in needed:
            continue
        if cancel and cancel.is_set():
            raise WorkflowError("Run cancelled.")
        report(node)
        args = {link["input"]: results[link["from"]][link["port"]] for link in links.get(key, [])}
        try:
            if kind == "text":
                template = node.get("text", "")
                out = {"text": expand(template, root) if node.get("dynamicPrompts") else template}
            elif kind == "size":
                out = {"width": node["width"], "height": node["height"]}
            elif kind in HORDE_MODELS:
                node["image"] = generate(
                    node, args, credentials or {}, cancel=cancel, progress=progress
                )
                out = {"image": node["image"]}
            elif kind in ("image", "generate"):
                out = {"image": node.get("image", "")}
                if kind == "image":
                    out = {"image": input_value(node), "caption": node.get("text", "")}
            elif kind == "read_st_card":
                out = read_outputs(node, args)
            elif kind == "write_st_card":
                image = write_card(node, args)
                pending_images[key] = image
                out = {"image": image}
            elif kind in IMAGE_VIEWS:
                value = args.get("image")
                if not value:
                    raise WorkflowError("Connect a nonempty image output.")
                if kind == "save_image":
                    pending_images[key] = value
                else:
                    decode(value)  # Validate the preview without writing it to disk.
                out = {"image": value}
            elif kind == "combine":
                pieces = []
                size = 0
                for row in node["entries"]:
                    if row["id"] in args:
                        part = row["prefix"] + args[row["id"]] + row["postfix"]
                        size += len(part)
                        if size > LIMIT:
                            raise WorkflowError("Combined text exceeds the text limit.")
                        pieces.append(part)
                out = {"text": node.get("separator", "\n\n").join(pieces)}
            elif kind == "xml":
                out = parse_xml(args.get("text", ""), node["tags"], node.get("firstLevel", False))
                node["tags"] = list(out)
            elif kind == "llm":
                if args.get("image"):
                    args["image"] = vision_pixels(args["image"])
                out = request(node, args, credentials or {})
            elif kind == "history":
                messages = list(history or [])
                post = args.get("post", node.get("postMessage", ""))
                if post.strip():
                    messages.append({"role": node.get("postRole", "user"), "content": post})
                out = {"history": messages}
            elif kind == "return":
                if not args.get("text", "").strip():
                    raise WorkflowError("Connect a nonempty reply to return to Chat.")
                out = {"text": args["text"]}
            else:
                node["text"] = args.get("text", "")
                out = {"text": node["text"]}
            if any(
                isinstance(v, str) and len(v) > LIMIT
                for port, v in out.items()
                if kind not in IMAGE_KINDS or port != "image"
            ):
                raise WorkflowError("Text exceeds two million characters.")
            if kind == "history":
                budget += sum(len(msg["content"]) for msg in messages)
            else:
                budget += sum(len(v) for v in out.values() if isinstance(v, str))
            if budget > 64_000_000:
                raise WorkflowError("Workflow output is too large.")
            results[key] = out
        except WorkflowError as exc:
            raise WorkflowError(f"{node['label']}: {exc}") from None
    if cancel and cancel.is_set():
        raise WorkflowError("Run cancelled.")
    validate(graph)
    if pending_images:
        try:
            cards = {n["id"] for n in graph["nodes"] if n["kind"] == "write_st_card"}
            saved = save_images(root, pending_images, cards=cards)
        except OSError:
            raise WorkflowError(
                "Cannot write to images/. Check permissions and free space."
            ) from None
        for key, name in saved.items():
            results[key]["filename"] = name
        log.info("Saved %d image(s) to images/", len(saved))
    return graph, results
