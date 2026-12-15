"""Small-screen SillyTavern field editor shared by Editor and Lite."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QVBoxLayout,
)

from .model import ST_FIELDS, WorkflowError, incoming, node_by_id
from .tavern import card_data, load_card
from .visuals import ACCENT, button, label

NOTES = {
    "first_mes": "Opening greeting. Macros such as {{user}} are saved literally.",
    "mes_example": "Separate example conversations with <START>.",
    "system_prompt": "Optional system prompt. Card instructions are never run on import.",
    "tags": "Separate tags with commas, or enter a JSON array of strings.",
    "alternate_greetings": "One per line, or a JSON array for multiline greetings.",
    "group_only_greetings": "V3 only. One per line, or a JSON array for multiline greetings.",
    "nickname": "Optional V3 nickname.",
    "extensions": "Optional JSON object. Leave blank for an empty object.",
    "character_book": "Optional JSON object with an entries array. Leave blank to omit.",
}


def field_values(app, node):
    values = node["stFields"]
    if node["kind"] == "read_st_card" and incoming(app.doc, node, "image"):
        outputs = app.results.get(node["id"], {})
        values = {k: outputs[k] for k in ST_FIELDS if k in outputs}
    return values


def portrait(app, node):
    key = node["id"]
    linked = incoming(app.doc, node, "image")
    if linked or node["kind"] == "write_st_card":
        value = app.results.get(key, {}).get("image")
        if value or linked:
            return value or ""
    return node.get("image", "")


def choose_card(app, key):
    filename, _ = QFileDialog.getOpenFileName(
        app,
        "Read ST card",
        str(app.store.root / "images"),
        "Character cards (*.png *.json *.PNG *.JSON)",
        options=QFileDialog.Option.ReadOnly,
    )
    if not filename:
        return
    try:
        data = load_card(Path(filename))
    except (OSError, WorkflowError) as exc:
        msg = str(exc) if isinstance(exc, WorkflowError) else "Cannot read the selected file."
        app.notify(msg, True)
        QMessageBox.warning(app, "Cannot read ST card", msg)
        return
    app.patch(key, data)
    app.notify("Loaded " + data["stVersion"] + " card · Connect fields and run")


class FieldEditor(QDialog):
    def __init__(self, app, node, selected=None):
        super().__init__(app)
        self.owner = app
        self.readonly = node["kind"] == "read_st_card"
        self.values = dict(field_values(app, node))
        self.keys = tuple(ST_FIELDS)
        self.current = None
        self.wired = {}
        if not self.readonly:
            for field in self.keys:
                link = incoming(app.doc, node, field)
                if link:
                    self.wired[field] = node_by_id(app.doc, link["from"])["label"]
        self.setWindowTitle("SillyTavern · " + node["label"])
        self.resize(698, 438)
        self.setMinimumSize(548, 325)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)
        title = "Card definitions" if self.readonly else "Edit card definitions"
        layout.addWidget(label(title, name="subhead"))
        note = (
            "Select a field to inspect or copy its text."
            if self.readonly
            else "All fields are optional. A wired value overrides its local text on Run."
        )
        layout.addWidget(label(note, name="hint"))
        panel = QHBoxLayout()
        panel.setSpacing(14)
        layout.addLayout(panel, 1)
        self.names = QListWidget()
        self.names.setFixedWidth(218)
        self.names.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        panel.addWidget(self.names)
        right = QVBoxLayout()
        right.setSpacing(7)
        panel.addLayout(right, 1)
        self.heading = label(name="title")
        right.addWidget(self.heading)
        self.note = label(name="hint")
        self.note.setWordWrap(True)
        right.addWidget(self.note)
        self.text = QPlainTextEdit()
        self.text.setReadOnly(self.readonly)
        self.text.setTabChangesFocus(True)
        self.text.setPlaceholderText("Empty field" if self.readonly else "Optional text…")
        right.addWidget(self.text, 1)
        row = QHBoxLayout()
        self.chars = label(name="muted")
        row.addWidget(self.chars)
        row.addStretch(1)
        row.addWidget(button("Copy field", "copy", lambda: app.copy(self.text.toPlainText())))
        right.addLayout(row)
        for index, field in enumerate(self.keys):
            self.names.addItem(QListWidgetItem())
            self.mark(index)
        opt = QDialogButtonBox.StandardButton
        buttons = QDialogButtonBox(opt.Close if self.readonly else opt.Ok | opt.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.text.textChanged.connect(self.edited)
        self.names.currentRowChanged.connect(self.show_field)
        self.names.setCurrentRow(self.keys.index(selected) if selected in self.keys else 0)
        if not self.readonly:
            self.text.setFocus()

    def mark(self, index):
        key = self.keys[index]
        present = bool(self.values.get(key))
        linked = key in self.wired
        item = self.names.item(index)
        prefix = "↳" if linked else ("●" if present else "○")
        item.setText(prefix + "  " + ST_FIELDS[key])
        item.setForeground(QColor(ACCENT if linked else "#eee" if present else "#aaa"))
        item.setToolTip(key)

    def show_field(self, index):
        if index < 0:
            return
        key = self.current = self.keys[index]
        self.heading.setText(ST_FIELDS[key])
        note = NOTES.get(key, "")
        if key in self.wired:
            note = (
                "Connected to " + self.wired[key] + ". Below is the fallback text. " + note
            ).strip()
        self.note.setText(note)
        self.note.setVisible(bool(note))
        value = self.values.get(key, "")
        self.text.blockSignals(True)
        self.text.setPlainText(value)
        self.text.blockSignals(False)
        self.chars.setText(f"{len(value):,} characters")

    def edited(self):
        if not self.readonly and self.current:
            value = self.text.toPlainText()
            self.values[self.current] = value
            self.chars.setText(f"{len(value):,} characters")
            self.mark(self.names.currentRow())

    def accept(self):
        if not self.readonly:
            try:
                card_data(self.values)
            except WorkflowError as exc:
                self.owner.notify(str(exc), True)
                QMessageBox.warning(self, "Check card fields", str(exc))
                return
        super().accept()


def edit_fields(app, key, selected=None):
    node = node_by_id(app.doc, key)
    dialog = FieldEditor(app, node, selected)
    if dialog.exec() and not dialog.readonly:
        app.patch(key, {"stFields": {k: v for k, v in dialog.values.items() if v}})
    dialog.deleteLater()
