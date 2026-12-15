"""Portable JSON format, graph validation and editing primitives (no Qt)."""

from __future__ import annotations

import math
import re
from collections import deque
from uuid import uuid4

TITLES = {
    "text": "Text Input",
    "image": "Image Input",
    "combine": "Combine",
    "llm": "LLM Request",
    "xml": "XML Parser",
    "generate": "Image Generation",
    "display": "Text Display",
}
PROVIDERS = {
    "OpenAI": ("https://api.openai.com/v1/chat/completions", "gpt-4o-mini", "OPENAI_API_KEY"),
    "OpenRouter": (
        "https://openrouter.ai/api/v1/chat/completions",
        "openai/gpt-4o-mini",
        "OPENROUTER_API_KEY",
    ),
    "DeepSeek": ("https://api.deepseek.com/chat/completions", "deepseek-flash", "DEEPSEEK_API_KEY"),
    "Custom": ("", "", "NODEWAY_API_KEY"),
}
SEPARATORS = {"Blank line": "\n\n", "New line": "\n", "Space": " ", "Comma": ", ", "None": ""}
MAX_BYTES = 16 * 1024 * 1024
ID = re.compile(r"[a-zA-Z0-9_-]{1,80}")


class WorkflowError(ValueError):
    """An error whose message is suitable for a user and safe to log."""


def uid() -> str:
    return uuid4().hex


def blank(name="Untitled Workflow") -> dict:
    return dict(version=1, id=uid(), name=name, nodes=[], links=[])


def entry() -> dict:
    return dict(id=uid(), prefix="", postfix="")


def make_node(kind: str, x: int, y: int) -> dict:
    node = dict(
        id=uid(),
        kind=kind,
        label=TITLES[kind],
        x=x,
        y=y,
        lite=kind in ("text", "display", "image", "generate"),
    )
    if kind == "combine":
        node.update(entries=[entry(), entry()], separator="\n\n")
    elif kind == "llm":
        node.update(provider="OpenAI", model=PROVIDERS["OpenAI"][1], maxTokens=1024)
    elif kind == "xml":
        node.update(tags=[], firstLevel=False)
    return node


def node_by_id(doc: dict, key: str) -> dict | None:
    return next((n for n in doc["nodes"] if n["id"] == key), None)


def incoming(doc: dict, node: dict, name: str) -> dict | None:
    return next(
        (link for link in doc["links"] if link["to"] == node["id"] and link["input"] == name), None
    )


def ports(node: dict, output: bool) -> list[str]:
    k = node["kind"]
    if output:
        if k == "xml":
            return node["tags"]
        if k == "llm":
            return ["reply", "thinking"]
        if k in ("image", "generate"):
            return ["image"]
        return [] if k == "display" else ["text"]
    if k == "combine":
        return [row["id"] for row in node["entries"]]
    if k == "llm":
        return ["system", "user", "image"]
    return [] if k in ("text", "image") else ["text"]


def order(doc: dict) -> list[dict]:
    """Kahn's algorithm: evaluate each node exactly once, including on fan-out."""
    index = {n["id"]: n for n in doc["nodes"]}
    if len(index) != len(doc["nodes"]):
        raise WorkflowError("Duplicate node ID.")
    waiting = {key: 0 for key in index}
    children = {key: [] for key in index}
    used = set()
    for link in doc["links"]:
        a, b, p, q = (link[key] for key in ("from", "to", "port", "input"))
        if (
            a not in index
            or b not in index
            or p not in ports(index[a], True)
            or q not in ports(index[b], False)
        ):
            raise WorkflowError("This connection has a missing node or port.")
        if (index[a]["kind"] in ("image", "generate")) != (index[b]["kind"] == "llm" and q == "image"):
            raise WorkflowError("Connect image outputs to a vision input and text to a text input.")
        if (b, q) in used:
            raise WorkflowError("An input can have only one source.")
        used.add((b, q))
        children[a].append(b)
        waiting[b] += 1
    queue = deque(k for k in index if not waiting[k])
    ordered = []
    while queue:
        key = queue.popleft()
        ordered.append(index[key])
        for other in children[key]:
            waiting[other] -= 1
            if waiting[other] == 0:
                queue.append(other)
    if len(ordered) != len(index):
        raise WorkflowError("Loops are not allowed. Connect nodes in one direction.")
    return ordered


