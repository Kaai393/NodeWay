"""Native Chat tab. Each workflow has a private, separate transcript."""

from __future__ import annotations

import logging
from copy import deepcopy

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QMessageBox,
    QPlainTextEdit,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .conversation import chat_branch, turn, with_response
from .dialogs import edit_message
from .model import WorkflowError
from .visuals import ACCENT, button, label

log = logging.getLogger(__name__)


class Composer(QPlainTextEdit):
    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not event.modifiers():
            self.parentWidget().send()
        else:
            super().keyPressEvent(event)


class Chat(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.setObjectName("lite")
        body = QVBoxLayout(self)
        body.setContentsMargins(24, 14, 24, 20)
        body.setSpacing(12)
        top = QHBoxLayout()
        self.title = label("Conversation", name="title")
        top.addWidget(self.title)
        top.addStretch()
        self.clear = button("Clear chat", "delete", self.clear_chat)
        top.addWidget(self.clear)
        body.addLayout(top)
        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body.addWidget(self.area, 1)
        self.info = label(name="hint")
        self.info.setWordWrap(True)
        body.addWidget(self.info)
        compose = QHBoxLayout()
        self.field = Composer(self)
        self.field.setFixedHeight(82)
        self.field.setPlaceholderText("Message...   Enter to send, Shift+Enter for a new line")
        compose.addWidget(self.field, 1)
        self.submit = button("Send", "send", self.send, color="#172108")
        self.submit.setObjectName("run")
        self.submit.setMinimumHeight(42)
        compose.addWidget(self.submit)
        body.addLayout(compose)
        self.load()

    def load(self):
        self.field.clear()
        self.approved = False
        self.read_error = False
        self.turns = []
        try:
            self.turns = self.app.store.chat(self.app.doc["id"])
        except (OSError, ValueError, TypeError, RecursionError):
            log.exception("Could not open transcript")
            self.read_error = True

    def commit(self, turns, bottom=False):
        try:
            if self.read_error:
                raise WorkflowError("Repair the chat file before overwriting it.")
            self.app.store.save_chat(self.app.doc["id"], turns)
        except (OSError, ValueError, TypeError, RecursionError):
            message = "Could not save chat. Check chats/, permissions and transcript size."
            self.app.notify(message, True)
            QMessageBox.warning(self, "Chat not saved", message)
            return False
        self.turns = turns
        self.rebuild(bottom)
        return True

    def open_example(self):
        if not self.app.can_leave():
            return
        self.app.open_doc(self.app.store.library["chat"][0])
        self.app.switch(2)

    def rebuild(self, bottom=True):
        scroll = self.area.verticalScrollBar()
        position = scroll.value()
        body = QWidget()
        body.setObjectName("chatList")
        self.area.setWidget(body)
        layout = QVBoxLayout(body)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(12)
        try:
            branch = chat_branch(self.app.doc)
        except WorkflowError:
            branch = []
        ready = bool(branch) and not self.read_error
        self.submit.setEnabled(ready)
        self.field.setEnabled(ready)
        self.clear.setEnabled(bool(self.turns))
        has_history = any(n["kind"] == "history" for n in branch)
        if self.read_error:
            self.info.setText(
                "Cannot read chat. Check your local chats/ file and reopen the workflow."
            )
        elif not branch:
            self.info.setText("Connect a text output to Return Chat Response in the editor.")
        elif not has_history:
            self.info.setText(
                "This workflow has no Chat History connection. Messages will not be sent to its nodes."
            )
        else:
            self.info.setText(
                "Send runs the connected reply branch with the current chat history. API charges may apply."
            )
        if not self.turns:
            layout.addStretch()
            welcome = label(
                "Start a conversation" if ready else "Connect a chat workflow", name="title"
            )
            layout.addWidget(welcome, alignment=Qt.AlignmentFlag.AlignCenter)
            if not ready and "chat" in self.app.store.library and self.app.doc["id"] != "chat":
                layout.addWidget(
                    button("Open Chat Assistant", "chat", self.open_example),
                    alignment=Qt.AlignmentFlag.AlignCenter,
                )
            else:
                layout.addWidget(
                    button("API settings", "tune", self.app.settings),
                    alignment=Qt.AlignmentFlag.AlignCenter,
                )
        for i, message in enumerate(self.turns):
            layout.addWidget(self.message(i, message, ready))
        layout.addStretch()
        QTimer.singleShot(0, lambda: scroll.setValue(scroll.maximum() if bottom else position))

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
        if not user:
            for direction, delta in [("prev", -1), ("next", 1)]:
                if delta > 0:
                    row.addWidget(label(f"{selected + 1} / {len(choices)}", name="muted"))
                swipe = button(
                    symbol=direction,
                    callback=lambda d=delta: self.swipe(i, d),
                    tip="Previous reply" if delta < 0 else "Next reply",
                    flat=True,
                )
                swipe.setEnabled(0 <= selected + delta < len(choices))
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
                symbol="delete", callback=lambda: self.remove(i), tip="Delete message", flat=True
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
        if not value or not self.field.isEnabled() or self.app.running:
            return
        if self.commit([*self.turns, turn("user", value)], True):
            self.field.clear()
            self.app.run(chat_only=True)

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
            QMessageBox.question(self, "Clear chat", "Delete all messages for this workflow?")
            == QMessageBox.StandardButton.Yes
        ):
            self.commit([])
