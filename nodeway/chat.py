"""Workflow-local chat, explicit branch setup and non-destructive reply variants."""

from __future__ import annotations

import logging
from copy import deepcopy

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QCursor, QFontMetrics
from PyQt6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .chat_actions import ChatActions
from .conversation import chat_branch, history, turn, with_response
from .dialogs import Form, edit_message, request_settings
from .model import (
    WorkflowError,
    connect,
    incoming,
    make_node,
    node_by_id,
    validate,
    wired_images,
)
from .visuals import ACCENT, COLORS, button, icon, label, pixmap

log = logging.getLogger(__name__)


class Composer(QPlainTextEdit):
    submitted = pyqtSignal()
    pasted = pyqtSignal()

    def insertFromMimeData(self, source):
        if source.hasImage() or source.hasFormat("image/png"):
            self.pasted.emit()
        else:
            super().insertFromMimeData(source)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not event.modifiers():
            self.submitted.emit()
        else:
            super().keyPressEvent(event)


class Chat(QWidget, ChatActions):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.busy = False
        self.thread_id = "main"
        self.thread_name = "Conversation"
        self.draft_key = None
        self.drafts = {}
        self.models = []
        self.setObjectName("lite")
        body = QVBoxLayout(self)
        body.setContentsMargins(24, 16, 24, 20)
        body.setSpacing(12)
        top = QHBoxLayout()
        self.title = button(
            "Conversation", "down", self.thread_menu, tip="Conversations and export", flat=True
        )
        self.title.setStyleSheet("font-size:15px; font-weight:600;")
        top.addWidget(self.title)
        top.addWidget(button(symbol="plus", callback=self.new_thread, tip="New conversation"))
        self.total = label(name="muted")
        top.addWidget(self.total)
        top.addStretch()
        self.model = button("Model", "tune", self.edit_model)
        top.addWidget(self.model)
        top.addWidget(button(symbol="search", callback=self.find, tip="Find messages (Ctrl+F)"))
        self.copy_all = button(symbol="copy", callback=self.transcript, tip="Copy conversation")
        top.addWidget(self.copy_all)
        self.clear = button("Clear chat", "delete", self.clear_chat, tip="Clear chat")
        top.addWidget(self.clear)
        body.addLayout(top)
        self.search = QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText("Filter messages by text…")
        self.search.textChanged.connect(self.filter)
        self.search.hide()
        body.addWidget(self.search)
        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.restore_scroll = QTimer(self)
        self.restore_scroll.setSingleShot(True)
        self.restore_scroll.timeout.connect(self.scroll_to_position)
        body.addWidget(self.area, 1)
        self.info = label(name="hint")
        self.info.setWordWrap(True)
        body.addWidget(self.info)
        compose = QHBoxLayout()
        context = QVBoxLayout()
        self.instructions = button(
            symbol="text", callback=self.edit_system, tip="Edit the connected System input"
        )
        self.attach = button(
            symbol="attach", callback=self.image_menu, tip="Attach an image to the workflow"
        )
        context.addWidget(self.instructions)
        context.addWidget(self.attach)
        compose.addLayout(context)
        self.field = Composer()
        self.field.setFixedHeight(86)
        self.field.setPlaceholderText(
            "Write a message…   Enter to send, Shift+Enter for a new line"
        )
        self.field.submitted.connect(self.send)
        self.field.pasted.connect(lambda: self.attach_image(True))
        self.field.textChanged.connect(self.check_draft)
        compose.addWidget(self.field, 1)
        self.submit = button("Send", "send", self.submit_or_cancel, color="#26180e")
        self.submit.setObjectName("run")
        self.submit.setMinimumHeight(42)
        compose.addWidget(self.submit)
        body.addLayout(compose)
        self.panels = []
        self.ready = False
        self.model_id = None
        self.load()

    def compact_header(self):
        narrow = self.width() < 730
        self.layout().setContentsMargins(*((10, 8, 10, 10) if narrow else (24, 16, 24, 20)))
        self.layout().setSpacing(7 if narrow else 12)
        self.field.setFixedHeight(70 if narrow else 86)
        title = QFontMetrics(self.title.font()).elidedText(
            self.thread_name, Qt.TextElideMode.ElideRight, 112 if narrow else 206
        )
        self.title.setText("  " + title)
        self.title.setToolTip(self.thread_name + " / Conversations and export")
        self.total.setVisible(not narrow)
        self.clear.setText("" if narrow else "  Clear chat")
        self.clear.setFixedWidth(40 if narrow else 122)
        if self.model_id:
            node = node_by_id(self.app.doc, self.model_id)
            if node:
                name = node["model"] or "Choose model"
                size = 98 if narrow else 165
                self.model.setText(
                    "  "
                    + QFontMetrics(self.font()).elidedText(name, Qt.TextElideMode.ElideRight, size)
                )
                self.model.setToolTip("Request settings · " + name)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.compact_header()

    def load(self):
        if self.draft_key:
            draft = self.field.toPlainText()
            if draft:
                self.drafts[self.draft_key] = draft
            else:
                self.drafts.pop(self.draft_key, None)
        self.field.clear()
        self.panels = []
        self.search.clear()
        self.search.hide()
        self.approved = False
        self.read_error = False
        self.turns = []
        self.thread_id = "main"
        self.thread_name = "Conversation"
        key = self.app.doc["id"]
        try:
            book = self.app.store.conversations(key)
            self.thread_id = book["active"]
            active = book["threads"][self.thread_id]
            self.thread_name, self.turns = active["name"], active["turns"]
        except (OSError, ValueError, TypeError, RecursionError):
            log.exception("Could not open transcript")
            self.read_error = True
        self.draft_key = (key, self.thread_id)
        self.field.setPlainText(self.drafts.get(self.draft_key, ""))
        self.busy = self.app.queue.chat_busy(key, self.thread_id)

    def commit(self, turns, bottom=False):
        try:
            if self.read_error:
                raise WorkflowError("Repair the chat file before overwriting it.")
            self.app.store.save_chat(self.app.doc["id"], turns, self.thread_id)
        except (OSError, ValueError, TypeError, RecursionError):
            message = "Could not save chat. Check chats/, permissions and transcript size."
            self.app.notify(message, True)
            QMessageBox.warning(self, "Chat not saved", message)
            return False
        self.turns = turns
        self.rebuild(bottom)
        return True

    def connect_model(self):
        """Only wire an explicitly chosen model, never install or open a preset."""
        doc = deepcopy(self.app.doc)
        returns = [n for n in doc["nodes"] if n["kind"] == "return"]
        if len(returns) > 1 or (returns and incoming(doc, returns[0], "text")):
            self.app.notify("Keep one Return Chat Response and check its input in Editor.", True)
            self.app.switch(0)
            return
        models = [n for n in doc["nodes"] if n["kind"] == "llm"]
        model = None
        if models:
            form = Form(
                self,
                "Connect a model",
                "Choose a request for Chat History and Return Chat Response.",
            )
            picker = QComboBox()
            for item in models:
                picker.addItem(item["label"] + " · " + item["model"], item["id"])
            picker.addItem("New LLM Request…", None)
            form.fields.addRow("Request", picker)
            if not form.exec():
                return
            model = node_by_id(doc, picker.currentData())
        if not model:
            y = round(self.app.view.scene().itemsBoundingRect().bottom()) + 70
            model = make_node("llm", 380, y)
            settings = request_settings(self.app, model)
            if not settings:
                return
            model.update(settings)
            model = {key: value for key, value in model.items() if value is not None}
            doc["nodes"].append(model)
        try:
            if not incoming(doc, model, "history"):
                source = next((n for n in doc["nodes"] if n["kind"] == "history"), None)
                if not source:
                    source = make_node("history", model["x"] - 380, model["y"] + 25)
                    doc["nodes"].append(source)
                connect(doc, source["id"], "history", model["id"], "history")
            if not returns:
                returns.append(make_node("return", model["x"] + 390, model["y"] + 205))
                doc["nodes"].extend(returns)
            connect(doc, model["id"], "reply", returns[0]["id"], "text")
            validate(doc)
        except WorkflowError as exc:
            self.app.notify(str(exc), True)
            return
        self.app.fit_on_redraw = True
        self.app.apply(doc)
        self.rebuild()
        self.field.setFocus()
        self.app.notify("Chat connected · Save the workflow to keep it in your library")

    def edit_model(self):
        if len(self.models) > 1:
            menu = QMenu(self)
            choices = {
                menu.addAction(n["label"] + " / " + n["model"]): n["id"] for n in self.models
            }
            choice = menu.exec(QCursor.pos())
            menu.deleteLater()
            if choice not in choices:
                return
            self.model_id = choices[choice]
        if self.model_id:
            self.app.request_options(self.model_id)
            self.rebuild(False)

    def transcript_text(self):
        speakers = {"user": "You", "assistant": "Assistant"}
        return "\n\n".join(f"{speakers[m['role']]}:\n{m['content']}" for m in history(self.turns))

    def transcript(self):
        self.app.copy(self.transcript_text())

    def find(self):
        if self.search.isVisible() and self.search.hasFocus():
            self.search.clear()
            self.search.hide()
            self.field.setFocus()
        else:
            self.search.show()
            self.search.setFocus()
            self.search.selectAll()

    def filter(self):
        term = self.search.text().strip().casefold()
        visible = 0
        for panel, value in self.panels:
            match = term in value.casefold()
            panel.setVisible(match)
            visible += int(match)
        self.total.setText(
            f"{visible} matches" if term else (f"{visible} messages" if visible else "")
        )

    def set_busy(self, running):
        changed = self.busy != running
        self.busy = running
        if changed and self.app.mode == 2:
            self.rebuild(False)
        self.check_draft()

    def check_draft(self):
        self.submit.setText("  Stop" if self.busy else "  Send")
        self.submit.setIcon(icon("close" if self.busy else "send", "#26180e"))
        self.submit.setEnabled(self.busy or (self.ready and bool(self.field.toPlainText().strip())))

    def submit_or_cancel(self):
        if not self.busy:
            self.send()
            return
        for job in self.app.queue.active:
            if (
                job.writes_chat
                and job.snapshot["id"] == self.app.doc["id"]
                and job.thread_id == self.thread_id
            ):
                self.app.queue.cancel(job)
                return

    def rebuild(self, bottom=True):
        scroll = self.area.verticalScrollBar()
        self.scroll_position = None if bottom else scroll.value()
        body = QWidget()
        body.setObjectName("chatList")
        self.panels = []
        layout = QVBoxLayout(body)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(12)
        try:
            branch = chat_branch(self.app.doc)
        except WorkflowError:
            branch = []
        self.models = [n for n in branch if n["kind"] == "llm"]
        if not any(n["id"] == self.model_id for n in self.models):
            selected = next(
                (n for n in self.models if incoming(self.app.doc, n, "history")),
                self.models[0] if self.models else None,
            )
            self.model_id = selected["id"] if selected else None
        self.model.setVisible(bool(self.model_id))
        self.instructions.setVisible(bool(self.model_id))
        self.attach.setVisible(bool(self.model_id))
        self.compact_header()
        self.ready = bool(branch) and not self.read_error
        self.field.setEnabled(self.ready)
        self.check_draft()
        self.clear.setEnabled(bool(self.turns) and not self.busy)
        self.copy_all.setEnabled(bool(self.turns))
        if self.read_error:
            self.info.setText("Cannot read this transcript. Check chats/ and reopen the workflow.")
        elif not branch:
            self.info.setText(
                "Connect a model here, or wire a text output to Return Chat Response in Editor."
            )
        elif not any(n["kind"] == "history" for n in branch):
            self.info.setText(
                "No Chat History connection. This workflow will not receive your messages."
            )
        else:
            self.info.setText("Send runs only the connected reply branch. API charges may apply.")
        if self.model_id and not self.read_error:
            model = node_by_id(self.app.doc, self.model_id)
            count = len(wired_images(self.app.doc, model))
            if count:
                placement = "before" if model.get("imagesFirst") else "after"
                plural = "s" if count != 1 else ""
                self.info.setText(
                    f"{count} image input{plural} {placement} user text on every run. Use the clip to disconnect."
                )
        if self.busy:
            self.info.setText(
                "Waiting for a reply. You can draft your next message or switch workflows."
            )
        center = Qt.AlignmentFlag.AlignCenter
        if not self.turns or not branch:
            if not self.turns:
                layout.addStretch()
            glyph = label()
            glyph.setPixmap(pixmap("chat", COLORS["history"], 33))
            layout.addWidget(glyph, alignment=center)
            title = "Start a conversation" if self.ready else "Connect your conversation"
            if self.read_error:
                title = "Transcript unavailable"
            layout.addWidget(label(title, name="subhead"), alignment=center)
            if not branch and not self.read_error:
                layout.addWidget(
                    label("Chat History  →  LLM Request  →  Return Chat Response", name="hint"),
                    alignment=center,
                )
                layout.addWidget(
                    button("Connect model…", "plus", self.connect_model), alignment=center
                )
            elif self.ready:
                layout.addWidget(
                    label("Messages and alternate replies stay with this workflow.", name="hint"),
                    alignment=center,
                )
                layout.addWidget(
                    button("API settings", "tune", self.app.settings), alignment=center
                )
        for i, message in enumerate(self.turns):
            panel = self.message(i, message, self.ready and not self.busy)
            self.panels.append((panel, message["variants"][message["index"]]))
            layout.addWidget(panel)
        layout.addStretch()
        self.area.setWidget(body)
        self.filter()
        self.restore_scroll.start(0)

    def scroll_to_position(self):
        scroll = self.area.verticalScrollBar()
        scroll.setValue(scroll.maximum() if self.scroll_position is None else self.scroll_position)

    def message(self, i, msg, ready):
        user = msg["role"] == "user"
        selected, choices = msg["index"], msg["variants"]
        value = choices[selected]
        panel = QFrame()
        panel.setObjectName("message")
        panel.setProperty("user", user)
        box = QVBoxLayout(panel)
        box.setContentsMargins(16, 7, 16, 16)
        row = QHBoxLayout()
        row.setSpacing(4)
        speaker = label("You" if user else "Assistant", name="speaker")
        if not user:
            speaker.setStyleSheet("color:#8bc7ff;")
        row.addWidget(speaker)
        row.addStretch()
        if not user and len(choices) > 1:
            for direction, delta in [("prev", -1), ("next", 1)]:
                if delta > 0:
                    row.addWidget(label(f"{selected + 1} / {len(choices)}", name="muted"))
                swipe = button(
                    symbol=direction,
                    callback=lambda d=delta: self.swipe(i, d),
                    tip="Previous reply" if delta < 0 else "Next reply",
                    flat=True,
                )
                swipe.setEnabled(not self.busy and 0 <= selected + delta < len(choices))
                row.addWidget(swipe)
        if ready and (not user or i == len(self.turns) - 1):
            row.addWidget(
                button(
                    "Retry",
                    "retry",
                    lambda: self.app.run(chat_only=True, retry=None if user else i),
                    "Generate another reply from this point",
                    True,
                    ACCENT,
                )
            )
        if not self.busy:
            row.addWidget(
                button(symbol="edit", callback=lambda: self.edit(i), tip="Edit message", flat=True)
            )
        row.addWidget(
            button(
                symbol="copy", callback=lambda: self.app.copy(value), tip="Copy message", flat=True
            )
        )
        row.addWidget(
            button(
                symbol="dots",
                callback=lambda: self.message_menu(i),
                tip="Fork, use as input or delete",
                flat=True,
            )
        )
        box.addLayout(row)
        text = label(value, name="chatText")
        text.setWordWrap(True)
        text.setMinimumWidth(1)
        text.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        box.addWidget(text)
        return panel

    def send(self):
        value = self.field.toPlainText().strip()
        if value and self.field.isEnabled() and not self.busy:
            self.app.run(chat_only=True, user_message=value)

    def accept_user(self, value):
        # Called only after validation and confirmation, before the worker starts.
        self.search.clear()
        if not self.commit([*self.turns, turn("user", value)], True):
            return False
        self.field.clear()
        return True

    def receive(self, value, retry=None):
        return self.commit(
            with_response(self.turns, value, retry), retry is None or retry == len(self.turns) - 1
        )

    def swipe(self, index, delta):
        msg = self.turns[index]
        target = msg["index"] + delta
        if 0 <= target < len(msg["variants"]):
            updated = deepcopy(self.turns)
            updated[index]["index"] = target
            self.commit(updated)

    def edit(self, index):
        updated = deepcopy(self.turns)
        msg = updated[index]
        value = edit_message(self, msg["variants"][msg["index"]])
        if value:
            msg["variants"][msg["index"]] = value
            self.commit(updated)

    def remove(self, index):
        if (
            QMessageBox.question(
                self, "Delete message", "Delete this turn and its alternate replies?"
            )
            == QMessageBox.StandardButton.Yes
        ):
            self.commit(self.turns[:index] + self.turns[index + 1 :])

    def clear_chat(self):
        if (
            QMessageBox.question(self, "Clear chat", "Delete all messages in this conversation?")
            == QMessageBox.StandardButton.Yes
        ):
            self.search.clear()
            self.commit([])
