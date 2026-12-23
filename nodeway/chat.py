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
from .context import AttachmentStrip, ContextInspector
from .conversation import CHAT_SOURCES, chat_branch, history, turn, with_response
from .dialogs import Form, edit_message, request_settings
from .model import (
    HORDE_MODELS,
    LLM_KINDS,
    WorkflowError,
    connect,
    incoming,
    make_node,
    node_by_id,
    validate,
    wired_images,
)
from .storage import save_chat_export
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
        self.task_state = None
        self.thread_id = "main"
        self.thread_name = "Conversation"
        self.draft_key = None
        self.drafts = {}
        self.problems = {}
        self.threads = {}
        self.visible_count = 48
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
        self.export_btn = button(
            symbol="export",
            callback=self.export_chat,
            tip="Save the conversation as Markdown in exports/",
        )
        top.addWidget(self.export_btn)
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
        path = QHBoxLayout()
        self.route = button(
            "Reply path",
            "graph",
            self.path_menu,
            tip="See the reply path and jump to a node in Editor",
            flat=True,
            color=ACCENT,
        )
        path.addWidget(self.route)
        self.context = button(
            "Context",
            "history",
            tip="Preview the messages reaching Chat History and Chat Input",
            color=COLORS["history"],
            flat=True,
        )
        self.context.setCheckable(True)
        self.inspector = ContextInspector(self)
        body.addWidget(self.inspector, 1)
        self.context.toggled.connect(self.toggle_context)
        path.addWidget(self.context)
        self.info = label(name="hint")
        self.info.setWordWrap(True)
        self.info.setMinimumWidth(70)
        path.addWidget(self.info, 1)
        body.addLayout(path)
        self.attachments = AttachmentStrip(self)
        body.addWidget(self.attachments)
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

    def toggle_context(self, opened):
        self.inspector.setVisible(opened)
        self.area.setVisible(not opened)
        if opened:
            self.inspector.refresh()
        else:
            self.inspector.content.clear()
            self.field.setFocus()
        self.compact_header()

    def compact_header(self):
        narrow = self.width() < 780
        tiny = self.width() < 560
        self.route.setText("" if tiny else "  Reply path")
        self.context.setText(
            "" if narrow else "  Messages" if self.context.isChecked() else "  Context"
        )
        self.submit.setStyleSheet("padding:7px 11px;" if narrow else "")
        self.layout().setContentsMargins(*((10, 8, 10, 10) if narrow else (24, 16, 24, 20)))
        self.layout().setSpacing(7 if narrow else 12)
        self.field.setFixedHeight(70 if narrow else 86)
        title = QFontMetrics(self.title.font()).elidedText(
            self.thread_name, Qt.TextElideMode.ElideRight, 68 if tiny else (112 if narrow else 206)
        )
        self.title.setText("  " + title.replace("&", "&&"))
        self.title.setToolTip(self.thread_name + " / Conversations and export")
        self.total.setVisible(not narrow)
        self.clear.setText("" if narrow else "  Clear chat")
        self.clear.setFixedWidth(40 if narrow else 122)
        if self.model_id:
            node = node_by_id(self.app.doc, self.model_id)
            if node:
                name = node["model"] or "Choose model"
                size = 55 if tiny else (98 if narrow else 165)
                self.model.setText(
                    "  "
                    + QFontMetrics(self.font()).elidedText(name, Qt.TextElideMode.ElideRight, size)
                )
                self.model.setToolTip("Request settings · " + name)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.compact_header()

    def load(self):
        self.context.setChecked(False)
        if self.draft_key:
            draft = self.field.toPlainText()
            if draft:
                self.drafts[self.draft_key] = draft
            else:
                self.drafts.pop(self.draft_key, None)
        self.field.clear()
        self.panels = []
        self.visible_count = 48
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        self.search.hide()
        self.approved = False
        self.read_error = False
        self.turns = []
        self.thread_id = "main"
        self.thread_name = "Conversation"
        self.threads = {}
        key = self.app.doc["id"]
        try:
            book = self.app.store.conversations(key)
            self.threads = {
                ident: (t["name"], len(t["turns"])) for ident, t in book["threads"].items()
            }
            self.thread_id = book["active"]
            active = book["threads"][self.thread_id]
            self.thread_name, self.turns = active["name"], active["turns"]
        except (OSError, ValueError, TypeError, RecursionError):
            log.exception("Could not open transcript")
            self.read_error = True
        self.draft_key = (key, self.thread_id)
        self.field.setPlainText(self.drafts.get(self.draft_key, ""))
        job = self.active_job()
        self.busy = bool(job)
        self.task_state = job.state if job else None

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
        self.threads[self.thread_id] = (self.thread_name, len(turns))
        self.app.thread_panel.refresh()
        self.problems.pop(self.draft_key, None)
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
        return "\n\n".join(
            f"{speakers.get(m['role'], m['role'].title())}:\n{m['content']}"
            for m in history(self.turns)
        )

    def transcript(self):
        self.app.copy(self.transcript_text())

    def export_chat(self):
        """Write the whole conversation to exports/ as readable Markdown."""
        if not self.turns:
            return
        parts = [f"# {self.app.doc['name']} — {self.thread_name}", ""]
        speakers = {"user": "You", "assistant": "Assistant"}
        for message in history(self.turns):
            who = speakers.get(message["role"], message["role"].title())
            parts += [f"## {who}", "", str(message["content"]), ""]
        try:
            name = save_chat_export(
                self.app.store.root, self.thread_name, "\n".join(parts)
            )
        except WorkflowError as exc:
            self.app.notify(str(exc), True)
            return
        self.app.notify("Exported to exports/" + name)

    def find(self):
        self.context.setChecked(False)
        if self.search.isVisible() and self.search.hasFocus():
            self.search.clear()
            self.search.hide()
            self.field.setFocus()
        else:
            self.search.show()
            self.search.setFocus()
            self.search.selectAll()

    def filter(self):
        self.visible_count = 48
        self.rebuild()

    def older(self):
        scroll = self.area.verticalScrollBar()
        position = (scroll.value(), scroll.maximum())
        self.visible_count += 48
        self.rebuild(False)
        self.scroll_position = position

    def set_problem(self, key, text):
        if text:
            self.problems[key] = text
            if len(self.problems) > 100:
                self.problems.pop(next(iter(self.problems)))
        else:
            self.problems.pop(key, None)

    def active_job(self):
        return next(
            (
                job
                for job in self.app.queue.active
                if job.writes_chat and (job.snapshot["id"], job.thread_id) == self.draft_key
            ),
            None,
        )

    def set_busy(self, running):
        job = self.active_job()
        state = job.state if job else None
        changed = self.busy != running or self.task_state != state
        self.busy, self.task_state = running, state
        if changed and self.app.mode == 2:
            self.rebuild(False)
        self.check_draft()

    def check_draft(self):
        if self.context.isChecked():
            self.inspector.debounce.start()
        self.submit.setText("  Stop" if self.busy else "  Send")
        self.submit.setIcon(icon("close" if self.busy else "send", "#26180e"))
        self.submit.setEnabled(
            self.task_state != "Cancelling"
            if self.busy
            else (self.ready and bool(self.field.toPlainText().strip()))
        )

    def submit_or_cancel(self):
        if not self.busy:
            self.send()
            return
        if job := self.active_job():
            self.app.queue.cancel(job)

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
        self.route.setVisible(bool(branch))
        self.context.setVisible(bool(branch))
        self.attachments.refresh(node_by_id(self.app.doc, self.model_id))
        if not branch:
            self.context.setChecked(False)
        self.inspector.refresh()
        self.ready = any(n["kind"] in CHAT_SOURCES for n in branch) and not self.read_error
        self.field.setEnabled(self.ready)
        self.check_draft()
        self.clear.setEnabled(bool(self.turns) and not self.busy)
        self.copy_all.setEnabled(bool(self.turns))
        self.export_btn.setEnabled(bool(self.turns))
        remote = [n for n in branch if n["kind"] in (*LLM_KINDS, *HORDE_MODELS)]
        if self.read_error:
            note = "Cannot read this transcript. Check chats/ and reopen the workflow."
        elif not branch:
            note = "Connect a model or create a local reply path."
        elif not self.ready:
            note = "No Chat Input or Chat History reaches the return node."
        elif remote:
            count = len(remote)
            note = (
                f"{count} API request{'s' if count != 1 else ''} on this path. Charges may apply."
            )
        else:
            note = "Local reply path · No API requests."
        if self.model_id and self.ready:
            model = node_by_id(self.app.doc, self.model_id)
            count = len(wired_images(self.app.doc, model))
            if count:
                placement = "before" if model.get("imagesFirst") else "after"
                note = f"{count} image input{'s' if count != 1 else ''} {placement} text on every run. Use × to disconnect."
        if self.busy:
            job = self.active_job()
            note = (
                f"#{job.number} · {job.state} · " if job else ""
            ) + "You can draft the next message."
        elif self.draft_key in self.problems and self.ready:
            note = self.problems[self.draft_key]
        self.info.setToolTip(note)
        self.info.setText(note if len(note) <= 92 else note[:89] + "…")
        center = Qt.AlignmentFlag.AlignCenter
        if not self.turns or not self.ready:
            if not self.turns:
                layout.addStretch()
            glyph = label()
            glyph.setPixmap(pixmap("chat", COLORS["history"], 33))
            layout.addWidget(glyph, alignment=center)
            title = "Start a conversation" if self.ready else "Connect your conversation"
            if self.read_error:
                title = "Transcript unavailable"
            layout.addWidget(label(title, name="subhead"), alignment=center)
            if not self.ready and not self.read_error:
                returns = [n for n in self.app.doc["nodes"] if n["kind"] == "return"]
                can_connect = not returns or (
                    len(returns) == 1 and not incoming(self.app.doc, returns[0], "text")
                )
                if can_connect:
                    hint = label(
                        "Chat History  →  LLM Request  →  Return Chat Response", name="hint"
                    )
                    hint.setWordWrap(True)
                    hint.setAlignment(center)
                    layout.addWidget(hint)
                    options = QHBoxLayout()
                    options.addStretch()
                    options.addWidget(
                        button("Connect model…", "llm", self.connect_model, color=COLORS["llm"])
                    )
                    options.addWidget(
                        button(
                            "Local text",
                            "combine",
                            self.local_route,
                            tip="Connect Chat Input to a Combine that quotes your text and returns it here.",
                            color=COLORS["combine"],
                        )
                    )
                    options.addStretch()
                    layout.addLayout(options)
                elif self.model_id:
                    layout.addWidget(
                        button(
                            "Connect Chat History",
                            "history",
                            self.repair_history,
                            tip="Wire Chat History to the selected LLM Request",
                        ),
                        alignment=center,
                    )
                else:
                    layout.addWidget(
                        button("Edit return path", "graph", lambda: self.app.switch(0)),
                        alignment=center,
                    )
            elif self.ready:
                hint = label(
                    "Messages and reply versions stay with this workflow."
                    if remote
                    else "Chat Input sends the latest user text to your workflow.",
                    name="hint",
                )
                hint.setWordWrap(True)
                hint.setAlignment(center)
                layout.addWidget(hint)
                if remote:
                    layout.addWidget(
                        button("API settings", "tune", self.app.settings), alignment=center
                    )
                else:
                    layout.addWidget(
                        button("View reply path", "graph", self.path_menu), alignment=center
                    )
        term = self.search.text().strip().casefold()
        matches = [
            i
            for i, m in enumerate(self.turns)
            if not term or term in m["variants"][m["index"]].casefold()
        ]
        if len(matches) > self.visible_count:
            layout.addWidget(button("Load older messages", "up", self.older), alignment=center)
        if term and not matches:
            layout.addWidget(label("No matching messages", name="hint"), alignment=center)
        self.total.setText(
            f"{len(matches)} matches" if term else (f"{len(matches)} messages" if matches else "")
        )
        for i in matches[-self.visible_count :]:
            message = self.turns[i]
            panel = self.message(i, message, self.ready and not self.busy)
            self.panels.append((panel, message["variants"][message["index"]]))
            layout.addWidget(panel)
        layout.addStretch()
        self.area.setWidget(body)
        self.restore_scroll.start(0)

    def scroll_to_position(self):
        scroll = self.area.verticalScrollBar()
        pos = self.scroll_position
        if isinstance(pos, tuple):
            pos = pos[0] + scroll.maximum() - pos[1]
        scroll.setValue(scroll.maximum() if pos is None else pos)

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
        if len(choices) > 1:
            for direction, delta in [("prev", -1), ("next", 1)]:
                if delta > 0:
                    row.addWidget(label(f"{selected + 1} / {len(choices)}", name="muted"))
                swipe = button(
                    symbol=direction,
                    callback=lambda d=delta: self.swipe(i, d),
                    tip="Previous version" if delta < 0 else "Next version",
                    flat=True,
                )
                swipe.setEnabled(not self.busy and 0 <= selected + delta < len(choices))
                row.addWidget(swipe)
        if ready and (not user or i == len(self.turns) - 1):
            row.addWidget(
                button(
                    "" if self.width() < 560 and len(choices) > 1 else "Retry",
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
        if self.width() >= 660:
            row.addWidget(
                button(
                    symbol="quote", callback=lambda: self.quote(i), tip="Quote in draft", flat=True
                )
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
                tip="Quote, edit a copy, fork, use as input or delete",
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
        value = self.field.toPlainText()
        if value.strip() and self.ready and self.field.isEnabled() and not self.busy:
            self.app.run(chat_only=True, user_message=value)

    def accept_user(self, value):
        # Called only after validation and confirmation, before the worker starts.
        self.context.setChecked(False)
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

    def edit(self, index, as_copy=False):
        if self.busy:
            return
        updated = deepcopy(self.turns)
        msg = updated[index]
        before = msg["variants"][msg["index"]]
        value = edit_message(self, before)
        if value and value != before:
            if as_copy:
                msg["index"] = len(msg["variants"])
                msg["variants"].append(value)
            else:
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
