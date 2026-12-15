"""Modal editors. User-supplied text is always shown as plain text."""

from __future__ import annotations

import base64
import os

from PyQt6.QtCore import Qt, QByteArray, QBuffer, QIODevice
from PyQt6.QtGui import QPixmap, QImage
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QPlainTextEdit,
    QSpinBox,
    QVBoxLayout,
)

from .model import PROVIDERS, WorkflowError
from .visuals import button, label


class Form(QDialog):
    def __init__(self, owner, title, note=""):
        super().__init__(owner)
        self.setWindowTitle(title)
        self.setMinimumWidth(465)
        self.body = QVBoxLayout(self)
        self.body.setSpacing(14)
        self.body.setContentsMargins(20, 20, 20, 20)
        self.body.addWidget(label(title, name="title"))
        if note:
            hint = label(note, name="hint")
            hint.setWordWrap(True)
            self.body.addWidget(hint)
        self.fields = QFormLayout()
        self.fields.setSpacing(12)
        self.fields.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.body.addLayout(self.fields)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.Ok
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.body.addWidget(buttons)

    def line(self, title, value, limit=80):
        field = QLineEdit(value)
        field.setMaxLength(limit)
        field.selectAll()
        self.fields.addRow(title, field)
        return field


def ask(owner, title, initial, caption="Name", limit=80, hint="", allow_empty=False):
    dialog = Form(owner, title, hint)
    field = dialog.line(caption, initial, limit)
    field.setFocus()
    if dialog.exec():
        if allow_empty:
            return field.text()
        if field.text().strip():
            return field.text().strip()
    return None


def show_text(owner, title, value):
    dialog = QDialog(owner)
    dialog.setWindowTitle(title)
    dialog.resize(720, 500)
    body = QVBoxLayout(dialog)
    field = QPlainTextEdit()
    field.setPlainText(value)
    field.setReadOnly(True)
    body.addWidget(field)
    controls = QHBoxLayout()
    controls.addWidget(button("Copy", "copy", lambda: QApplication.clipboard().setText(value)))
    controls.addStretch()
    controls.addWidget(button("Close", callback=dialog.accept))
    body.addLayout(controls)
    dialog.exec()


def api_settings(owner, session):
    dialog = Form(
        owner,
        "API settings",
        "Keys stay in memory until you close NodeWay. Leave a field empty to use the corresponding environment variable. A custom endpoint must implement HTTPS chat completions.",
    )
    fields = {}
    for provider, (_, _, variable) in PROVIDERS.items():
        field = dialog.line(provider, session.get(provider, ""), 4000)
        field.setPlaceholderText(variable + (" · configured" if os.getenv(variable) else ""))
        field.setEchoMode(QLineEdit.EchoMode.Password)
        fields[provider] = field
    fields["url"] = dialog.line("Custom URL", session.get("url", ""), 2048)
    fields["url"].setPlaceholderText("https://…/v1/chat/completions")
    if dialog.exec():
        return {k: f.text().strip() for k, f in fields.items()}
    return session


def request_settings(owner, node):
    form = Form(
        owner,
        "Chat completion",
        "Use a model available from your provider. Set API keys under API settings. Leave sampling options on Default for models that do not accept them.",
    )
    provider = QComboBox()
    provider.addItems(PROVIDERS.keys())
    provider.setCurrentText(node["provider"])
    form.fields.addRow("Provider", provider)
    model = form.line("Model ID", node["model"], 200)
    provider.currentTextChanged.connect(lambda name: model.setText(PROVIDERS[name][1]))
    tokens = QSpinBox()
    tokens.setRange(0, 1000000)
    tokens.setSpecialValueText("Default")
    tokens.setValue(node.get("maxTokens", 0))
    form.fields.addRow("Max tokens", tokens)
    sampling = {}
    for name, title, upper in [("temperature", "Temperature", 2), ("topP", "Top P", 1)]:
        box = QDoubleSpinBox()
        box.setRange(-0.05, upper)
        box.setSingleStep(0.05)
        box.setSpecialValueText("Default")
        box.setValue(node.get(name, -0.05))
        form.fields.addRow(title, box)
        sampling[name] = box
    effort = QComboBox()
    effort.addItems(["Default", "none", "low", "medium", "high"])
    effort.setCurrentText(node.get("effort") or "Default")
    form.fields.addRow("Reasoning effort", effort)
    json_mode = QCheckBox("Request JSON object")
    json_mode.setChecked(node.get("jsonMode", False))
    form.fields.addRow("Response format", json_mode)
    if form.exec():
        patch = dict(
            provider=provider.currentText(),
            model=model.text().strip(),
            maxTokens=tokens.value() or None,
            effort=effort.currentText() if effort.currentIndex() else None,
            jsonMode=json_mode.isChecked(),
        )
        for key, box in sampling.items():
            patch[key] = box.value() if box.value() >= 0 else None
        return patch


def row_settings(owner, row, name, index, count):
    form = Form(
        owner,
        "Combine input",
        "Set the order and any text to insert before or after this input. Line breaks are preserved.",
    )
    form.fields.addRow("Source", label(name))
    position = QSpinBox()
    position.setRange(1, count)
    position.setValue(index + 1)
    form.fields.addRow("Position", position)
    prefix, postfix = QPlainTextEdit(), QPlainTextEdit()
    for caption, field in [("prefix", prefix), ("postfix", postfix)]:
        field.setPlainText(row[caption])
        field.setFixedHeight(76)
        form.fields.addRow(caption.title(), field)
    remove = QCheckBox("Remove this input and its connection")
    remove.setEnabled(count > 1)
    form.fields.addRow(remove)
    if form.exec():
        return (
            position.value() - 1,
            {**row, "prefix": prefix.toPlainText(), "postfix": postfix.toPlainText()},
            remove.isChecked(),
        )


def image_data(owner, clipboard=False):
    if clipboard:
        image = QApplication.clipboard().image()
    else:
        filename, _ = QFileDialog.getOpenFileName(
            owner, "Choose an image", "", "Images (*.png *.jpg *.jpeg *.gif *.webp *.bmp)"
        )
        if not filename:
            return None
        image = QImage(filename)
    if image.isNull():
        raise WorkflowError("No readable image was found.")
    buf = QByteArray()
    stream = QBuffer(buf)
    stream.open(QIODevice.OpenModeFlag.WriteOnly)
    if not image.save(stream, "PNG") or len(buf) > 9_000_000:
        raise WorkflowError("Choose a smaller image (up to 9 MB as PNG).")
    stream.close()
    return "data:image/png;base64," + bytes(buf.toBase64()).decode("ascii")


def image_pixmap(data):
    pix = QPixmap()
    if data:
        pix.loadFromData(base64.b64decode(data.split(",", 1)[1]))
    return pix


def fullscreen(owner, pix):
    view = QDialog(owner)
    view.setWindowTitle("Image preview")
    view.setStyleSheet("background:#101010")
    body = QVBoxLayout(view)
    canvas = label()
    canvas.setAlignment(Qt.AlignmentFlag.AlignCenter)
    screen = owner.screen().size()
    canvas.setPixmap(
        pix.scaled(
            screen.width() - 60,
            screen.height() - 100,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
    )
    body.addWidget(canvas, 1)
    body.addWidget(button("Close  (Esc)", callback=view.accept))
    view.showFullScreen()
    view.exec()
