"""Keep editable turns and alternate replies out of workflows and API messages."""

from __future__ import annotations

from .model import WorkflowError


def turn(role, text):
    return {"role": role, "variants": [text], "index": 0}


def validate_turns(turns):
    if not isinstance(turns, list):
        raise WorkflowError("Invalid chat history.")
    for msg in turns:
        if (
            not isinstance(msg, dict)
            or set(msg) != {"role", "variants", "index"}
            or msg["role"] not in ("assistant", "user")
            or not isinstance(msg["variants"], list)
            or type(msg["index"]) is not int
            or not 0 <= msg["index"] < len(msg["variants"])
            or not all(
                isinstance(s, str) and s.strip() and len(s) <= 2_000_000 for s in msg["variants"]
            )
        ):
            raise WorkflowError("Invalid chat turn or message length.")
    return turns


def history(turns, retry=None):
    """Retry only sees the prefix before the answer being replaced."""
    return [{"role": m["role"], "content": m["variants"][m["index"]]} for m in turns[:retry]]


def history_window(messages, node):
    """A turn starts with a user message. Never split it from its replies."""
    limit = node.get("historyLimit", 0)
    if limit:
        remaining = limit
        for i in range(len(messages) - 1, -1, -1):
            if messages[i]["role"] == "user":
                remaining -= 1
                if not remaining:
                    return messages[i:]
    return list(messages)


def with_response(turns, text, retry=None):
    if not text.strip():
        raise WorkflowError("The chat response is empty.")
    if retry is None:
        return [*turns, turn("assistant", text)]
    msg = turns[retry]
    if msg["role"] != "assistant":
        raise WorkflowError("Only an assistant response can have alternate replies.")
    variants = [*msg["variants"], text]
    return [
        *turns[:retry],
        {**msg, "variants": variants, "index": len(variants) - 1},
        *turns[retry + 1 :],
    ]


def chat_branch(doc):
    """Send runs only the reply's dependencies, not unrelated paid branches."""
    targets = [n["id"] for n in doc["nodes"] if n["kind"] == "return"]
    if len(targets) != 1 or not any(link["to"] in targets for link in doc["links"]):
        raise WorkflowError("Connect exactly one Return Chat Response node to use Chat.")
    parents = {}
    for link in doc["links"]:
        parents.setdefault(link["to"], []).append(link["from"])
    needed = set()
    while targets:
        current = targets.pop()
        if current not in needed:
            needed.add(current)
            targets.extend(parents.get(current, []))
    return [n for n in doc["nodes"] if n["id"] in needed]


CHAT_SOURCES = ("history", "chat_input")


def send_branch(doc):
    """A chat send must actually deliver the message. Editor Run can return static text."""
    branch = chat_branch(doc)
    if not any(node["kind"] in CHAT_SOURCES for node in branch):
        raise WorkflowError("Connect Chat History or Chat Input on the return path before sending.")
    return branch


def latest_input(messages):
    """A retry receives the same prefix as the structured History port."""
    return next((m["content"] for m in reversed(messages or ()) if m["role"] == "user"), "")
