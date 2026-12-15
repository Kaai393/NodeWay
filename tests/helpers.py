"""Small, synthetic test inputs; nothing loaded by the application."""

import tempfile
from pathlib import Path

from nodeway.model import blank, connect, make_node
from nodeway.storage import ROOT, Store


def isolated(test):
    folder = tempfile.TemporaryDirectory(dir=ROOT, prefix=".test-")
    test.addCleanup(folder.cleanup)
    store = Store(Path(folder.name))
    store.load()
    return store


def append(doc, kind, key, x=0, y=0, **fields):
    node = {**make_node(kind, x, y), "id": key, **fields}
    doc["nodes"].append(node)
    return node


def join_test_inputs():
    doc = blank()
    append(doc, "text", "left", text="A")
    append(doc, "text", "right", 0, 300, text="B")
    join = append(doc, "combine", "join", 395, 105)
    join["entries"][0]["id"], join["entries"][1]["id"] = "a", "b"
    append(doc, "display", "out", 755, 85)
    connect(doc, "left", "text", "join", "a")
    connect(doc, "right", "text", "join", "b")
    connect(doc, "join", "text", "out", "text")
    return doc


def chat_test_inputs():
    doc = {**blank(), "id": "chat"}
    append(doc, "text", "persona", text="system")
    append(doc, "history", "history", 0, 300)
    append(doc, "llm", "model", 380, 120)
    append(doc, "return", "reply", 770, 260)
    connect(doc, "persona", "text", "model", "system")
    connect(doc, "history", "history", "model", "history")
    connect(doc, "model", "reply", "reply", "text")
    return doc


def request_test_inputs():
    doc = blank()
    append(doc, "text", "scene", text="test")
    append(doc, "anima", "art", 400, 0)
    connect(doc, "scene", "text", "art", "text")
    return doc
