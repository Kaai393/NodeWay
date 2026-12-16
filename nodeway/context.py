"""Read-only inspection of chat sources. Never evaluate a graph to make a preview."""

from PyQt6.QtCore import QSize, Qt, QTimer
from PyQt6.QtGui import QIcon, QPixmap
from PyQt6.QtWidgets import QHBoxLayout, QPlainTextEdit, QVBoxLayout, QWidget

from .conversation import chat_branch, history, history_window, latest_input
from .images import decode
from .model import (
    HORDE_MODELS,
    LLM_KINDS,
    VISION_PORTS,
    WorkflowError,
    incoming,
    node_by_id,
    order,
    wired_images,
)
from .visuals import ACCENT, button, label


def context_text(doc, turns, draft):
    """Explain the current source values, not an invented estimate of model output."""
    ids = {n["id"] for n in chat_branch(doc)}
    branch = [n for n in order(doc) if n["id"] in ids]
    messages = history(turns)
    if draft.strip():
        messages.append({"role": "user", "content": draft})
    requests = sum(n["kind"] in (*LLM_KINDS, *HORDE_MODELS) for n in branch)
    header = f"{len(branch)} nodes   ·   {requests} API calls   ·   "
    header += "Draft included (not sent)" if draft.strip() else "Selected messages"
    sections = [header, " → ".join(n["label"] for n in branch)]
    for node in branch:
        kind = node["kind"]
        if kind == "history":
            selected = history_window(messages, node)
            text = [f"{node['label']}   ·   {len(selected)} of {len(messages)} messages"]
            for m in selected:
                who = "You" if m["role"] == "user" else "Assistant"
                text.append(f"{who}: {m['content']}")
            if wire := incoming(doc, node, "post"):
                text.append("Post from node: " + node_by_id(doc, wire["from"])["label"])
            elif node.get("postMessage", "").strip():
                text.append(f"Post ({node.get('postRole', 'user')}): {node['postMessage']}")
            sections.append("\n\n".join(text))
        elif kind == "chat_input":
            sections.append(
                f"{node['label']}   ·   Latest user text only\n{latest_input(messages)}"
            )
        elif kind in LLM_KINDS:
            details = [f"{node['label']}   ·   {node['model'] or 'No model selected'}"]
            for link in doc["links"]:
                if link["to"] != node["id"]:
                    continue
                parent = node_by_id(doc, link["from"])
                socket = link["input"]
                details.append(f"{socket} ← {parent['label']} / {link['port']}")
                if (
                    socket == "system"
                    and parent["kind"] == "text"
                    and not parent.get("dynamicPrompts")
                ):
                    details.append(parent.get("text", ""))
                if (
                    socket == "user"
                    and parent["kind"] == "chat_input"
                    and incoming(doc, node, "history")
                ):
                    details.append(
                        "Check the two text paths: the newest message may be sent twice."
                    )
            sections.append("\n".join(details))
        if sum(map(len, sections)) > 160_000:
            break
    body = "\n\n──────────────────\n\n".join(sections)
    if len(body) > 160_000:
        body = body[:160_000] + "\n[Preview shortened. The node still uses the full selection.]"
    return (
        body
        + "\n\nThis is a preview of the chat sources. Dynamic text, images and processing nodes are evaluated only on Run or Send."
    )


class ContextInspector(QWidget):
    def __init__(self, chat):
        super().__init__()
        self.chat = chat
        self.key = None
        body = QVBoxLayout(self)
        body.setContentsMargins(0, 0, 0, 0)
        top = QHBoxLayout()
        top.addWidget(label("Chat sources", name="title"))
        top.addStretch()
        self.configure = button("History settings", "tune", self.settings)
        top.addWidget(self.configure)
        top.addWidget(button(symbol="close", callback=chat.context.click, tip="Back to messages"))
        body.addLayout(top)
        self.content = QPlainTextEdit()
        self.content.setReadOnly(True)
        self.content.setAccessibleName("Chat source preview")
        body.addWidget(self.content, 1)
        self.debounce = QTimer(self)
        self.debounce.setSingleShot(True)
        self.debounce.setInterval(170)
        self.debounce.timeout.connect(self.refresh)
        self.hide()

    def settings(self):
        if self.key:
            self.chat.app.post_options(self.key)
            self.chat.rebuild(False)

    def refresh(self):
        if not self.chat.context.isChecked():
            return
        doc = self.chat.app.doc
        try:
            branch = chat_branch(doc)
            sources = [n["id"] for n in branch if n["kind"] == "history"]
            model = node_by_id(doc, self.chat.model_id)
            link = incoming(doc, model, "history") if model else None
            self.key = link["from"] if link else (sources[0] if len(sources) == 1 else None)
            self.configure.setVisible(bool(self.key))
            text = context_text(doc, self.chat.turns, self.chat.field.toPlainText())
        except WorkflowError as exc:
            self.configure.hide()
            text = str(exc)
        scroll = self.content.verticalScrollBar()
        y = scroll.value()
        self.content.setPlainText(text)
        scroll.setValue(y)


class AttachmentStrip(QWidget):
    """The selected request's vision sockets, not a private attachment store."""

    def __init__(self, chat):
        super().__init__()
        self.chat = chat
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(0, 0, 0, 0)
        self.row.setSpacing(4)
        self.signature = None
        self.hide()

    def refresh(self, model):
        doc = self.chat.app.doc
        links = wired_images(doc, model) if model else {}
        sources = [(port, node_by_id(doc, edge["from"])) for port, edge in links.items()]
        signature = (
            self.chat.model_id,
            [(port, n["id"], n["label"], id(n.get("image"))) for port, n in sources],
        )
        if signature == self.signature:
            return
        self.signature = signature
        while self.row.count():
            old = self.row.takeAt(0).widget()
            if old:
                old.hide()
                old.deleteLater()
        self.setVisible(bool(sources))
        for port, node in sources:
            index = VISION_PORTS.index(port) + 1
            key = node["id"]
            show = button(
                str(index),
                "image",
                lambda k=key: self.chat.reveal(k),
                f"{node['label']} · Show source in Editor",
                color=ACCENT,
            )
            show.setFixedSize(54, 36)
            show.setStyleSheet("padding:1px 2px;")
            if node["kind"] == "image" and node.get("image"):
                try:
                    thumb = decode(node["image"]).scaled(
                        28,
                        28,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                    show.setIcon(QIcon(QPixmap.fromImage(thumb)))
                    show.setIconSize(QSize(28, 28))
                except WorkflowError:
                    show.setToolTip("Invalid picture · Check the source in Editor")
            self.row.addWidget(show)
            remove = button(
                symbol="close",
                callback=lambda p=port: self.disconnect_source(p),
                tip=f"Disconnect image {index} for all threads",
                flat=True,
            )
            remove.setFixedWidth(23)
            self.row.addWidget(remove)
        self.row.addStretch()

    def disconnect_source(self, port):
        self.chat.app.disconnect(self.chat.model_id, False, port)
        self.chat.rebuild(False)
        self.chat.field.setFocus()
