"""Modal editors. User-supplied text is always shown as plain text."""

from __future__ import annotations

import base64
import logging
import os
from pathlib import Path

from PyQt6.QtCore import (
    QObject,
    QRunnable,
    Qt,
    QThreadPool,
    pyqtSignal,
)
from PyQt6.QtGui import QImageReader, QPixmap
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
    QMessageBox,
    QPlainTextEdit,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .horde import ANONYMOUS, horde_key
from .images import MAX_PNG_BYTES, decode, encode, fit_image
from .model import DEFAULT_GENERATION, HORDE_MODELS, TITLES, WorkflowError, size_links
from .remote import fetch_models
from .sizes import horde_pixels
from .visuals import button, label

log = logging.getLogger(__name__)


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
        self.field_body = QWidget()
        self.field_body.setObjectName("lite")
        self.fields.setContentsMargins(0, 0, 10, 0)
        self.field_body.setLayout(self.fields)
        self.scroller = QScrollArea()
        self.scroller.setWidgetResizable(True)
        self.scroller.setWidget(self.field_body)
        self.scroller.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.scroller.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.body.addWidget(self.scroller)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.Ok
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.body.addWidget(buttons)

    def exec(self):
        # Keep the title and OK/Cancel buttons fixed even at 800 × 600.
        screen = self.screen().availableGeometry()
        wanted = self.field_body.sizeHint()
        self.scroller.setMinimumHeight(min(74, wanted.height() + 2))
        w = min(screen.width() - 36, max(self.minimumWidth(), wanted.width() + 60))
        height = wanted.height() + (181 if self.body.count() > 3 else 127)
        self.resize(w, min(screen.height() - 78, height))
        return super().exec()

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
    dialog.resize(710, min(500, dialog.screen().availableGeometry().height() - 80))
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
        "Custom OpenAI-compatible chat completions only. Enter an HTTPS base URL or the full endpoint. Leave fields blank to use environment variables. The LLM key is session-only.",
    )
    fields = {"url": dialog.line("API URL", session.get("url", ""), 2048)}
    fields["url"].setPlaceholderText(
        "NODEWAY_API_URL" if os.getenv("NODEWAY_API_URL") else "https://api.example.com/v1"
    )
    for provider, name, variable in [
        ("Custom", "LLM API key", "NODEWAY_API_KEY"),
        ("Horde", "Stable Horde key", "STABLE_HORDE_API_KEY"),
    ]:
        field = dialog.line(name, session.get(provider, ""), 4000)
        field.setPlaceholderText(variable + (" (configured)" if os.getenv(variable) else ""))
        field.setEchoMode(QLineEdit.EchoMode.Password)
        fields[provider] = field
    notice = label(
        "The URL and Stable Horde key are stored locally in config/settings.json as plain text. "
        "Do not share this file. Without a Horde key, image requests are anonymous and shared with LAION.",
        name="hint",
    )
    notice.setWordWrap(True)
    dialog.fields.addRow(notice)
    if dialog.exec():
        return {k: f.text().strip() for k, f in fields.items()}


class ModelSignals(QObject):
    finished = pyqtSignal(list, str)


class ModelFetch(QRunnable):
    def __init__(self, credentials):
        super().__init__()
        self.settings = credentials.copy()
        self.signals = ModelSignals()

    def run(self):
        try:
            self.signals.finished.emit(fetch_models(self.settings), "")
        except WorkflowError as exc:
            log.error("Model list: %s", exc)
            self.signals.finished.emit([], str(exc))
        except Exception:
            log.exception("Unexpected model list failure")
            self.signals.finished.emit([], "Could not load models. Enter a model ID manually.")
        finally:
            self.settings.clear()


