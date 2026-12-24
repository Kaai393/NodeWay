"""Modal editors. User-supplied text is always shown as plain text."""

from __future__ import annotations

import logging
import os
import re
from pathlib import Path

from PyQt6.QtCore import (
    QEvent,
    QObject,
    QRunnable,
    Qt,
    QThreadPool,
    pyqtSignal,
)
from PyQt6.QtGui import QImageReader, QKeySequence, QPixmap, QShortcut
from PyQt6.QtWidgets import (
    QAbstractSpinBox,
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
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .horde import (
    ANONYMOUS,
    SAMPLERS,
    SCHEDULER,
    fetch_samplers,
    fetch_workers,
    horde_key,
)
from .images import MAX_PNG_BYTES, copy_pixels, data_url, decode, encode, fit_image
from .model import (
    DEFAULT_SAMPLER,
    HORDE_MODELS,
    IMAGE_RULES,
    SEPARATORS,
    SPLIT_SEPARATORS,
    TITLES,
    VISION_PORTS,
    WorkflowError,
    generation_defaults,
    incoming,
    min_image_count,
    search_nodes as content_search,
    size_links,
)
from .remote import fetch_models
from .sampling import COMMON, EXTENSIONS, TEXT_ONLY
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
        for field in self.field_body.findChildren((QAbstractSpinBox, QComboBox)):
            field.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            field.installEventFilter(self)
        screen = self.screen().availableGeometry()
        wanted = self.field_body.sizeHint()
        self.scroller.setMinimumHeight(min(74, wanted.height() + 2))
        w = min(screen.width() - 36, max(self.minimumWidth(), wanted.width() + 60))
        height = wanted.height() + (181 if self.body.count() > 3 else 127)
        self.resize(w, min(screen.height() - 78, height))
        return super().exec()

    def eventFilter(self, field, event):
        # Scrolling a long form must not change a sampler or token budget in passing.
        if event.type() == QEvent.Type.Wheel and not field.hasFocus():
            event.ignore()
            return True
        return super().eventFilter(field, event)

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


def search_nodes(owner, doc):
    """List the nodes that carry a piece of text; the pick is centered.

    The match is plain text across every content field — inputs, patterns,
    separators, prompts, tags, banks and labels — plus the node kind, so a
    query can find every request at once. An empty query lists the whole
    graph as an index. Returns the chosen node id, or None.
    """
    dialog = QDialog(owner)
    dialog.setWindowTitle("Search nodes")
    dialog.setMinimumWidth(540)
    body = QVBoxLayout(dialog)
    body.setSpacing(12)
    body.setContentsMargins(20, 20, 20, 16)
    body.addWidget(label("Search nodes", name="title"))
    hint = label(
        "Type to filter every node by the text it carries. Enter or "
        "double-click centers a match; Esc closes.",
        name="hint",
    )
    hint.setWordWrap(True)
    body.addWidget(hint)
    term = QLineEdit()
    term.setAccessibleName("Node search")
    term.setPlaceholderText("mood, pattern, bank, llm…")
    body.addWidget(term)
    listing = QListWidget()
    listing.setAccessibleName("Matching nodes")
    listing.setMinimumHeight(220)
    listing.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerItem)
    body.addWidget(listing, 1)
    count = label("", name="muted")
    body.addWidget(count)

    def refresh():
        query = term.text()
        hits = content_search(doc, query)
        listing.clear()
        for hit in hits:
            title = TITLES[hit["kind"]]
            name = title if hit["label"] == title else f"{title} · {hit['label']}"
            if hit["preview"]:
                where = hit["field"].replace("jsonPath", "key path")
                name += f"   —   {where}: {hit['preview']}"
            item = QListWidgetItem(name)
            item.setData(Qt.ItemDataRole.UserRole, hit["id"])
            listing.addItem(item)
        if hits:
            listing.setCurrentRow(0)
        total = len(doc["nodes"])
        count.setText(f"{len(hits)} of {total} nodes" if query.strip() else f"{total} nodes")

    def chosen():
        item = listing.currentItem()
        if item:
            dialog.done(item.data(Qt.ItemDataRole.UserRole))

    term.textChanged.connect(refresh)
    term.returnPressed.connect(chosen)
    listing.itemActivated.connect(lambda _item: chosen())
    listing.itemDoubleClicked.connect(lambda _item: chosen())
    buttons = QDialogButtonBox(
        QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
    )
    buttons.accepted.connect(chosen)
    buttons.rejected.connect(dialog.reject)
    body.addWidget(buttons)
    refresh()
    term.setFocus()
    screen = dialog.screen().availableGeometry()
    dialog.resize(min(620, screen.width() - 36), min(470, screen.height() - 90))
    return dialog.exec() or None


