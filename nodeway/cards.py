"""Native widget cards embedded in the scene and a separate, lightweight form."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QCursor, QFontMetrics
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QPlainTextEdit,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .dialogs import image_pixmap
from .model import (
    DEFAULT_GENERATION,
    HORDE_MODELS,
    IMAGE_KINDS,
    SEPARATORS,
    TITLES,
    incoming,
    node_by_id,
    ports,
)
from .visuals import COLORS, button, gradient, label, pixmap

WIDTHS = {
    "text": 296,
    "image": 296,
    "combine": 270,
    "llm": 306,
    "xml": 288,
    "display": 310,
    "generate": 296,
    "anima": 314,
    "krea": 314,
    "history": 296,
    "return": 320,
}


def elide(widget, text, width):
    return QFontMetrics(widget.font()).elidedText(text, Qt.TextElideMode.ElideRight, width)


def thumbnail(target, content, width, height):
    if content:
        photo = image_pixmap(content)
        if not photo.isNull():
            target.setPixmap(
                photo.scaled(
                    width,
                    height,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
    target.setAlignment(Qt.AlignmentFlag.AlignCenter)
    target.setStyleSheet("background:#202020; border-radius:5px; color:#bbb;")


class Card(QFrame):
    def __init__(self, app, node):
        super().__init__()
        self.setObjectName("card")
        self.app = app
        self.n = node
        self.key, self.kind = node["id"], node["kind"]
        self.w = WIDTHS[self.kind]
        self.sockets = {}
        self.color = COLORS[self.kind]
        self.head = QFrame(self)
        self.head.setStyleSheet("QFrame#head {" + gradient(self.color) + "}")
        self.head.setObjectName("head")
        self.head.setGeometry(1, 1, self.w - 2, 43)
        self.head.setCursor(Qt.CursorShape.OpenHandCursor)
        badge = label(parent=self.head)
        badge.setPixmap(pixmap(self.kind, self.color, 20))
        badge.setGeometry(14, 11, 20, 20)
        title = TITLES[self.kind]
        if self.kind not in ("text", "display") or node.get("collapsed"):
            title = node["label"]
        heading = label(elide(self, title, self.w - 133), self.head, "title")
        heading.setGeometry(43, 1, self.w - 116, 41)
        heading.setToolTip(TITLES[self.kind] + " · " + node["label"])
        more = button(
            symbol="dots",
            tip="Node menu",
            flat=True,
            parent=self.head,
            callback=lambda: app.node_menu(self.key, QCursor.pos()),
        )
        more.move(self.w - 39, 6)
        collapse = button(
            symbol="down" if node.get("collapsed") else "up",
            tip="Collapse / expand",
            flat=True,
            parent=self.head,
            callback=lambda: app.patch(self.key, {"collapsed": not node.get("collapsed")}),
        )
        collapse.move(self.w - 69, 6)
        if node.get("collapsed"):
            for output in (False, True):
                names = ports(node, output)
                for i, name in enumerate(names):
                    self.sockets[output, name] = (i + 1) * 44 / (len(names) + 1)
            height = 45
        elif self.kind in ("text", "display"):
            height = self.text_card()
        elif self.kind == "combine":
            height = self.combine_card()
        elif self.kind == "llm":
            height = self.chat_card()
        elif self.kind == "xml":
            height = self.xml_card()
        elif self.kind in HORDE_MODELS:
            height = self.generation_card()
        elif self.kind == "history":
            self.port(False, "post", 70, "Post (optional)")
            self.port(True, "history", 70, "History")
            self.caption("Active chat, including selected replies", 106)
            self.action(
                16,
                150,
                self.w - 32,
                "Post-history message",
                lambda: app.post_options(self.key),
                "tune",
            )
            height = 184
        elif self.kind == "return":
            self.port(False, "text", 70, "Assistant response")
            self.action(16, 114, self.w - 32, "Open Chat", lambda: app.switch(2), "chat")
            height = 146
        else:
            height = self.image_card()
        self.setFixedSize(self.w, height)

    def caption(self, name, y, right=False, muted=True, width=None):
        lbl = label("", self, "muted" if muted else "")
        w = width or (self.w - 34)
        lbl.setGeometry(self.w - 17 - w if right else 17, y - 13, w, 26)
        if right:
            lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        lbl.setText(elide(lbl, name, w))
        return lbl

    def port(self, output, name, y, text=None):
        self.sockets[output, name] = y
        if text:
            self.caption(text, y, output, width=self.w - 34)

    def action(self, x, y, width, text, fn, symbol=None, flat=False, tip=""):
        btn = button(text, symbol, fn, tip=tip, flat=flat, parent=self)
        btn.setGeometry(x, y - 15, width, 30)
        return btn

    def text_card(self):
        source = self.kind == "text"
        self.port(source, "text", 68, "Text")
        x = 10 if source else 80
        title = self.n["label"]
        edit = self.action(
            x,
            68,
            self.w - 90,
            elide(self, title, self.w - 136),
            lambda: self.app.rename_node(self.key),
            "edit",
            True,
            "Edit label",
        )
        edit.setStyleSheet("text-align:" + ("left;" if source else "right;"))
        field = QPlainTextEdit(self)
        field.setPlainText(self.n.get("text", ""))
        field.setPlaceholderText("Enter text…" if source else "Run to display text…")
        field.setReadOnly(not source)
        field.setGeometry(14, 90, self.w - 28, 106 if source else 196)
        if source:
            count = self.caption(str(len(field.toPlainText())) + " characters", 213)

            def change():
                value = field.toPlainText()
                count.setText(str(len(value)) + " characters")
                self.app.input_text(self.key, value)

            field.textChanged.connect(change)
            return 232
        self.caption(str(len(field.toPlainText().split())) + " words", 315)
        self.action(
            self.w - 101, 315, 86, "Copy", lambda: self.app.copy(field.toPlainText()), "copy"
        )
        return 342

    def combine_card(self):
        y = 79
        for i, row in enumerate(self.n["entries"]):
            link = incoming(self.app.doc, self.n, row["id"])
            name = node_by_id(self.app.doc, link["from"])["label"] if link else f"Input {i + 1}"
            self.port(False, row["id"], y)

            def edit(index=i, source=name):
                self.app.edit_row(self.key, index, source)

            item = self.action(
                16,
                y,
                self.w - 70,
                elide(self, name, self.w - 120),
                edit,
                "grip",
                tip="Edit order, prefix and postfix",
            )
            item.setStyleSheet("text-align:left; background:#282828;")
            self.action(
                self.w - 47,
                y,
                31,
                "",
                edit,
                "tune",
                not (row["prefix"] or row["postfix"]),
                "Input settings",
            )
            y += 44
        self.action(16, y, self.w - 32, "Add input", lambda: self.app.add_row(self.key), "plus")
        y += 48
        self.caption("Separator", y, muted=False, width=83)
        separator = QComboBox(self)
        separator.setGeometry(105, y - 16, self.w - 121, 32)
        value = self.n.get("separator", "\n\n")
        selected = next((k for k, v in SEPARATORS.items() if v == value), "Custom…")
        separator.addItems([*SEPARATORS, "Custom…"])
        separator.setCurrentText(selected)
        separator.textActivated.connect(lambda text: self.app.separator(self.key, text, value))
        y += 44
        rule = QFrame(self)
        rule.setObjectName("divider")
        rule.setGeometry(1, y - 23, self.w - 2, 2)
        self.port(True, "text", y, "Text")
        return y + 22

    def xml_card(self):
        self.port(False, "text", 70, "XML text")
        toggle = QCheckBox("First-level tags only", self)
        toggle.setChecked(self.n.get("firstLevel", False))
        toggle.setGeometry(17, 91, self.w - 34, 26)
        toggle.toggled.connect(lambda on: self.app.patch(self.key, {"firstLevel": on}, False))
        self.action(
            16, 145, self.w - 32, "Set output tags", lambda: self.app.edit_tags(self.key), "edit"
        )
        y = 186
        for name in self.n["tags"]:
            self.port(True, name, y, name)
            y += 33
        if not self.n["tags"]:
            self.caption("Run to discover XML tags", y, True)
            y += 33
        return y - 10

    def chat_card(self):
        for i, (port, title) in enumerate(
            [
                ("system", "System"),
                ("history", "History"),
                ("user", "User"),
                ("image", "Image (optional)"),
            ]
        ):
            self.port(False, port, 65 + 30 * i, title)
        self.caption(self.n["provider"] + " / " + self.n["model"], 191, muted=False)
        self.action(
            16,
            231,
            self.w - 32,
            "Request settings",
            lambda: self.app.request_options(self.key),
            "tune",
        )
        self.port(True, "reply", 276, "Reply")
        self.port(True, "thinking", 310, "Thinking")
        return 334

    def generation_card(self):
        cfg = {**DEFAULT_GENERATION, **self.n}
        self.port(False, "text", 69, "Prompt")
        self.port(True, "image", 69, "Image")
        self.port(False, "negative", 102, "Negative prompt (optional)")
        holder = label("Run to generate an image", self)
        holder.setGeometry(16, 125, self.w - 32, 248)
        thumbnail(holder, self.n.get("image"), self.w - 34, 246)
        self.caption(
            f"{cfg['width']} x {cfg['height']}    /    {cfg['steps']} steps    /    CFG {cfg['cfg']:g}",
            395,
        )
        self.action(
            16,
            436,
            self.w - 86,
            "Generation settings",
            lambda: self.app.generation_options(self.key),
            "tune",
        )
        more = self.action(
            self.w - 54,
            436,
            38,
            "",
            lambda: self.app.image_actions(self.key),
            "dots",
            tip="Full screen, copy or save image",
        )
        more.setEnabled(bool(self.n.get("image")))
        return 467

    def image_card(self):
        generated = self.kind == "generate"
        self.port(True, "image", 69, "Image")
        if generated:
            self.port(False, "text", 69, "Prompt")
        holder = label("Load preview" if generated else "Choose or paste an image", self)
        holder.setGeometry(16, 93, self.w - 32, 130)
        thumbnail(holder, self.n.get("image"), self.w - 34, 128)
        self.action(
            16,
            253,
            112,
            "Load preview" if generated else "Choose",
            lambda: self.app.load_image(self.key),
        )
        self.action(137, 253, 84, "Paste", lambda: self.app.load_image(self.key, True))
        more = self.action(
            self.w - 49,
            253,
            31,
            "",
            lambda: self.app.image_actions(self.key),
            "dots",
            tip="Image actions",
        )
        more.setEnabled(bool(self.n.get("image")))
        if not generated:
            self.port(True, "caption", 292, "Caption")
            field = QPlainTextEdit(self)
            field.setPlaceholderText("Optional text caption…")
            field.setGeometry(16, 311, self.w - 32, 74)
            field.setPlainText(self.n.get("text", ""))
            field.textChanged.connect(lambda: self.app.input_text(self.key, field.toPlainText()))
            return 400
        return 282


class Lite(QScrollArea):
    """A form for the exact same working copy, never a second graph."""

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.setWidgetResizable(True)

    def rebuild(self):
        body = QWidget()
        body.setObjectName("lite")
        layout = QVBoxLayout(body)
        layout.setContentsMargins(42, 30, 42, 30)
        layout.setSpacing(20)
        layout.addWidget(label(self.app.doc["name"], name="title"))
        marked = [n for n in self.app.doc["nodes"] if n["lite"]]
        if not marked:
            layout.addWidget(
                label("Use a node’s menu in Editor to make it available in Lite Mode.", name="hint")
            )
        for node in marked:
            key, kind = node["id"], node["kind"]
            panel = QFrame()
            panel.setObjectName("liteCard")
            wrap = QVBoxLayout(panel)
            wrap.setContentsMargins(15, 13, 15, 15)
            bar = QHBoxLayout()
            ico = label()
            ico.setPixmap(pixmap(kind, COLORS[kind], 20))
            bar.addWidget(ico)
            bar.addWidget(label(node["label"], name="title"))
            bar.addStretch()
            bar.addWidget(label(TITLES[kind], name="hint"))
            wrap.addLayout(bar)
            if kind in IMAGE_KINDS:
                pic = label("Run to generate an image" if kind in HORDE_MODELS else "Image preview")
                pic.setFixedHeight(200)
                thumbnail(pic, node.get("image"), 420, 196)
                wrap.addWidget(pic)
                if kind in HORDE_MODELS:
                    bar.addWidget(
                        button("Settings", "tune", lambda k=key: self.app.generation_options(k))
                    )
                else:
                    bar.addWidget(button("Choose", callback=lambda k=key: self.app.load_image(k)))
                    bar.addWidget(
                        button("Paste", callback=lambda k=key: self.app.load_image(k, True))
                    )
                if kind == "image":
                    caption = QPlainTextEdit()
                    caption.setPlainText(node.get("text", ""))
                    caption.setPlaceholderText("Optional text caption…")
                    caption.setFixedHeight(90)
                    caption.textChanged.connect(
                        lambda k=key, f=caption: self.app.input_text(k, f.toPlainText())
                    )
                    wrap.addWidget(caption)
                if node.get("image"):
                    bar.addWidget(
                        button(symbol="dots", callback=lambda k=key: self.app.image_actions(k))
                    )
            else:
                field = QPlainTextEdit()
                value = node.get("text", "")
                if kind not in ("text", "display"):
                    outputs = self.app.results.get(key, {})
                    value = "\n\n".join(f"{k}: {v}" for k, v in outputs.items())
                field.setPlainText(value)
                field.setReadOnly(kind != "text")
                field.setPlaceholderText("Enter text…" if kind == "text" else "Run to see output…")
                field.setMinimumHeight(135 if kind == "text" else 185)
                field.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
                wrap.addWidget(field)
                if kind == "text":
                    field.textChanged.connect(
                        lambda k=key, f=field: self.app.input_text(k, f.toPlainText())
                    )
                else:
                    bar.addWidget(
                        button("Copy", "copy", lambda f=field: self.app.copy(f.toPlainText()))
                    )
            layout.addWidget(panel)
        layout.addStretch(1)
        self.setWidget(body)