class ModelPicker(QWidget):
    def __init__(self, form, current, credentials):
        super().__init__(form)
        self.credentials = credentials
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        box.addLayout(row)
        self.combo = QComboBox()
        self.combo.setEditable(True)
        self.combo.setMinimumContentsLength(16)
        self.combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.combo.lineEdit().setMaxLength(200)
        self.combo.setCurrentText(current)
        self.fetch = button("Fetch models", "retry", self.start)
        row.addWidget(self.combo, 1)
        row.addWidget(self.fetch)
        self.status = label(name="muted")
        self.status.setWordWrap(True)
        self.status.hide()
        box.addWidget(self.status)

    def start(self):
        self.fetch.setEnabled(False)
        self.status.setText("Fetching available models...")
        self.status.show()
        job = ModelFetch(self.credentials)
        job.signals.finished.connect(self.loaded)
        QThreadPool.globalInstance().start(job)

    def loaded(self, ids, error):
        self.fetch.setEnabled(True)
        self.status.setText(error or f"{len(ids)} models available. Choose a model or enter an ID.")
        if ids:
            previous = self.combo.currentText()
            self.combo.clear()
            self.combo.addItems(ids)
            self.combo.setCurrentText(previous or ids[0])
            if self.isVisible():
                self.combo.showPopup()


def request_settings(owner, node):
    form = Form(
        owner,
        "Chat completion",
        "Custom OpenAI-compatible API. Enter a model ID or fetch the list from the URL in API settings. Leave unsupported sampling options on Default.",
    )
    model = ModelPicker(form, node["model"], owner.credentials)
    form.fields.addRow("Model ID", model)
    tokens = QSpinBox()
    tokens.setRange(0, 1000000)
    tokens.setSpecialValueText("Default")
    tokens.setValue(node.get("maxTokens", 0))
    form.fields.addRow("Max tokens", tokens)
    completion_tokens = QCheckBox("Use max_completion_tokens")
    completion_tokens.setChecked(node.get("completionTokens", False))
    form.fields.addRow("Token field", completion_tokens)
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
        patch = {
            "provider": "Custom",
            "model": model.combo.currentText().strip(),
            "maxTokens": tokens.value() or None,
            "completionTokens": completion_tokens.isChecked(),
            "effort": effort.currentText() if effort.currentIndex() else None,
            "jsonMode": json_mode.isChecked(),
        }
        for key, box in sampling.items():
            patch[key] = box.value() if box.value() >= 0 else None
        return patch


def generation_settings(owner, node):
    anon = horde_key(owner.credentials) == ANONYMOUS
    form = Form(
        owner,
        TITLES[node["kind"]] + " / Stable Horde",
        HORDE_MODELS[node["kind"]] + "   |   er_sde / simple\n"
        "Defaults target no upfront kudos. Availability and costs depend on the Horde. "
        + (
            "Anonymous generations are always shared with LAION."
            if anon
            else "Your configured Horde key will be used."
        ),
    )
    defaults = DEFAULT_GENERATION
    cfg = {**defaults, **node}
    wired = size_links(owner.doc, node)
    form.fields.setSpacing(8)
    form.body.setSpacing(10)
    fields = {}
    for key, title, lo, hi, step in [
        ("width", "Width", 64, 3072, 64),
        ("height", "Height", 64, 3072, 64),
        ("steps", "Steps", 1, 500, 1),
        ("cfg", "Guidance (CFG)", 0, 100, 0.1),
    ]:
        control = QDoubleSpinBox() if key == "cfg" else QSpinBox()
        control.setRange(lo, hi)
        control.setSingleStep(step)
        control.setValue(cfg[key])
        if key in wired:
            control.setValue(horde_pixels(wired[key]))
            control.setEnabled(False)
            title += " (wired)"
        form.fields.addRow(title, control)
        fields[key] = control
    seed = form.line("Seed", cfg["seed"], 128)
    seed.setPlaceholderText("Random")
    options = {}
    for key, title in [
        ("downgrade", "Allow size / step reduction if needed"),
        ("replaceUnsafe", "Replace unsafe words"),
        ("shared", "Share with LAION"),
        ("trusted", "Trusted workers only"),
        ("slow", "Allow slow workers"),
        ("extraSlow", "Allow extra slow workers"),
    ]:
        toggle = QCheckBox(title)
        toggle.setChecked(cfg[key])
        form.fields.addRow(toggle)
        options[key] = toggle
    options["slow"].toggled.connect(options["extraSlow"].setEnabled)
    options["extraSlow"].setEnabled(cfg["slow"])

    def reset():
        seed.clear()
        for key, box in fields.items():
            if key not in wired:
                box.setValue(defaults[key])
        for key, toggle in options.items():
            toggle.setChecked(defaults[key])

    form.fields.addRow(button("Restore defaults", "retry", reset))
    if form.exec():
        result = {key: box.value() for key, box in fields.items()}
        result.update({k: v.isChecked() for k, v in options.items()})
        result["seed"] = seed.text().strip()
        for key in ("width", "height"):
            result[key] = cfg[key] if key in wired else horde_pixels(result[key])
        return result


