"""Commands shared by Chat's thread menu, messages and composer."""

import logging
from copy import deepcopy

from PyQt6.QtGui import QCursor
from PyQt6.QtWidgets import QMenu, QMessageBox, QPlainTextEdit

from . import dialogs
from .conversation import CHAT_SOURCES, chat_branch
from .model import (
    TITLES,
    VISION_PORTS,
    WorkflowError,
    connect,
    incoming,
    make_node,
    node_by_id,
    order,
    uid,
    validate,
    wired_images,
)
from .visuals import COLORS, icon

log = logging.getLogger(__name__)


class ChatActions:
    def reveal(self, key):
        """Go to an actual node. This is navigation, never an implicit rewiring."""
        if not node_by_id(self.app.doc, key):
            return
        self.app.switch(0)
        self.app.redraw()
        view = self.app.view
        if key in view.cards:
            view.select(key)
            view.zoom(1 / view.transform().m11())
            view.centerOn(view.cards[key])
            view.setFocus()

    def path_menu(self):
        try:
            keys = {node["id"] for node in chat_branch(self.app.doc)}
        except WorkflowError:
            self.app.switch(0)
            return
        menu = QMenu(self)
        menu.addAction("Reply path · select a node in Editor").setEnabled(False)
        menu.addSeparator()
        choices = {}
        for n in order(self.app.doc):
            if n["id"] not in keys:
                continue
            kind = n["kind"]
            title = n["label"]
            if title != TITLES[kind]:
                title += "  /  " + TITLES[kind]
            if n.get("model"):
                title += "  ·  " + n["model"]
            action = menu.addAction(icon(kind, COLORS[kind]), title[:66].replace("&", "&&"))
            choices[action] = n["id"]
        action = menu.exec(self.route.mapToGlobal(self.route.rect().bottomLeft()))
        menu.deleteLater()
        if action in choices:
            self.reveal(choices[action])

    def _apply_route(self, doc):
        self.app.fit_on_redraw = True
        self.app.apply(validate(doc))
        self.rebuild()
        self.field.setFocus()

    def local_route(self):
        """An opt-in, editable text branch. Do not replace the existing return wire."""
        doc = deepcopy(self.app.doc)
        replies = [node for node in doc["nodes"] if node["kind"] == "return"]
        if len(replies) > 1 or (replies and incoming(doc, replies[0], "text")):
            self.app.notify("Edit the existing Return Chat Response path in Editor.", True)
            return
        bottom = round(self.app.view.scene().itemsBoundingRect().bottom()) + 72
        reply = replies[0] if replies else make_node("return", 752, bottom + 44)
        if not replies:
            doc["nodes"].append(reply)
        x, y = reply["x"], reply["y"]
        source = make_node("chat_input", x - 752, y - 44)
        combine = make_node("combine", x - 375, y - 44)
        row = {**combine["entries"][0], "prefix": "“", "postfix": "”"}
        combine.update(label="Quote message", entries=[row])
        doc["nodes"].extend((source, combine))
        try:
            connect(doc, source["id"], "text", combine["id"], row["id"])
            connect(doc, combine["id"], "text", reply["id"], "text")
            self._apply_route(doc)
            self.app.notify("Connected Chat Input → Quote message → Return Chat Response")
        except WorkflowError as exc:
            self.app.notify(str(exc), True)

    def repair_history(self):
        doc = deepcopy(self.app.doc)
        try:
            branch = chat_branch(doc)
            if any(n["kind"] in CHAT_SOURCES for n in branch):
                return
            model = node_by_id(doc, self.model_id)
            if not model or model not in branch or incoming(doc, model, "history"):
                raise WorkflowError("Choose an LLM Request on the return path.")
            history = make_node("history", model["x"] - 380, model["y"] + 25)
            while any(
                abs(n["x"] - history["x"]) < 350 and abs(n["y"] - history["y"]) < 500
                for n in doc["nodes"]
            ):
                history["y"] += 275
            doc["nodes"].append(history)
            connect(doc, history["id"], "history", model["id"], "history")
            self._apply_route(doc)
            self.app.notify("Chat History connected to " + model["label"])
        except WorkflowError as exc:
            self.app.notify(str(exc), True)

    def change_thread(self, operation, value=None, turns=None):
        key = self.app.doc["id"]
        try:
            book = self.app.store.conversations(key)
            threads = book["threads"]
            if operation == "create":
                book["active"] = uid()
                threads[book["active"]] = {"name": value, "turns": turns or []}
            elif operation == "open" and value in threads:
                book["active"] = value
            elif operation == "rename":
                threads[self.thread_id]["name"] = value
            elif operation == "delete" and len(threads) > 1 and not self.busy:
                del threads[self.thread_id]
                book["active"] = next(iter(threads))
            else:
                return
            self.app.store.save_conversations(key, book)
            if operation == "delete":
                self.drafts.pop(self.draft_key, None)
                self.draft_key = None
            self.load()
            self.rebuild()
            self.app.thread_panel.refresh()
            self.field.setFocus()
        except (OSError, ValueError, KeyError, RecursionError):
            log.exception("Could not update conversations")
            self.app.notify("Cannot change conversations. Check the chat file and size.", True)

    def new_thread(self, through=None):
        title = "New conversation" if through is None else self.thread_name[:70] + " (fork)"
        name = dialogs.ask(self, "New conversation", title)
        if name:
            self.change_thread(
                "create", name, self.turns[: through + 1] if through is not None else []
            )

    def thread_menu(self):
        try:
            threads = self.app.store.conversations(self.app.doc["id"])["threads"]
        except (OSError, ValueError, RecursionError):
            self.app.notify("Cannot open conversations. Check chats/.", True)
            return
        menu = QMenu(self)
        picker = menu.addMenu("Switch conversation") if len(threads) > 6 else menu
        choices = {}
        for key, thread in threads.items():
            title = thread["name"].replace("&", "&&")
            action = picker.addAction(f"{title[:54]}  ({len(thread['turns'])})")
            action.setCheckable(True)
            action.setChecked(key == self.thread_id)
            choices[action] = key
        menu.addSeparator()
        new = menu.addAction("New conversation...")
        rename = menu.addAction("Rename...")
        export = menu.addAction("Export transcript to exports/")
        export.setEnabled(bool(self.turns))
        remove = menu.addAction("Delete this conversation...")
        remove.setEnabled(len(threads) > 1 and not self.busy)
        action = menu.exec(QCursor.pos())
        if action in choices:
            self.change_thread("open", choices[action])
        elif action == new:
            self.new_thread()
        elif action == rename:
            name = dialogs.ask(self, "Rename conversation", self.thread_name)
            if name:
                self.change_thread("rename", name)
        elif action == export:
            try:
                path = self.app.store.export_chat(self.transcript_text())
                self.app.notify("Exported to exports/" + path.name)
            except (OSError, WorkflowError):
                self.app.notify("Cannot export chat. Check exports/.", True)
        elif (
            action == remove
            and QMessageBox.question(
                self,
                "Delete conversation",
                "Delete all turns, variants and drafts in this conversation?",
            )
            == QMessageBox.StandardButton.Yes
        ):
            self.change_thread("delete")
        menu.deleteLater()

    def _add_input(self, kind, port, **values):
        doc = deepcopy(self.app.doc)
        model = node_by_id(doc, self.model_id)
        x = max(-100000, model["x"] - 394)
        previous = [n["y"] for n in doc["nodes"] if abs(n["x"] - x) < 354]
        y = max(previous) + 520 if previous else model["y"]
        node = make_node(kind, x, y)
        node.update(values)
        doc["nodes"].append(node)
        if kind == "image":
            model["imageCount"] = max(VISION_PORTS.index(port) + 1, model.get("imageCount", 1))
        connect(doc, node["id"], "image" if kind == "image" else "text", self.model_id, port)
        self.app.fit_on_redraw = True
        self.app.apply(validate(doc))
        self.rebuild(False)

    def edit_system(self):
        model = node_by_id(self.app.doc, self.model_id)
        if not model:
            return
        link = incoming(self.app.doc, model, "system")
        source = node_by_id(self.app.doc, link["from"]) if link else None
        if source and source["kind"] != "text":
            self.reveal(source["id"])
            self.app.notify("The System input comes from this node. Edit it here.")
            return
        note = (
            "Edits the connected Text Input for all conversations using this workflow."
            if source
            else "Creates a Text Input connected to System in the current workflow."
        )
        form = dialogs.Form(self, "System message", note)
        field = QPlainTextEdit(source.get("text", "") if source else "")
        field.setPlaceholderText("Instructions for the assistant...")
        field.setFixedHeight(195)
        form.fields.addRow(field)
        if form.exec():
            value = field.toPlainText()
            try:
                if len(value) > 2_000_000 or "\0" in value:
                    raise WorkflowError("Invalid System text or length.")
                if source:
                    self.app.patch(source["id"], {"text": value})
                elif value:
                    self._add_input("text", "system", text=value, label="System message")
            except WorkflowError as exc:
                self.app.notify(str(exc), True)
        form.deleteLater()

    def attach_image(self, pasted=False):
        model = node_by_id(self.app.doc, self.model_id)
        if not model:
            self.app.notify("Connect an LLM Request before attaching images.")
            return
        port = next((p for p in VISION_PORTS if not incoming(self.app.doc, model, p)), None)
        if not port:
            self.app.notify("All five image inputs are connected. Disconnect one first.", True)
            return
        try:
            data = dialogs.image_data(self.app, pasted, {"kind": "image"})
            if data:
                self._add_input(
                    "image", port, image=data, label=f"Chat image {VISION_PORTS.index(port) + 1}"
                )
                self.app.notify("Image connected in Editor. It stays attached until disconnected.")
        except WorkflowError as exc:
            self.app.notify(str(exc), True)

    def image_menu(self):
        model = node_by_id(self.app.doc, self.model_id)
        if not model:
            return
        menu = QMenu(self)
        images = wired_images(self.app.doc, model)
        choose = menu.addAction("Attach file to workflow...")
        paste = menu.addAction("Paste as Image Input")
        for entry in (choose, paste):
            entry.setEnabled(len(images) < len(VISION_PORTS))
        placement = menu.addAction("Place images before user text")
        placement.setCheckable(True)
        placement.setChecked(model.get("imagesFirst", False))
        menu.addSeparator()
        remove = {}
        for port, link in images.items():
            name = node_by_id(self.app.doc, link["from"])["label"]
            remove[menu.addAction(f"Disconnect {VISION_PORTS.index(port) + 1}: {name}")] = port
        action = menu.exec(QCursor.pos())
        if action == placement:
            self.app.patch(self.model_id, {"imagesFirst": placement.isChecked()})
        elif action in remove:
            self.app.disconnect(self.model_id, False, remove[action])
        elif action in (choose, paste):
            self.attach_image(action == paste)
        menu.deleteLater()
        self.rebuild(False)

    def quote(self, index):
        msg = self.turns[index]
        quoted = "\n".join("> " + line for line in msg["variants"][msg["index"]].splitlines())
        cursor = self.field.textCursor()
        cursor.insertText(("\n" if cursor.positionInBlock() else "") + quoted + "\n\n")
        self.field.setTextCursor(cursor)
        self.field.setFocus()

    def revise(self, index):
        """Fork the prefix as normal, then put the selected turn back in the composer."""
        msg = self.turns[index]
        if msg["role"] != "user":
            return
        original = self.thread_id
        self.new_thread(index - 1)
        if original != self.thread_id:
            self.field.setPlainText(msg["variants"][msg["index"]])
            self.field.selectAll()
            self.app.notify("New conversation · Edit the draft before sending")

    def message_menu(self, index):
        menu = QMenu(self)
        quote = menu.addAction("Quote in draft")
        quote.setEnabled(self.ready)
        copy_edit = menu.addAction("Edit as a new version…")
        copy_edit.setEnabled(not self.busy)
        revise = menu.addAction("Revise in new conversation…")
        revise.setVisible(self.turns[index]["role"] == "user" and self.ready)
        fork = menu.addAction("Fork conversation here...")
        send = menu.addAction("Add as Text Input in Editor")
        remove = menu.addAction("Delete message...")
        remove.setEnabled(not self.busy)
        action = menu.exec(QCursor.pos())
        menu.deleteLater()
        if action == quote:
            self.quote(index)
        elif action == copy_edit:
            self.edit(index, as_copy=True)
        elif action == revise:
            self.revise(index)
        elif action == fork:
            self.new_thread(index)
        elif action == remove:
            self.remove(index)
        elif action == send:
            msg = self.turns[index]
            self.app.switch(0)
            self.app.add_node("text", text=msg["variants"][msg["index"]])