def api_settings(owner, session):
    dialog = Form(
        owner,
        "API settings",
        "OpenAI-compatible chat and text completions. Enter an HTTPS base URL or either full "
        "endpoint. Leave fields blank to use environment variables. The LLM key is session-only.",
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


class CatalogSignals(QObject):
    finished = pyqtSignal(list, str)


class CatalogFetch(QRunnable):
    def __init__(self, loader, *args):
        super().__init__()
        self.loader, self.args = loader, args
        self.signals = CatalogSignals()

    def run(self):
        try:
            self.signals.finished.emit(self.loader(*self.args), "")
        except WorkflowError as exc:
            log.error("Catalog: %s", exc)
            self.signals.finished.emit([], str(exc))
        except Exception as exc:
            log.error("Unexpected catalog failure (%s)", type(exc).__name__)
            self.signals.finished.emit([], "Could not load the list. Kept existing choices.")
        finally:
            self.args = ()


class WorkerCheck(QWidget):
    def __init__(self, kind):
        super().__init__()
        self.model = HORDE_MODELS[kind]
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.check = button(
            "Check workers",
            "retry",
            self.start,
            tip="Public availability only. No prompt or API key is sent.",
        )
        self.check.setAutoDefault(False)
        self.status = label("Availability varies.", name="hint")
        self.status.setWordWrap(True)
        row.addWidget(self.check)
        row.addWidget(self.status, 1)

    def start(self):
        self.check.setEnabled(False)
        self.status.setText("Checking...")
        job = CatalogFetch(fetch_workers)
        job.signals.finished.connect(self.loaded)
        QThreadPool.globalInstance().start(job)

    def loaded(self, rows, error):
        self.check.setEnabled(True)
        count = dict(rows).get(self.model)
        if error:
            text = "Unavailable. See Logs."
        elif count is None:
            text = "Not listed right now."
        elif not count:
            text = "No workers online. Try later."
        else:
            text = f"{count} worker{'s' if count != 1 else ''} online."
        self.status.setText(text)
        self.status.setToolTip(
            error or "Current count only. Individual settings can limit matching."
        )


class CatalogPicker(QWidget):
    def __init__(self, form, subject):
        super().__init__(form)
        self.subject = subject
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        box.addLayout(row)
        self.combo = QComboBox()
        self.combo.setAccessibleName(subject.title())
        self.combo.setMinimumContentsLength(16)
        self.combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.fetch = button("Fetch " + subject, "retry", self.start)
        row.addWidget(self.combo, 1)
        row.addWidget(self.fetch)
        self.status = label(name="muted")
        self.status.setWordWrap(True)
        self.status.hide()
        box.addWidget(self.status)

    def start(self):
        self.fetch.setEnabled(False)
        self.status.setText(f"Fetching {self.subject}...")
        self.status.show()
        job = self.new_job()
        job.signals.finished.connect(self.loaded)
        QThreadPool.globalInstance().start(job)

    def loaded(self, ids, error):
        self.fetch.setEnabled(True)
        self.status.setText(error or f"Loaded {len(ids)} {self.subject}.")
        if ids:
            self.replace_choices(ids)
            if self.isVisible():
                self.combo.showPopup()


class ModelPicker(CatalogPicker):
    def __init__(self, form, current, credentials):
        super().__init__(form, "models")
        self.credentials = credentials
        self.combo.setEditable(True)
        self.combo.lineEdit().setMaxLength(200)
        self.combo.lineEdit().setPlaceholderText("Enter model ID")
        self.combo.setCurrentText(current)

    def new_job(self):
        return CatalogFetch(fetch_models, self.credentials.copy())

    def replace_choices(self, ids):
        previous = self.combo.currentText()
        self.combo.clear()
        self.combo.addItems(ids)
        self.combo.setCurrentText(previous or ids[0])


class SamplerPicker(CatalogPicker):
    def __init__(self, form, current):
        super().__init__(form, "samplers")
        self.combo.setMaxVisibleItems(10)
        self.combo.setToolTip("Use the recommended default or override it for this request only.")
        self.replace_choices(SAMPLERS, current)

    def new_job(self):
        return CatalogFetch(fetch_samplers)

    def replace_choices(self, ids, current=None):
        if current is None:
            current = self.combo.currentData()
        self.combo.clear()
        self.combo.addItem(f"Default ({DEFAULT_SAMPLER})", "")
        if current and current not in ids:
            self.combo.addItem(current + " (saved)", current)
        for sampler in ids:
            self.combo.addItem(sampler, sampler)
        self.combo.setCurrentIndex(self.combo.findData(current))


def sampling_controls(form, node, params, controls):
    for param in params:
        box = QSpinBox() if isinstance(param.step, int) else QDoubleSpinBox()
        if isinstance(box, QDoubleSpinBox):
            box.setDecimals(3)
        box.setAccessibleName(param.title)
        default = param.minimum - param.step
        box.setRange(default, param.maximum)
        box.setSingleStep(param.step)
        box.setSpecialValueText("Default")
        box.setValue(node.get(param.field, default))
        form.fields.addRow(param.title, box)
        controls[param] = box


def parse_stops(text):
    escapes = {"n": "\n", "r": "\r", "\\": "\\"}
    stops = [
        re.sub(r"\\([nr\\])", lambda m: escapes[m[1]], line) for line in text.split("\n") if line
    ]
    if len(stops) > 4 or any(len(s) > 1024 or "\0" in s for s in stops):
        raise WorkflowError("Use up to 4 stop sequences of at most 1,024 characters each.")
    return stops


def stop_lines(stops):
    return "\n".join(
        s.replace("\\", "\\\\").replace("\n", "\\n").replace("\r", "\\r") for s in stops
    )


def request_settings(owner, node):
    text_mode = node["kind"] == "text_completion"
    form = Form(
        owner,
        "Text completion" if text_mode else "Chat completion",
        "Raw prompt via /completions. Best of can multiply token charges. Leave unsupported options on Default."
        if text_mode
        else "Messages via /chat/completions. Prefill adds a final assistant message. "
        "Use it only with a model that supports continuation.",
    )
    form.fields.setSpacing(8)
    form.body.setSpacing(10)
    model = ModelPicker(form, node["model"], owner.credentials)
    form.fields.addRow("Model ID", model)
    if not text_mode:
        count = QSpinBox()
        count.setAccessibleName("Image inputs")
        count.setRange(min_image_count(owner.doc, node), len(VISION_PORTS))
        count.setValue(node.get("imageCount", 1))
        count.setToolTip("Up to five. Disconnect the last image to remove its socket.")
        position = QComboBox()
        position.setAccessibleName("Image placement")
        position.addItems(["After user text", "Before user text"])
        position.setCurrentIndex(int(node.get("imagesFirst", False)))
        vision = QHBoxLayout()
        vision.addWidget(count)
        vision.addWidget(position, 1)
        form.fields.addRow("Image inputs", vision)
        image_rule = QComboBox()
        image_rule.setAccessibleName("Image check")
        image_rule.addItems(
            ["Allow empty inputs", "Use every image input", "Use different images in every input"]
        )
        image_rule.setCurrentIndex(IMAGE_RULES.index(node.get("imageRule", "optional")))
        image_rule.setToolTip(
            "Stop before sending if this request does not have the selected images."
        )
        form.fields.addRow("Image check", image_rule)
    option = "suffix" if text_mode else "prefill"
    tail = QPlainTextEdit(node.get(option, ""))
    tail.setFixedHeight(78)
    tail.setAccessibleName(option.title())
    tail.setPlaceholderText(
        "Optional insertion suffix" if text_mode else "Optional assistant prefix"
    )
    wired = incoming(owner.doc, node, option)
    form.fields.addRow(option.title() + (" (wired)" if wired else ""), tail)
    if wired:
        form.fields.addRow(label("The connected input overrides this local value.", name="hint"))
    system_field = None
    if not text_mode:
        system_field = QPlainTextEdit(node.get("system", ""))
        system_field.setFixedHeight(78)
        system_field.setAccessibleName("System prompt")
        system_field.setPlaceholderText("Optional local system prompt")
        wired_system = incoming(owner.doc, node, "system")
        form.fields.addRow("System" + (" (wired)" if wired_system else ""), system_field)
        if wired_system:
            form.fields.addRow(
                label("The connected input overrides this local value.", name="hint")
            )
    sampling = {}
    sampling_controls(form, node, COMMON, sampling)
    if text_mode:
        sampling_controls(form, node, TEXT_ONLY, sampling)
        seed = form.line("Seed", str(node.get("completionSeed", "")), 20)
        seed.setAccessibleName("Completion seed")
        seed.setPlaceholderText("Default")
        stops = QPlainTextEdit(stop_lines(node.get("stop", [])))
        stops.setAccessibleName("Stop sequences")
        stops.setFixedHeight(96)
        stops.setPlaceholderText("Up to 4, one per line. Use \\n for a line break.")
        form.fields.addRow("Stop sequences", stops)
        echo = QCheckBox("Include the prompt in the returned text")
        echo.setChecked(node.get("echo", False))
        form.fields.addRow("Echo", echo)
        form.fields.addRow(label("Provider extensions (optional)", name="eyebrow"))
        sampling_controls(form, node, EXTENSIONS, sampling)
    else:
        completion_tokens = QCheckBox("Use max_completion_tokens")
        completion_tokens.setChecked(node.get("completionTokens", False))
        form.fields.addRow("Token field", completion_tokens)
        effort = QComboBox()
        effort.addItems(["Default", "none", "low", "medium", "high"])
        effort.setCurrentText(node.get("effort") or "Default")
        form.fields.addRow("Reasoning effort", effort)
        json_mode = QCheckBox("Request JSON object")
        json_mode.setChecked(node.get("jsonMode", False))
        form.fields.addRow("Response format", json_mode)
        stops = QPlainTextEdit(stop_lines(node.get("stop", [])))
        stops.setAccessibleName("Stop sequences")
        stops.setFixedHeight(96)
        stops.setPlaceholderText("Up to 4, one per line. Use \\n for a line break.")
        stops.setToolTip("The reply stops before any of these texts and they are not printed.")
        form.fields.addRow("Stop sequences", stops)
        seed = form.line("Request seed", str(node.get("requestSeed", "")), 20)
        seed.setAccessibleName("Request seed")
        seed.setPlaceholderText("Default")
        seed.setToolTip(
            "A signed 64-bit integer. The same seed, prompt and settings tend to "
            "produce the same reply on models that support seeding."
        )
        form.fields.addRow("Seed", seed)
    while form.exec():
        ending = tail.toPlainText()
        patch = {
            "provider": "Custom",
            "model": model.combo.currentText().strip(),
            option: ending or None,
        }
        if len(ending) > 2_000_000 or "\0" in ending:
            QMessageBox.warning(
                owner, option.title(), "Use up to two million characters, without NUL."
            )
            continue
        if system_field is not None:
            local_system = system_field.toPlainText()
            if len(local_system) > 2_000_000 or "\0" in local_system:
                QMessageBox.warning(
                    owner, "System", "Use up to two million characters, without NUL."
                )
                continue
            patch["system"] = local_system or None
        for param, box in sampling.items():
            patch[param.field] = box.value() if param.accepts(box.value()) else None
        if text_mode:
            raw_seed = seed.text().strip()
            if raw_seed and (
                not re.fullmatch(r"-?[0-9]+", raw_seed) or not -(2**63) <= int(raw_seed) < 2**63
            ):
                QMessageBox.warning(
                    owner, "Seed", "Use a signed 64-bit integer or leave the seed blank."
                )
                continue
            try:
                patch["stop"] = parse_stops(stops.toPlainText()) or None
            except WorkflowError as exc:
                QMessageBox.warning(owner, "Stop sequences", str(exc))
                continue
            patch.update(completionSeed=int(raw_seed) if raw_seed else None, echo=echo.isChecked())
        else:
            raw_seed = seed.text().strip()
            if raw_seed and (
                not re.fullmatch(r"-?[0-9]+", raw_seed) or not -(2**63) <= int(raw_seed) < 2**63
            ):
                QMessageBox.warning(
                    owner, "Seed", "Use a signed 64-bit integer or leave the seed blank."
                )
                continue
            patch.update(
                imageCount=count.value(),
                imagesFirst=bool(position.currentIndex()),
                imageRule=IMAGE_RULES[image_rule.currentIndex()]
                if image_rule.currentIndex()
                else None,
                completionTokens=completion_tokens.isChecked(),
                effort=effort.currentText() if effort.currentIndex() else None,
                jsonMode=json_mode.isChecked(),
                requestSeed=int(raw_seed) if raw_seed else None,
            )
            try:
                patch["stop"] = parse_stops(stops.toPlainText()) or None
            except WorkflowError as exc:
                QMessageBox.warning(owner, "Stop sequences", str(exc))
                continue
        form.deleteLater()
        return patch
    form.deleteLater()


def generation_settings(owner, node):
    anon = horde_key(owner.credentials) == ANONYMOUS
    defaults = generation_defaults(node["kind"])
    steps = {"anima": "8 to 12", "krea": "8", "moss": "25 to 50"}[node["kind"]]
    form = Form(
        owner,
        TITLES[node["kind"]] + " / Stable Horde",
        HORDE_MODELS[node["kind"]] + "\n"
        f"Recommended: {DEFAULT_SAMPLER} / {SCHEDULER}, {steps} steps, CFG {defaults['cfg']:g}. "
        + (
            "No key configured. Anonymous generations are always shared."
            if anon
            else "Anonymous mode skips your key and always shares the generation."
        ),
    )
    cfg = {**defaults, **node}
    wired = size_links(owner.doc, node)
    form.fields.setSpacing(8)
    form.body.setSpacing(10)
    form.fields.addRow("Availability", WorkerCheck(node["kind"]))
    sampler = SamplerPicker(form, cfg["sampler"])
    form.fields.addRow("Sampler", sampler)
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
        ("writeMetadata", "Write prompts and settings to PNG (Automatic1111)"),
        ("useAnonymous", "Use anonymous queue (no account kudos, shared)"),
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

    def update_sharing():
        public = anon or options["useAnonymous"].isChecked()
        options["shared"].setEnabled(not public)
        options["shared"].setText("Shared automatically" if public else "Share with LAION")

    options["useAnonymous"].toggled.connect(update_sharing)
    update_sharing()

    def reset():
        seed.clear()
        sampler.combo.setCurrentIndex(0)
        for key, box in fields.items():
            if key not in wired:
                box.setValue(defaults[key])
        for key, toggle in options.items():
            toggle.setChecked(defaults[key])

    form.fields.addRow(button("Restore defaults", "retry", reset))
    accepted = form.exec()
    form.deleteLater()
    if accepted:
        result = {key: box.value() for key, box in fields.items()}
        result.update({k: v.isChecked() for k, v in options.items()})
        result["seed"] = seed.text().strip()
        result["sampler"] = sampler.combo.currentData()
        for key in ("width", "height"):
            result[key] = cfg[key] if key in wired else horde_pixels(result[key])
        return result


def post_settings(owner, node):
    form = Form(
        owner,
        "Chat History",
        "A turn begins with a user message. The limit includes the current turn and never deletes saved messages. Post is appended after history; a wire overrides the local text.",
    )
    limit = QSpinBox()
    limit.setRange(0, 5000)
    limit.setSpecialValueText("All turns")
    limit.setValue(node.get("historyLimit", 0))
    limit.setAccessibleName("Recent user turns")
    form.fields.addRow("Recent turns", limit)
    role = QComboBox()
    role.addItems(["user", "system"])
    role.setCurrentText(node.get("postRole", "user"))
    form.fields.addRow("Role", role)
    field = QPlainTextEdit(node.get("postMessage", ""))
    field.setPlaceholderText("Optional instruction or follow-up")
    form.fields.addRow("Message", field)
    if form.exec():
        return {
            "postRole": role.currentText(),
            "postMessage": field.toPlainText(),
            "historyLimit": limit.value() or None,
        }


def edit_message(owner, value):
    form = Form(owner, "Edit message")
    form.resize(610, 380)
    text = QPlainTextEdit(value)
    form.fields.addRow(text)
    if form.exec() and text.toPlainText().strip():
        return text.toPlainText().strip()


def replace_settings(owner, node):
    form = Form(
        owner,
        "Replace Text",
        "Swap every occurrence in the connected text. Literal mode finds exactly what you type. "
        "Regex supports classes and group references such as \\1 in the replacement.",
    )
    pattern = QPlainTextEdit(node.get("pattern", ""))
    pattern.setAccessibleName("Search for")
    pattern.setFixedHeight(72)
    pattern.setPlaceholderText("Search for…")
    form.fields.addRow("Search for", pattern)
    replacement = QPlainTextEdit(node.get("replacement", ""))
    replacement.setAccessibleName("Replace with")
    replacement.setFixedHeight(72)
    replacement.setPlaceholderText("Replace with…")
    form.fields.addRow("Replace with", replacement)
    regex = QCheckBox("Regular expression")
    regex.setChecked(node.get("isRegex", False))
    form.fields.addRow(regex)
    icase = QCheckBox("Ignore case")
    icase.setChecked(node.get("ignoreCase", False))
    form.fields.addRow(icase)
    lines = QCheckBox("Line boundaries (^ and $)")
    lines.setChecked(node.get("multiline", False))
    lines.setToolTip("Match ^ and $ at every line start and end, not only the whole text.")
    form.fields.addRow(lines)
    if form.exec():
        return {
            "pattern": pattern.toPlainText(),
            "replacement": replacement.toPlainText(),
            "isRegex": regex.isChecked(),
            "ignoreCase": icase.isChecked(),
            "multiline": lines.isChecked(),
        }


def extract_settings(owner, node):
    form = Form(
        owner,
        "Extract Matches",
        "Collect every match from the connected text and join it with a separator. "
        "A capture group needs a regular expression pattern.",
    )
    pattern = QPlainTextEdit(node.get("pattern", ""))
    pattern.setAccessibleName("Search for")
    pattern.setFixedHeight(72)
    pattern.setPlaceholderText("Search for…")
    form.fields.addRow("Search for", pattern)
    regex = QCheckBox("Regular expression")
    regex.setChecked(node.get("isRegex", False))
    form.fields.addRow(regex)
    icase = QCheckBox("Ignore case")
    icase.setChecked(node.get("ignoreCase", False))
    form.fields.addRow(icase)
    lines = QCheckBox("Line boundaries (^ and $)")
    lines.setChecked(node.get("multiline", False))
    lines.setToolTip("Match ^ and $ at every line start and end, not only the whole text.")
    form.fields.addRow(lines)
    value = node.get("separator", "\n")
    separator = QComboBox()
    separator.setAccessibleName("Separator")
    separator.addItems([*SEPARATORS, "Custom…"])
    separator.setCurrentText(next((k for k, v in SEPARATORS.items() if v == value), "Custom…"))
    separator.textActivated.connect(lambda text: _pick_separator(owner, separator, text, value))
    form.fields.addRow("Separator", separator)
    group = QSpinBox()
    group.setAccessibleName("Capture group")
    group.setRange(0, 9)
    group.setValue(node.get("capture", 0))
    group.setToolTip("0 keeps the whole match. Capture groups need a regular expression pattern.")
    form.fields.addRow("Capture group", group)
    if form.exec():
        custom = separator.property("custom")
        chosen = (
            custom
            if custom is not None
            else SEPARATORS.get(separator.currentText(), node.get("separator", "\n"))
        )
        return {
            "pattern": pattern.toPlainText(),
            "isRegex": regex.isChecked(),
            "ignoreCase": icase.isChecked(),
            "multiline": lines.isChecked(),
            "separator": chosen,
            "capture": group.value(),
        }


def sort_settings(owner, node):
    form = Form(
        owner,
        "Sort Lines",
        "Reorder whole lines of the connected text. Unique keeps the first copy of "
        "each line before sorting. Ignore case compares letters without changing them. "
        "Natural numbers compares digit runs as numbers, so page 2 sorts before page 10.",
    )
    order = QComboBox()
    order.setAccessibleName("Sort order")
    for text, value in (
        ("A → Z", "az"),
        ("Z → A", "za"),
        ("Shortest first", "short"),
        ("Longest first", "long"),
    ):
        order.addItem(text, value)
    order.setCurrentIndex(max(0, order.findData(node.get("order", "az"))))
    order.setToolTip(
        "Length order compares line length; equally long lines fall back to A → Z."
    )
    form.fields.addRow("Order", order)
    unique = QCheckBox("Unique lines")
    unique.setChecked(node.get("unique", False))
    unique.setToolTip("Keep the first copy of each line before sorting.")
    form.fields.addRow(unique)
    fold = QCheckBox("Ignore case")
    fold.setChecked(node.get("ignoreCase", False))
    form.fields.addRow(fold)
    natural = QCheckBox("Natural numbers")
    natural.setChecked(node.get("natural", False))
    natural.setToolTip(
        "Compare digit runs as numbers, so page 2 sorts before page 10. "
        "In length order it breaks ties between equally long lines."
    )
    form.fields.addRow(natural)
    if form.exec():
        return {
            "order": order.itemData(order.currentIndex()),
            "unique": unique.isChecked(),
            "ignoreCase": fold.isChecked(),
            "natural": natural.isChecked(),
        }


def truncate_settings(owner, node):
    form = Form(
        owner,
        "Truncate Text",
        "Keep a prefix of the connected text: whole words or an exact number of "
        "characters. Text within the limit passes through unchanged; the marker is "
        "added only when something is cut.",
    )
    by = QComboBox()
    by.setAccessibleName("Limit unit")
    by.addItem("Words")
    by.addItem("Characters")
    by.setCurrentIndex(1 if node.get("by", "words") == "characters" else 0)
    form.fields.addRow("Limit by", by)
    limit = QSpinBox()
    limit.setAccessibleName("Limit")
    limit.setRange(1, 1_000_000)
    limit.setValue(node.get("limit", 240))
    limit.setToolTip("Within the limit the text passes through unchanged.")
    form.fields.addRow("Limit", limit)
    marker = QLineEdit(node.get("marker", "…"))
    marker.setAccessibleName("End marker")
    marker.setMaxLength(20)
    marker.setToolTip("Appended only when something was cut. Empty for no marker.")
    form.fields.addRow("End marker", marker)
    if form.exec():
        return {
            "by": "characters" if by.currentIndex() else "words",
            "limit": limit.value(),
            "marker": marker.text(),
        }


def normalize_settings(owner, node):
    form = Form(
        owner,
        "Normalize Text",
        "Tidy whitespace and line endings without changing any word. Runs of blank "
        "lines can collapse to one or disappear; leading and trailing whitespace of "
        "the whole text can be stripped.",
    )
    blanks = QComboBox()
    blanks.setAccessibleName("Blank lines")
    for text, value in (
        ("Collapse to one", "collapse"),
        ("Remove all", "remove"),
        ("Keep", "keep"),
    ):
        blanks.addItem(text, value)
    blanks.setCurrentIndex(max(0, blanks.findData(node.get("blanks", "collapse"))))
    form.fields.addRow("Blank lines", blanks)
    size = QSpinBox()
    size.setAccessibleName("Tab size")
    size.setRange(1, 8)
    size.setValue(node.get("tabSize", 4))
    size.setToolTip("Spaces per tab when Tabs to spaces is checked.")
    form.fields.addRow("Tab size", size)
    switches = {}
    for text, field, default in (
        ("Fix line endings (CR, CRLF)", "endings", True),
        ("Trim spaces at line ends", "trim", True),
        ("Tabs to spaces", "tabs", False),
        ("Collapse space runs", "spaces", False),
        ("Strip text edges", "strip", False),
        ("End with a newline", "endNewline", False),
    ):
        box = QCheckBox(text)
        box.setChecked(node.get(field, default))
        form.fields.addRow(box)
        switches[field] = box
    if form.exec():
        return {
            "blanks": blanks.itemData(blanks.currentIndex()),
            "tabSize": size.value(),
            **{field: box.isChecked() for field, box in switches.items()},
        }


def case_settings(owner, node):
    form = Form(
        owner,
        "Change Case",
        "Re-letter every character without moving or losing one. Title Case keeps "
        "apostrophes lowercase, so don't stays don't after the change. Sentence case "
        "capitalizes after periods, question marks, exclamation marks and line starts.",
    )
    picker = QComboBox()
    picker.setAccessibleName("Letter case")
    for text, value in (
        ("UPPERCASE", "upper"),
        ("lowercase", "lower"),
        ("Title Case", "title"),
        ("Sentence case", "sentence"),
    ):
        picker.addItem(text, value)
    picker.setCurrentIndex(max(0, picker.findData(node.get("letterCase", "upper"))))
    form.fields.addRow("Case", picker)
    if form.exec():
        return {"letterCase": picker.itemData(picker.currentIndex())}


def shuffle_settings(owner, node):
    form = Form(
        owner,
        "Shuffle Lines",
        "Reorder whole lines at random. The same seed draws the same order again; an "
        "empty seed draws a fresh order on every run. Pick keeps only the first lines "
        "of the shuffled result, so a list can be sampled without sorting it first.",
    )
    seed = QLineEdit(node.get("seed", ""))
    seed.setAccessibleName("Shuffle seed")
    seed.setMaxLength(128)
    seed.setPlaceholderText("Random each run")
    seed.setToolTip("The same seed draws the same order. Empty draws a new order every run.")
    form.fields.addRow("Seed", seed)
    pick = QSpinBox()
    pick.setAccessibleName("Pick lines")
    pick.setRange(0, 1_000_000)
    pick.setValue(node.get("pick", 0))
    pick.setToolTip("Keep this many lines after the shuffle. 0 keeps all of them.")
    form.fields.addRow("Pick", pick)
    unique = QCheckBox("Unique lines")
    unique.setChecked(node.get("unique", False))
    unique.setToolTip("Keep the first copy of each line before shuffling.")
    form.fields.addRow(unique)
    blanks = QCheckBox("Skip empty lines")
    blanks.setChecked(node.get("skipEmpty", False))
    blanks.setToolTip("Leave blank lines out of the draw; they are spacing, not choices.")
    form.fields.addRow(blanks)
    if form.exec():
        return {
            "seed": seed.text(),
            "pick": pick.value(),
            "unique": unique.isChecked(),
            "skipEmpty": blanks.isChecked(),
        }


def wrap_settings(owner, node):
    form = Form(
        owner,
        "Wrap Text",
        "Fold longer lines to a column width without changing or losing a word. "
        "Lines already within the width pass through completely unchanged, so "
        "ordinary spacing survives everywhere else.",
    )
    width = QSpinBox()
    width.setAccessibleName("Wrap width")
    width.setRange(20, 200)
    width.setValue(node.get("wrapWidth", 80))
    width.setToolTip("Columns per line. Lines already within it pass through unchanged.")
    form.fields.addRow("Width", width)
    reflow = QCheckBox("Reflow paragraphs")
    reflow.setChecked(node.get("reflow", False))
    reflow.setToolTip("Join consecutive nonblank lines into paragraphs before wrapping.")
    form.fields.addRow(reflow)
    breaking = QCheckBox("Break long words")
    breaking.setChecked(node.get("breakWords", False))
    breaking.setToolTip(
        "Split a word longer than the width across lines. Off keeps it whole on its own row."
    )
    form.fields.addRow(breaking)
    if form.exec():
        return {
            "wrapWidth": width.value(),
            "reflow": reflow.isChecked(),
            "breakWords": breaking.isChecked(),
        }


def number_settings(owner, node):
    form = Form(
        owner,
        "Number Lines",
        "Prefix every line with its running number. The original spelling of each "
        "line is untouched, and blank lines keep their place.",
    )
    start = QSpinBox()
    start.setAccessibleName("Start number")
    start.setRange(0, 1_000_000)
    start.setValue(node.get("start", 1))
    start.setToolTip("The first line gets this number.")
    form.fields.addRow("Start", start)
    separator = QLineEdit(node.get("separator", ". "))
    separator.setAccessibleName("Number separator")
    separator.setMaxLength(20)
    separator.setToolTip("Printed after every number, for example “. ” or “) ”.")
    form.fields.addRow("Separator", separator)
    pad = QCheckBox("Align numbers")
    pad.setChecked(node.get("pad", True))
    pad.setToolTip("Pad numbers with spaces so the digits line up in a column.")
    form.fields.addRow(pad)
    if form.exec():
        return {
            "start": start.value(),
            "separator": separator.text(),
            "pad": pad.isChecked(),
        }


def wordfreq_settings(owner, node):
    form = Form(
        owner,
        "Word Frequency",
        "Count every word in the connected text and rank the counts, most "
        "frequent first. Ties always fall back to A → Z. Apostrophes stay part "
        "of a word, so don't counts as one word.",
    )
    top = QSpinBox()
    top.setAccessibleName("Top words")
    top.setRange(0, 1_000_000)
    top.setValue(node.get("top", 25))
    top.setToolTip("List this many words. 0 lists all of them.")
    form.fields.addRow("Top", top)
    shortest = QSpinBox()
    shortest.setAccessibleName("Minimum word length")
    shortest.setRange(1, 100)
    shortest.setValue(node.get("minLength", 1))
    shortest.setToolTip("Skip words shorter than this, so 1-letter fillers drop out.")
    form.fields.addRow("Min letters", shortest)
    rank = QComboBox()
    rank.setAccessibleName("Report order")
    for text, value in (("Most frequent", "count"), ("A → Z", "az")):
        rank.addItem(text, value)
    rank.setCurrentIndex(max(0, rank.findData(node.get("rank", "count"))))
    rank.setToolTip("Most frequent first, or alphabetically. Ties always fall back to A → Z.")
    form.fields.addRow("Order", rank)
    fold = QCheckBox("Ignore case")
    fold.setChecked(node.get("ignoreCase", True))
    fold.setToolTip("Count The and the as one word.")
    form.fields.addRow(fold)
    if form.exec():
        return {
            "top": top.value(),
            "minLength": shortest.value(),
            "rank": rank.itemData(rank.currentIndex()),
            "ignoreCase": fold.isChecked(),
        }


def diff_settings(owner, node):
    form = Form(
        owner,
        "Compare Texts",
        "Show what changed from text A to text B as a unified, line-by-line "
        "report: a minus line was cut, a plus line was added, and @@ marks "
        "the position. Identical texts produce an empty report.",
    )
    context = QSpinBox()
    context.setAccessibleName("Context lines")
    context.setRange(0, 9)
    context.setValue(node.get("context", 1))
    context.setToolTip("Unchanged lines kept around each change. 0 lists only the changes.")
    form.fields.addRow("Context", context)
    if form.exec():
        return {"context": context.value()}


def template_settings(owner, node):
    form = Form(
        owner,
        "Fill Template",
        "Assemble text from a pattern: write {a}, {b}, {c} and {d} where a value "
        "belongs. Each placeholder is filled with the text of the input with the "
        "same letter, on every repeat. Braces that are not one of the four "
        "placeholders are left as written.",
    )
    keep = QCheckBox("Keep unwired placeholders")
    keep.setChecked(node.get("keepUnused", False))
    keep.setToolTip(
        "Print a placeholder as written when its input is not wired. "
        "Off replaces it with nothing."
    )
    form.fields.addRow(keep)
    if form.exec():
        return {"keepUnused": keep.isChecked()}


def slice_settings(owner, node):
    form = Form(
        owner,
        "Slice Lines",
        "Keep part of the connected lines: a head of the first lines, a tail of "
        "the last ones, the rest after skipping the first lines, or every Nth "
        "line counting from the first.",
    )
    mode = QComboBox()
    mode.setAccessibleName("Slice mode")
    for text, value in (
        ("First lines", "first"),
        ("Last lines", "last"),
        ("After skip", "skip"),
        ("Every Nth", "every"),
    ):
        mode.addItem(text, value)
    mode.setCurrentIndex(max(0, mode.findData(node.get("mode", "first"))))
    mode.setToolTip(
        "First keeps the top lines; Last keeps the bottom ones; After skip keeps "
        "the rest below the first lines; Every Nth keeps 1st, 1+Nth, 1+2Nth…"
    )
    form.fields.addRow("Keep", mode)
    count = QSpinBox()
    count.setAccessibleName("Slice count")
    count.setRange(0, 1_000_000)
    count.setValue(node.get("sliceCount", 5))
    count.setToolTip(
        "How many lines to keep, skip or step by. First and Last keep nothing at 0; "
        "every 0 or 1 keeps all lines."
    )
    form.fields.addRow("Count", count)
    blanks = QCheckBox("Skip empty lines")
    blanks.setChecked(node.get("skipEmpty", False))
    blanks.setToolTip("Leave blank lines out before slicing; they are spacing, not content.")
    form.fields.addRow(blanks)
    if form.exec():
        return {
            "mode": mode.itemData(mode.currentIndex()),
            "sliceCount": count.value(),
            "skipEmpty": blanks.isChecked(),
        }


def indent_settings(owner, node):
    form = Form(
        owner,
        "Indent Lines",
        "Add leading spaces to every line, or take them back off. Blank lines "
        "keep their place and never gain trailing spaces, and a line with less "
        "indentation than requested loses only what it has.",
    )
    width = QSpinBox()
    width.setAccessibleName("Indent spaces")
    width.setRange(1, 16)
    width.setValue(node.get("indentWidth", 4))
    width.setToolTip("How many spaces to add to, or remove from, every line.")
    form.fields.addRow("Spaces", width)
    remove = QCheckBox("Remove indentation")
    remove.setChecked(node.get("dedent", False))
    remove.setToolTip(
        "Take the spaces back off each line, up to the count. "
        "Blank lines are untouched."
    )
    form.fields.addRow(remove)
    if form.exec():
        return {"indentWidth": width.value(), "dedent": remove.isChecked()}


def escape_settings(owner, node):
    form = Form(
        owner,
        "Escape Text",
        "Rewrite the characters that break XML, JSON or a URL: & becomes &amp;, "
        "< and > become &lt; and &gt;, and JSON mode adds the quotes and "
        "backslashes a string needs. One pass over the source, so nothing is "
        "escaped twice.",
    )
    mode = QComboBox()
    mode.setAccessibleName("Escape mode")
    for text, value in (("XML entities", "xml"), ("JSON string", "json"), ("URL percent", "url")):
        mode.addItem(text, value)
    mode.setCurrentIndex(max(0, mode.findData(node.get("escapeMode", "xml"))))
    mode.setToolTip(
        "XML writes &amp; &lt; &gt; for & < >. JSON quotes the text for use inside "
        "a string. URL percent-encodes every space, symbol and letter outside A to Z."
    )
    form.fields.addRow("Mode", mode)
    quotes = QCheckBox("Escape quotes")
    quotes.setChecked(node.get("escapeQuotes", False))
    quotes.setToolTip(
        "XML mode also writes &quot; and &apos; for \" and '. "
        "JSON always quotes \"; the switch does not change it."
    )
    form.fields.addRow(quotes)
    decode = QCheckBox("Decode % escapes (URL mode only)")
    decode.setChecked(node.get("escapeDecode", False) and mode.itemData(mode.currentIndex()) == "url")
    decode.setToolTip(
        "URL mode turns every %XX escape back into its character. "
        "A percent sign that is not a complete escape stops the run."
    )
    form.fields.addRow(decode)
    if form.exec():
        chosen = mode.itemData(mode.currentIndex())
        return {
            "escapeMode": chosen,
            "escapeQuotes": quotes.isChecked(),
            "escapeDecode": decode.isChecked() if chosen == "url" else None,
        }


def hash_settings(owner, node):
    form = Form(
        owner,
        "Hash Text",
        "Digest the connected text into a hexadecimal checksum. The same text "
        "always produces the same digest, so matching digests prove two texts "
        "are identical. The digest covers every character, including spaces "
        "and line breaks.",
    )
    algo = QComboBox()
    algo.setAccessibleName("Hash algorithm")
    for text, value in (("SHA-256", "sha256"), ("SHA-1", "sha1"), ("MD5", "md5")):
        algo.addItem(text, value)
    algo.setCurrentIndex(max(0, algo.findData(node.get("hashAlgo", "sha256"))))
    algo.setToolTip(
        "SHA-256 is today's default. SHA-1 and MD5 exist for legacy checksums "
        "and must not guard secrets."
    )
    form.fields.addRow("Algorithm", algo)
    upper = QCheckBox("Uppercase letters")
    upper.setChecked(node.get("hashUpper", False))
    upper.setToolTip("Print the digest with A to F in capitals.")
    form.fields.addRow(upper)
    if form.exec():
        return {"hashAlgo": algo.itemData(algo.currentIndex()), "hashUpper": upper.isChecked()}


def join_settings(owner, node):
    form = Form(
        owner,
        "Join Lines",
        "Merge every line of the connected text into one assembled string, "
        "with the chosen separator between the parts. A list becomes a single "
        "tag line, a comma sentence or one flowing row.",
    )
    value = node.get("separator", ", ")
    separator = QComboBox()
    separator.setAccessibleName("Separator")
    separator.addItems([*SEPARATORS, "Custom…"])
    separator.setCurrentText(next((k for k, v in SEPARATORS.items() if v == value), "Custom…"))
    separator.textActivated.connect(lambda text: _pick_separator(owner, separator, text, value))
    form.fields.addRow("Separator", separator)
    blanks = QCheckBox("Skip empty lines")
    blanks.setChecked(node.get("skipEmpty", False))
    blanks.setToolTip("Leave blank lines out of the join; they are spacing, not parts.")
    form.fields.addRow(blanks)
    trim = QCheckBox("Trim line ends")
    trim.setChecked(node.get("trim", False))
    trim.setToolTip("Remove spaces and tabs from the ends of every line before joining.")
    form.fields.addRow(trim)
    if form.exec():
        custom = separator.property("custom")
        chosen = (
            custom
            if custom is not None
            else SEPARATORS.get(separator.currentText(), node.get("separator", ", "))
        )
        return {
            "separator": chosen,
            "skipEmpty": blanks.isChecked(),
            "trim": trim.isChecked(),
        }


def dedupe_settings(owner, node):
    form = Form(
        owner,
        "Dedupe Lines",
        "Keep the first copy of each line and drop later repeats, without "
        "reordering anything. The Removed port carries the number of lines "
        "that were dropped.",
    )
    fold = QCheckBox("Ignore case")
    fold.setChecked(node.get("ignoreCase", False))
    fold.setToolTip("Compare letters without changing them, so The and the count as one line.")
    form.fields.addRow(fold)
    if form.exec():
        return {"ignoreCase": fold.isChecked()}


def reverse_settings(owner, node):
    form = Form(
        owner,
        "Reverse Lines",
        "Flip the order of the connected lines: the last line comes first "
        "and the first comes last. Use it to read a chronological log "
        "newest first.",
    )
    blanks = QCheckBox("Skip empty lines")
    blanks.setChecked(node.get("skipEmpty", False))
    blanks.setToolTip("Leave blank lines out before flipping; they are spacing, not content.")
    form.fields.addRow(blanks)
    if form.exec():
        return {"skipEmpty": blanks.isChecked()}


def _pick_separator(owner, combo, text, current, table=None):
    """Track the live separator choice while the form stays open."""
    named = table if table is not None else SEPARATORS
    if text != "Custom…":
        # A named choice replaces any earlier custom value.
        combo.setProperty("custom", None)
        return
    # The row must always describe what an accepted form will apply, so the
    # state before the ask is remembered and restored when the ask is cancelled.
    previous_text, previous_custom = combo.currentText(), combo.property("custom")
    value = ask(
        owner,
        "Custom separator",
        current.replace("\n", "\\n"),
        "Text",
        10000,
        "Use \\n for a line break.",
        True,
    )
    if value is not None:
        stored = value.replace("\\n", "\n")
        name = next((k for k, v in named.items() if v == stored), None)
        combo.blockSignals(True)
        if name:
            combo.setCurrentText(name)
            combo.setProperty("custom", None)
        else:
            combo.setCurrentText(stored.replace("\n", "\\n")[:20])
            combo.setProperty("custom", stored)
        combo.blockSignals(False)
        return
    combo.blockSignals(True)
    combo.setCurrentText(previous_text)
    combo.setProperty("custom", previous_custom)
    combo.blockSignals(False)


def split_settings(owner, node):
    form = Form(
        owner,
        "Split Text",
        "Cut the connected text into lines wherever the separator appears — "
        "the inverse of Join Lines. Trim removes spaces, tabs and line breaks "
        "from the ends of every part, and empty parts are dropped unless you "
        "ask to keep them as blank lines.",
    )
    value = node.get("separator", ",")
    separator = QComboBox()
    separator.setAccessibleName("Separator")
    separator.addItems([*SPLIT_SEPARATORS, "Custom…"])
    separator.setCurrentText(next((k for k, v in SPLIT_SEPARATORS.items() if v == value), "Custom…"))
    separator.textActivated.connect(
        lambda text: _pick_separator(owner, separator, text, value, SPLIT_SEPARATORS)
    )
    form.fields.addRow("Separator", separator)
    trim = QCheckBox("Trim parts")
    trim.setChecked(node.get("trim", True))
    trim.setToolTip("Remove spaces, tabs and line breaks from the ends of every part.")
    form.fields.addRow(trim)
    empties = QCheckBox("Keep empty parts")
    empties.setChecked(node.get("keepEmpty", False))
    empties.setToolTip(
        "Keep the gaps between neighboring separators as blank lines, instead of dropping them."
    )
    form.fields.addRow(empties)
    if form.exec():
        custom = separator.property("custom")
        chosen = (
            custom
            if custom is not None
            else SPLIT_SEPARATORS.get(separator.currentText(), node.get("separator", ","))
        )
        return {
            "separator": chosen,
            "trim": trim.isChecked(),
            "keepEmpty": empties.isChecked(),
        }


def filter_settings(owner, node):
    form = Form(
        owner,
        "Filter Lines",
        "Keep the lines that contain a match — or remove exactly those lines. "
        "Each line is searched on its own, so ^ and $ anchor at that line's "
        "ends without extra flags. The Kept port carries the number of lines "
        "left after the filter.",
    )
    pattern = QPlainTextEdit(node.get("pattern", ""))
    pattern.setAccessibleName("Search for")
    pattern.setFixedHeight(72)
    pattern.setPlaceholderText("Search for…")
    form.fields.addRow("Search for", pattern)
    regex = QCheckBox("Regular expression")
    regex.setChecked(node.get("isRegex", False))
    form.fields.addRow(regex)
    icase = QCheckBox("Ignore case")
    icase.setChecked(node.get("ignoreCase", False))
    form.fields.addRow(icase)
    remove = QCheckBox("Remove matching lines")
    remove.setChecked(node.get("invert", False))
    remove.setToolTip(
        "Drop the lines that match and keep every other line, instead of keeping the matches."
    )
    form.fields.addRow(remove)
    if form.exec():
        return {
            "pattern": pattern.toPlainText(),
            "isRegex": regex.isChecked(),
            "ignoreCase": icase.isChecked(),
            "invert": remove.isChecked(),
        }


def listfilter_settings(owner, node):
    form = Form(
        owner,
        "Filter By List",
        "Keep the lines that appear in a connected list — or remove exactly "
        "those lines. The list's blank lines are never entries, and each "
        "line is compared whole, optionally without case. The Kept port "
        "carries the number of lines left after the filter.",
    )
    mode = QComboBox()
    mode.setAccessibleName("Mode")
    for text, value in (("Shared lines", "shared"), ("Not in list", "except")):
        mode.addItem(text, value)
    mode.setCurrentIndex(max(0, mode.findData(node.get("mode", "shared"))))
    mode.setToolTip(
        "Shared keeps the lines that appear in the list. "
        "Not in list drops exactly those lines."
    )
    form.fields.addRow("Mode", mode)
    fold = QCheckBox("Ignore case")
    fold.setChecked(node.get("ignoreCase", False))
    fold.setToolTip("Compare lines without changing them, so The and the count as one entry.")
    form.fields.addRow(fold)
    if form.exec():
        return {
            "mode": mode.itemData(mode.currentIndex()),
            "ignoreCase": fold.isChecked(),
        }


def jsonfmt_settings(owner, node):
    form = Form(
        owner,
        "Format JSON",
        "Check the connected JSON and print it again. A document that cannot be "
        "read stops the run with the position of the first mistake; one that can "
        "be read comes back with the same values. The Keys port counts the "
        "top-level keys of an object, or the items of an array.",
    )
    style = QComboBox()
    style.setAccessibleName("JSON style")
    for text, value in (("Compact", 0), ("2 spaces", 2), ("4 spaces", 4)):
        style.addItem(text, value)
    style.setCurrentIndex(max(0, style.findData(node.get("jsonIndent", 2))))
    style.setToolTip(
        "Compact prints one line; the indents print every key on its own row."
    )
    form.fields.addRow("Style", style)
    sort = QCheckBox("Sort keys")
    sort.setChecked(node.get("sortKeys", False))
    sort.setToolTip("Print object keys in A → Z order instead of the original order.")
    form.fields.addRow(sort)
    if form.exec():
        return {
            "jsonIndent": style.itemData(style.currentIndex()),
            "sortKeys": sort.isChecked(),
        }


def jsonget_settings(owner, node):
    form = Form(
        owner,
        "JSON Extract",
        "Read one value out of the connected JSON along a key path. Object "
        "keys join with dots and array positions are plain numbers, so "
        "scenes.0.name reaches the first scene's name; an empty path hands "
        "over the whole document. Strings print without quotes, numbers, "
        "booleans and null in their JSON form, and an object as compact JSON.",
    )
    path = QLineEdit(node.get("jsonPath", ""))
    path.setAccessibleName("JSON key path")
    path.setPlaceholderText("scenes.0.name")
    path.setToolTip(
        "Object keys joined by dots, array positions as numbers; an empty "
        "path hands over the whole document."
    )
    form.fields.addRow("Key path", path)
    missing = QComboBox()
    missing.setAccessibleName("Missing key behavior")
    for text, value in (("Stop the run", "stop"), ("Leave empty", "empty")):
        missing.addItem(text, value)
    missing.setCurrentIndex(max(0, missing.findData(node.get("jsonMissing", "stop"))))
    missing.setToolTip(
        "Stop the run reports the missing key; Leave empty returns blank "
        "text, so an optional field can branch instead of failing."
    )
    form.fields.addRow("If missing", missing)
    spread = QCheckBox("Array items as lines")
    spread.setChecked(node.get("jsonArrayLines", False))
    spread.setToolTip("Print every element of an array on its own line.")
    form.fields.addRow(spread)
    if form.exec():
        return {
            "jsonPath": path.text(),
            "jsonMissing": missing.itemData(missing.currentIndex()),
            "jsonArrayLines": spread.isChecked(),
        }


def mdtext_settings(owner, node):
    form = Form(
        owner,
        "Markdown to Text",
        "Rewrite the Markdown of a model reply into plain text. Headings "
        "lose their hashes, bold, italic, strikethrough and inline code lose "
        "their markers, links and images keep their words, blockquotes lose "
        "the angle, list markers disappear, table rows keep their cells, and "
        "fenced code passes through untouched. The Marks port counts every "
        "rewritten construct.",
    )
    markers = QCheckBox("Keep list markers")
    markers.setChecked(node.get("mdKeepMarkers", False))
    markers.setToolTip(
        "Leave -, * and 1. at the start of every list row, so an assembled "
        "list keeps its shape."
    )
    form.fields.addRow(markers)
    urls = QCheckBox("Keep link URLs")
    urls.setChecked(node.get("mdKeepUrls", False))
    urls.setToolTip(
        "Print a link as words followed by its address in parentheses, "
        "instead of the words alone."
    )
    form.fields.addRow(urls)
    if form.exec():
        return {"mdKeepMarkers": markers.isChecked(), "mdKeepUrls": urls.isChecked()}


def pad_settings(owner, node):
    form = Form(
        owner,
        "Pad Lines",
        "Widen every short line to the width with one fill character. Padding "
        "goes to the end of the line by default — text stays left-aligned — "
        "to the start for right-aligned columns, or splits around the text so "
        "it sits in the middle, extra character to the right when the gap is "
        "odd. Lines already at or beyond the width and blank lines pass "
        "through untouched, and the Padded port counts the lines that "
        "received fill characters.",
    )
    width = QSpinBox()
    width.setAccessibleName("Pad width")
    width.setRange(1, 200)
    width.setValue(node.get("padWidth", 24))
    width.setToolTip("Shorter lines gain fill characters up to this width.")
    form.fields.addRow("Width", width)
    align = QComboBox()
    align.setAccessibleName("Pad align")
    for text, value in (("Pad end", "end"), ("Pad start", "start"), ("Center", "center")):
        align.addItem(text, value)
    align.setCurrentIndex(max(0, align.findData(node.get("padAlign", "end"))))
    align.setToolTip(
        "Pad end keeps the text at the left and fills the right; "
        "Pad start fills the left for right-aligned columns; Center "
        "splits the fill around the text, extra character to the right."
    )
    form.fields.addRow("Align", align)
    fill = QLineEdit()
    fill.setAccessibleName("Pad character")
    fill.setMaxLength(1)
    fill.setText(node.get("padChar", " "))
    fill.setToolTip("One character placed in every gap. A new line is not allowed.")
    form.fields.addRow("Fill", fill)
    if form.exec():
        return {
            "padWidth": width.value(),
            "padAlign": align.itemData(align.currentIndex()),
            "padChar": fill.text() or " ",
        }


def interleave_settings(owner, node):
    form = Form(
        owner,
        "Interleave Lines",
        "Weave two connected texts line by line: the first line of Text, then "
        "the first line of With, then the second of Text, and so on. When one "
        "side runs out, the remaining lines of the other follow, so nothing "
        "is ever dropped. The Lines port counts the woven lines.",
    )
    blanks = QCheckBox("Skip empty lines")
    blanks.setChecked(node.get("skipEmpty", False))
    blanks.setToolTip(
        "Leave blank lines out of the weave on both sides; they are spacing, not rows."
    )
    form.fields.addRow(blanks)
    if form.exec():
        return {"skipEmpty": blanks.isChecked()}


def repeat_settings(owner, node):
    form = Form(
        owner,
        "Repeat Text",
        "Print the connected text again, the chosen number of times, joined by "
        "the separator. The separator stands between the copies, so the result "
        "never ends with a dangling separator. Two million characters is the limit.",
    )
    times = QSpinBox()
    times.setAccessibleName("Repeat times")
    times.setRange(1, 1000)
    times.setValue(node.get("times", 2))
    times.setToolTip("How many copies to print. One copy passes the text through.")
    form.fields.addRow("Times", times)
    value = node.get("separator", "\n")
    separator = QComboBox()
    separator.setAccessibleName("Separator")
    separator.addItems([*SEPARATORS, "Custom…"])
    separator.setCurrentText(next((k for k, v in SEPARATORS.items() if v == value), "Custom…"))
    separator.textActivated.connect(lambda text: _pick_separator(owner, separator, text, value))
    form.fields.addRow("Separator", separator)
    if form.exec():
        custom = separator.property("custom")
        chosen = (
            custom
            if custom is not None
            else SEPARATORS.get(separator.currentText(), node.get("separator", "\n"))
        )
        return {"times": times.value(), "separator": chosen}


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
    filename = ""
    if clipboard:
        cb = QApplication.clipboard()
        mime = cb.mimeData()
        if mime:
            for fmt in ("png", "jpeg", "webp"):
                key = "image/" + fmt
                if mime.hasFormat(key):
                    raw = bytes(mime.data(key))
                    if 0 < len(raw) <= MAX_PNG_BYTES:
                        value = data_url(raw, fmt)
                        try:
                            decode(value)
                            return value
                        except WorkflowError:
                            log.warning("Unreadable clipboard MIME; trying native bitmap")
            if not mime.hasImage() and mime.hasUrls():
                filename = next((url.toLocalFile() for url in mime.urls() if url.isLocalFile()), "")
        if not filename:
            image = cb.image()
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
    if filename:
        fmt = Path(filename).suffix.lower().lstrip(".")
        fmt = "jpeg" if fmt == "jpg" else fmt
        if fmt in ("png", "jpeg", "webp"):
            # Keep compressed text, EXIF and international text until an explicit edit.
            try:
                with Path(filename).open("rb") as src:
                    raw = src.read(MAX_PNG_BYTES + 1)
            except OSError:
                raise WorkflowError("Could not open that image file.") from None
            if len(raw) <= MAX_PNG_BYTES:
                value = data_url(raw, fmt)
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


# The same character limit Text Input and the engine enforce on every text.
MAX_TEXT_CHARS = 2_000_000


def text_data(owner):
    """Choose a UTF-8 text file and return its contents, embedded in the workflow."""
    path, _ = QFileDialog.getOpenFileName(
        owner,
        "Choose a text file",
        str(owner.store.root) if hasattr(owner, "store") else "",
        "Text documents (*.txt *.md *.markdown *.csv *.log *.json *.xml *.yaml *.yml);;All files (*)",
        options=QFileDialog.Option.ReadOnly,
    )
    if not path:
        return None
    try:
        source = Path(path)
        if source.stat().st_size > MAX_TEXT_CHARS * 4:
            raise WorkflowError(
                "The file is larger than the two-million character limit of a text node."
            )
        with source.open("rb") as stream:
            raw = stream.read(MAX_TEXT_CHARS * 4 + 1)
        if len(raw) > MAX_TEXT_CHARS * 4:
            raise WorkflowError(
                "The file is larger than the two-million character limit of a text node."
            )
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise WorkflowError(
            "Only UTF-8 text files are supported. Save the document as UTF-8 first."
        ) from None
    except OSError:
        raise WorkflowError("Could not read that file. Check that it is still available.") from None
    if len(text) > MAX_TEXT_CHARS:
        raise WorkflowError(
            "The file is larger than the two-million character limit of a text node."
        )
    return text


def fullscreen(owner, value):
    pix = QPixmap.fromImage(decode(value))
    view = QDialog(owner)
    view.setModal(True)
    view.setWindowTitle("Image preview")
    view.setStyleSheet("QDialog { background:#101010; }")
    body = QVBoxLayout(view)
    area = QScrollArea()
    area.setAlignment(Qt.AlignmentFlag.AlignCenter)
    canvas = label()
    canvas.setAlignment(Qt.AlignmentFlag.AlignCenter)
    area.setWidget(canvas)
    body.addWidget(area, 1)
    controls = QHBoxLayout()
    status = label(f"{pix.width()} x {pix.height()} px")
    controls.addWidget(status)
    controls.addStretch()

    def resize_image(actual=False):
        size = area.viewport().size()
        fit = pix.size().scaled(size, Qt.AspectRatioMode.KeepAspectRatio)
        shown = (
            pix
            if actual or fit.width() >= pix.width()
            else pix.scaled(
                fit, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            )
        )
        canvas.setPixmap(shown)
        canvas.resize(shown.size())

    def copy():
        try:
            copy_pixels(QApplication.clipboard(), value)
            status.setText(f"Copied {pix.width()} x {pix.height()} pixels")
        except WorkflowError as exc:
            log.error("Clipboard: %s", exc)
            status.setText(str(exc))

    controls.addWidget(button("Fit", "fit", resize_image))
    controls.addWidget(button("100%", callback=lambda: resize_image(True)))
    controls.addWidget(button("Copy image", "copy", copy))
    controls.addWidget(button("Close  (Esc)", callback=view.accept))
    body.addLayout(controls)
    QShortcut(QKeySequence.StandardKey.Copy, view).activated.connect(copy)
    view.showFullScreen()
    view.activateWindow()
    resize_image()
    view.exec()
    view.deleteLater()