def post_settings(owner, node):
    form = Form(
        owner,
        "Post-history message",
        "Appended after the active messages, before any User input. "
        "A connected Post input overrides this text. This message is never saved as a chat turn.",
    )
    role = QComboBox()
    role.addItems(["user", "system"])
    role.setCurrentText(node.get("postRole", "user"))
    form.fields.addRow("Role", role)
    field = QPlainTextEdit(node.get("postMessage", ""))
    field.setPlaceholderText("Optional instruction or follow-up")
    form.fields.addRow("Message", field)
    if form.exec():
        return {"postRole": role.currentText(), "postMessage": field.toPlainText()}


def edit_message(owner, value):
    form = Form(owner, "Edit message")
    form.resize(610, 380)
    text = QPlainTextEdit(value)
    form.fields.addRow(text)
    if form.exec() and text.toPlainText().strip():
        return text.toPlainText().strip()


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


def image_data(owner, clipboard=False, node=None):
    if clipboard:
        image = QApplication.clipboard().image()
    else:
        path = str(owner.store.root) if hasattr(owner, "store") else ""
        filename, _ = QFileDialog.getOpenFileName(
            owner,
            "Choose an image",
            path,
            "Images (*.png *.jpg *.jpeg *.gif *.webp *.bmp)",
            options=QFileDialog.Option.ReadOnly,
        )
        if not filename:
            return None
        if node and node["kind"] == "image" and Path(filename).suffix.lower() == ".png":
            # A non-resized image wire can be a card input. Preserve its tEXt
            # chunks instead of letting Qt change the text compression format.
            try:
                with Path(filename).open("rb") as src:
                    raw = src.read(MAX_PNG_BYTES + 1)
            except OSError:
                raise WorkflowError("Could not open that image file.") from None
            if len(raw) <= MAX_PNG_BYTES and b"tEXt" in raw:
                value = "data:image/png;base64," + base64.b64encode(raw).decode("ascii")
                decode(value)
                return value
        reader = QImageReader(filename)
        reader.setAutoTransform(True)
        image = reader.read()
    if image.isNull():
        raise WorkflowError("No readable image was found.")
    try:
        return encode(image)
    except WorkflowError:
        if not node or node["kind"] != "image" or not node.get("resize"):
            raise
        # An oversized clipboard bitmap can still be used without writing a sidecar.
        scaled = fit_image(image, node)
        if scaled is image:
            raise
        data = encode(scaled)
        question = (
            f"The source is too large to embed. Keep only a {scaled.width()} × {scaled.height()} "
            "copy in this workflow? The original file will not change."
        )
        if (
            QMessageBox.question(owner, "Embed smaller copy", question)
            == QMessageBox.StandardButton.Yes
        ):
            return data
        return None


def image_pixmap(data):
    if data:
        try:
            return QPixmap.fromImage(decode(data))
        except WorkflowError:
            log.warning("Cannot decode image preview")
    return QPixmap()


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