def connect(doc: dict, source: str, port: str, target: str, name: str):
    links = [link for link in doc["links"] if (link["to"], link["input"]) != (target, name)]
    links.append({"from": source, "port": port, "to": target, "input": name})
    order({**doc, "links": links})
    doc["links"] = links


def clean_tags(raw: str) -> list[str]:
    tags = []
    for item in re.split("[,;\\s]+", raw):
        tag = item.strip("<>/")
        if not tag or tag in tags:
            continue
        if len(tag) > 100 or not re.fullmatch(r"[^\W\d][\w.:-]*", tag):
            raise WorkflowError("Use tag names, for example title, summary, body.")
        tags.append(tag)
    if len(tags) > 200:
        raise WorkflowError("At most 200 different tag names are supported.")
    return tags


def validate(doc: dict) -> dict:
    """Reject malformed files, including fields that might contain API keys."""

    def check(ok):
        if not ok:
            raise WorkflowError("Invalid NodeWay workflow. Check the file format and field limits.")

    def string(value, length, required=False):
        check(isinstance(value, str) and len(value) <= length and "\0" not in value)
        if required:
            check(value.strip())

    try:
        check(set(doc) == {"version", "name", "id", "nodes", "links"} and doc["version"] == 1)
        check(ID.fullmatch(doc["id"]))
        string(doc["name"], 80, True)
        check(isinstance(doc["nodes"], list) and len(doc["nodes"]) <= 300)
        check(isinstance(doc["links"], list) and len(doc["links"]) <= 3000)
        for n in doc["nodes"]:
            check(
                not (
                    set(n)
                    - {
                        "id",
                        "kind",
                        "label",
                        "x",
                        "y",
                        "lite",
                        "collapsed",
                        "text",
                        "image",
                        "separator",
                        "entries",
                        "tags",
                        "firstLevel",
                        "provider",
                        "model",
                        "temperature",
                        "topP",
                        "maxTokens",
                        "jsonMode",
                        "effort",
                    }
                )
            )
            check(ID.fullmatch(n["id"]) and n["kind"] in TITLES)
            for key in ("x", "y"):
                check(math.isfinite(n[key]) and abs(n[key]) <= 100000)
            string(n["label"], 80, True)
            check(type(n["lite"]) is bool)
            for key in ("collapsed", "firstLevel", "jsonMode"):
                check(type(n.get(key, False)) is bool)
            string(n.get("text", ""), 2_000_000)
            string(n.get("separator", ""), 10000)
            if n.get("image"):
                string(n["image"], 12_000_000)
                header, content = n["image"].split(",", 1)
                check(
                    header
                    in (
                        "data:image/png;base64",
                        "data:image/jpeg;base64",
                        "data:image/webp;base64",
                        "data:image/gif;base64",
                    )
                )
                check(re.fullmatch(r"[A-Za-z0-9+/]+={0,2}", content))
            if n["kind"] == "combine":
                check(isinstance(n["entries"], list) and 1 <= len(n["entries"]) <= 500)
                check(len(set(ports(n, False))) == len(n["entries"]))
                for row in n["entries"]:
                    check(set(row) == {"id", "prefix", "postfix"} and ID.fullmatch(row["id"]))
                    string(row["prefix"], 10000)
                    string(row["postfix"], 10000)
            if n["kind"] == "xml":
                check(isinstance(n["tags"], list) and n["tags"] == clean_tags(",".join(n["tags"])))
            if n["kind"] == "llm":
                check(n["provider"] in PROVIDERS)
                string(n["model"], 200)
                check(0 <= n.get("temperature", 1) <= 2 and 0 <= n.get("topP", 1) <= 1)
                check(isinstance(n.get("maxTokens", 1), int) and 1 <= n.get("maxTokens", 1) <= 1000000)
                check(n.get("effort", "") in ("", "none", "low", "medium", "high"))
        for link in doc["links"]:
            check(
                set(link) == {"from", "to", "port", "input"}
                and all(isinstance(v, str) for v in link.values())
            )
        order(doc)
        return doc
    except (KeyError, TypeError, AttributeError, IndexError, OverflowError) as exc:
        raise WorkflowError("Invalid NodeWay workflow data.") from exc
