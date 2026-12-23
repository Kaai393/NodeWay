"""Native widget cards embedded in the scene and a separate, lightweight form."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QCursor, QFontMetrics
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QPlainTextEdit,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .adjustments import edit_adjustments
from .card_editor import choose_card, edit_fields, field_values, portrait
from .card_layout import CardLayout
from .controls import LoraControl, ResizeControl, SizeControl, dynamic_toggle
from .dialogs import image_pixmap
from .horde import SCHEDULER
from .model import (
    DEFAULT_SAMPLER,
    HORDE_MODELS,
    IMAGE_KINDS,
    IMAGE_VIEWS,
    LLM_KINDS,
    LORA_PORTS,
    SEPARATORS,
    SPLIT_SEPARATORS,
    ST_FIELDS,
    ST_KINDS,
    TEXT_TOOLS,
    TITLES,
    VISION_PORTS,
    generation_defaults,
    incoming,
    min_image_count,
    node_by_id,
    ports,
    size_links,
)
from .sizes import horde_pixels
from .visuals import COLORS, button, gradient, label, pixmap
from .wildcards import list_banks, scan_bank

WIDTHS = {
    "text": 306,
    "read_text": 306,
    "save_text": 306,
    "image": 326,
    "size": 346,
    "display_image": 326,
    "save_image": 326,
    "read_st_card": 340,
    "write_st_card": 340,
    "combine": 270,
    "llm": 306,
    "text_completion": 312,
    "xml": 288,
    "replace": 306,
    "extract": 306,
    "filter": 306,
    "listfilter": 306,
    "split": 278,
    "stats": 288,
    "sort": 288,
    "truncate": 288,
    "normalize": 326,
    "case": 252,
    "shuffle": 306,
    "wrap": 288,
    "number": 288,
    "wordfreq": 326,
    "diff": 306,
    "template": 306,
    "slice": 288,
    "indent": 288,
    "join": 278,
    "dedupe": 250,
    "reverse": 250,
    "escape": 306,
    "jsonfmt": 306,
    "jsonget": 306,
    "mdtext": 306,
    "repeat": 306,
    "pad": 288,
    "interleave": 288,
    "hash": 306,
    "display": 310,
    "lora": 316,
    "anima": 326,
    "krea": 326,
    "moss": 326,
    "read_metadata": 326,
    "strip_metadata": 326,
    "postprocessing": 326,
    "chat_input": 282,
    "history": 296,
    "return": 320,
    "wildcards_read": 306,
    "wildcards_write": 312,
}


def elide(widget, text, width):
    return QFontMetrics(widget.font()).elidedText(text, Qt.TextElideMode.ElideRight, width)


def bank_control(app, node, parent=None):
    """Shared bank selector for the Read and Write Wildcards Bank nodes."""
    box = QComboBox(parent)
    box.setAccessibleName("Wildcards bank")
    banks = list_banks(app.store.root)
    current = node.get("bank", "")
    if current and current not in banks:
        banks.append(current)
    box.addItem("wildcards (root)", "")
    for name in banks[1:]:
        box.addItem(name, name)
    index = box.findData(current)
    box.setCurrentIndex(max(0, index))
    box.setToolTip(
        "The wildcards folder itself, or one subfolder used as a separate bank."
    )
    box.currentIndexChanged.connect(
        lambda i: app.patch(node["id"], {"bank": box.itemData(i)}, False)
    )
    return box


def thumbnail(target, content, width, height):
    dimensions = None
    target.nw_image = content
    if content:
        photo = image_pixmap(content)
        if not photo.isNull():
            dimensions = photo.width(), photo.height()
            target.setPixmap(
                photo.scaled(
                    width,
                    height,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
    target.setAlignment(Qt.AlignmentFlag.AlignCenter)
    target.setStyleSheet("background:#1a1b23; border-radius:5px; color:#bbb;")
    if dimensions:
        target.setToolTip(f"{dimensions[0]} × {dimensions[1]} pixels")
    elif content:
        target.setText("Unreadable image")
    return dimensions


def metadata_field(parent, result):
    field = QPlainTextEdit(parent)
    field.setReadOnly(True)
    field.setAccessibleName("Image metadata")
    field.setPlainText(result.get("metadata", ""))
    field.setPlaceholderText("No metadata found" if result else "Connect an image and run")
    return field


def image_required(app, node, parent=None):
    check = QCheckBox("Required", parent)
    check.setChecked(node.get("required", False))
    check.setToolTip("Block Run before any API calls if this image is empty.")
    check.toggled.connect(lambda on: app.patch(node["id"], {"required": on}, False))
    return check


class Card(QFrame):
    def __init__(self, app, node):
        super().__init__()
        self.setObjectName("card")
        self.app = app
        self.n = node
        self.key, self.kind = node["id"], node["kind"]
        self.w = WIDTHS[self.kind]
        self.sockets = {}
        self.flex = None
        self.flex_min = 0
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
        self.heading, self.title = heading, title
        self.more, self.collapse = more, collapse
        if node.get("collapsed"):
            for output in (False, True):
                names = ports(node, output)
                for i, name in enumerate(names):
                    self.sockets[output, name] = (i + 1) * 44 / (len(names) + 1)
            height = 45
        elif self.kind == "text":
            height = self.text_card()
        elif self.kind in ("wildcards_read", "wildcards_write"):
            height = self.wildcards_card()
        elif self.kind == "read_text":
            height = self.read_text_card()
        elif self.kind == "save_text":
            height = self.save_text_card()
        elif self.kind == "combine":
            height = self.combine_card()
        elif self.kind in LLM_KINDS:
            height = self.request_card()
        elif self.kind == "lora":
            control = LoraControl(app, node, self)
            control.setGeometry(16, 57, self.w - 32, max(165, control.sizeHint().height()))
            self.flex, self.flex_min = control, control.height()
            self.port(True, "lora", 67)
            height = control.height() + 74
        elif self.kind == "xml":
            height = self.xml_card()
        elif self.kind == "replace":
            height = self.replace_card()
        elif self.kind == "extract":
            height = self.extract_card()
        elif self.kind == "stats":
            height = self.stats_card()
        elif self.kind == "sort":
            height = self.sort_card()
        elif self.kind == "truncate":
            height = self.truncate_card()
        elif self.kind == "normalize":
            height = self.normalize_card()
        elif self.kind == "case":
            height = self.case_card()
        elif self.kind == "shuffle":
            height = self.shuffle_card()
        elif self.kind == "wrap":
            height = self.wrap_card()
        elif self.kind == "number":
            height = self.number_card()
        elif self.kind == "wordfreq":
            height = self.wordfreq_card()
        elif self.kind == "diff":
            height = self.diff_card()
        elif self.kind == "template":
            height = self.template_card()
        elif self.kind == "slice":
            height = self.slice_card()
        elif self.kind == "indent":
            height = self.indent_card()
        elif self.kind == "escape":
            height = self.escape_card()
        elif self.kind == "jsonfmt":
            height = self.jsonfmt_card()
        elif self.kind == "jsonget":
            height = self.jsonget_card()
        elif self.kind == "mdtext":
            height = self.mdtext_card()
        elif self.kind == "repeat":
            height = self.repeat_card()
        elif self.kind == "pad":
            height = self.pad_card()
        elif self.kind == "interleave":
            height = self.interleave_card()
        elif self.kind == "hash":
            height = self.hash_card()
        elif self.kind == "split":
            height = self.split_card()
        elif self.kind == "filter":
            height = self.filter_card()
        elif self.kind == "listfilter":
            height = self.listfilter_card()
        elif self.kind == "join":
            height = self.join_card()
        elif self.kind == "dedupe":
            height = self.dedupe_card()
        elif self.kind == "reverse":
            height = self.reverse_card()
        elif self.kind == "read_metadata":
            height = self.metadata_card()
        elif self.kind == "size":
            SizeControl(app, node, self).setGeometry(16, 58, self.w - 32, 67)
            self.port(True, "width", 153, f"Width    {node['width']}")
            self.port(True, "height", 184, f"Height    {node['height']}")
            height = 207
        elif self.kind in ST_KINDS:
            height = self.st_card()
        elif self.kind in IMAGE_VIEWS:
            height = self.output_card()
        elif self.kind in HORDE_MODELS:
            height = self.generation_card()
        elif self.kind == "chat_input":
            self.port(True, "text", 70, "Latest user message")
            self.caption("Plain text from the active conversation", 100)
            self.action(16, 144, self.w - 32, "Open Chat", lambda: app.switch(2), "chat")
            height = 176
        elif self.kind == "history":
            self.port(False, "post", 70, "Post (optional)")
            self.port(True, "history", 70, "History")
            limit = node.get("historyLimit")
            caption = (f"Latest {limit} user turns" if limit else "All turns") + " · Active chat"
            self.caption(caption, 106)
            self.action(
                16,
                150,
                self.w - 32,
                "History settings",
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
        self.metrics = CardLayout(self, height)
        self.metrics.apply(self, node.get("nodeWidth", self.w), node.get("nodeHeight", height))

    @staticmethod
    def refresh_thumbnail(target):
        thumbnail(target, target.nw_image, target.width() - 2, target.height() - 2)

    def caption(self, name, y, right=False, muted=True, width=None, anchor="fill"):
        lbl = label("", self, "muted" if muted else "")
        w = width or (self.w - 34)
        lbl.setGeometry(self.w - 17 - w if right else 17, y - 13, w, 26)
        if right:
            lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        lbl.nw_anchor = anchor
        lbl.nw_elide = (name, 0)
        lbl.setText(elide(lbl, name, w))
        return lbl

    def port(self, output, name, y, text=None):
        self.sockets[output, name] = y
        if text:
            self.caption(text, y, output, width=self.w - 34)

    def action(self, x, y, width, text, fn, symbol=None, flat=False, tip="", anchor="fill"):
        btn = button(text, symbol, fn, tip=tip, flat=flat, parent=self)
        btn.nw_anchor = "right" if width == 31 else anchor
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
        edit.nw_elide = (title, 46)
        field = QPlainTextEdit(self)
        self.flex, self.flex_min = field, 64
        field.setPlainText(self.n.get("text", ""))
        field.setPlaceholderText("Enter text…" if source else "Run to display text…")
        field.setReadOnly(not source)
        field.setGeometry(14, 90, self.w - 28, 106 if source else 196)
        if source:
            check = dynamic_toggle(self.app, self.n, self)
            check.setGeometry(16, 204, 166, 26)
            check.nw_anchor = "left"
            count = self.caption(
                f"{len(field.toPlainText()):,} chars", 217, True, width=101, anchor="right"
            )
            count.nw_elide = None

            def change():
                value = field.toPlainText()
                words = len(value.split())
                count.setText(f"{len(value):,} chars · {words:,} words")
                self.app.input_text(self.key, value)

            field.textChanged.connect(change)
            return 241
        words = len(field.toPlainText().split())
        note = f"{words:,} words · {len(field.toPlainText()):,} chars"
        self.caption(note, 315)
        self.action(
            self.w - 101,
            315,
            86,
            "Copy",
            lambda: self.app.copy(field.toPlainText()),
            "copy",
            anchor="right",
        )
        return 342

    def read_text_card(self):
        """Load a UTF-8 file; its contents are embedded in the workflow."""
        self.port(True, "text", 68, "Text")
        self.action(
            16,
            100,
            self.w - 32,
            "Choose file…",
            lambda: self.app.load_text(self.key),
            "folder",
            tip="Load a UTF-8 text file into this workflow",
        )
        field = QPlainTextEdit(self)
        self.flex, self.flex_min = field, 64
        field.setReadOnly(True)
        field.setAccessibleName("Loaded text")
        field.setPlainText(self.n.get("text", ""))
        field.setPlaceholderText("Choose a UTF-8 text file to load it here…")
        field.setGeometry(14, 122, self.w - 28, 130)
        count = len(self.n.get("text", ""))
        note = (
            f"{count:,} characters · embedded in the workflow"
            if count
            else "Nothing loaded yet; the file is copied, not linked"
        )
        self.caption(note, 270, True).setToolTip(note)
        return 294

    def save_text_card(self):
        """Write the wired text to a new exports/ file after a successful run."""
        self.port(False, "text", 68, "Text")
        self.port(True, "text", 68, "Text")
        result = self.app.results.get(self.key, {})
        name = result.get("filename")
        note = (
            f"exports/{name} · {len(result.get('text', '')):,} characters"
            if name
            else "Run saves the wired text to exports/"
        )
        self.caption(note, 108, True).setToolTip(note)
        hint = "A new file per successful run · next to nw.py · never overwrites"
        self.caption(hint, 148, True).setToolTip(hint)
        return 172

    def wildcards_card(self):
        """The whole wildcards folder, or one subfolder, as a portable bank."""
        writer = self.kind == "wildcards_write"
        bank = self.n.get("bank", "")
        if writer:
            self.port(False, "text", 68, "Bank text")
            self.port(True, "report", 196, "Report")
            self.port(True, "files", 229, "Files")
            self.port(True, "deleted", 262, "Deleted")
        else:
            self.port(True, "text", 68, "Bank text")
            self.port(True, "count", 101, "Files")
        self.caption("Bank", 140 if writer else 135, muted=False, width=40, anchor="left")
        selector = bank_control(self.app, self.n, self)
        selector.setGeometry(64, 122 if writer else 117, self.w - 80, 32)
        if writer:
            allow = QCheckBox("Allow deleting files and folders", self)
            allow.setChecked(self.n.get("allowDelete", True))
            allow.setToolTip(
                "## DELETE FILE and ## DELETE FOLDER markers remove obsolete wildcards."
            )
            allow.setGeometry(17, 160, self.w - 34, 26)
            allow.toggled.connect(
                lambda on: self.app.patch(self.key, {"allowDelete": on}, False)
            )
            self.action(
                17,
                220,
                self.w - 96,
                "Open Manager",
                lambda: self.app.show_manager(bank),
                "wildmap",
                tip="Edit this bank as a graph in the Wildcards tab (Ctrl+5)",
            )
            result = self.app.results.get(self.key, {})
            note = result.get("report") or "Run rewrites this bank after a successful check"
            self.caption(note, 296, True).setToolTip(note)
            return 318
        try:
            cards = scan_bank(self.app.store.root, bank)
            entries = sum(card.entries for card in cards)
            stats = f"{len(cards)} files · {entries:,} entries" if cards else "Empty bank"
        except Exception as exc:  # never block drawing on a broken folder
            stats = str(exc)
        self.caption(stats, 168, True).setToolTip(stats)
        self.action(
            17,
            214,
            self.w - 96,
            "Open Manager",
            lambda: self.app.show_manager(bank),
            "wildmap",
            tip="Edit this bank as a graph in the Wildcards tab (Ctrl+5)",
        )
        return 244

    def combine_card(self):
        y = 79
        for i, row in enumerate(self.n["entries"]):
            link = incoming(self.app.doc, self.n, row["id"])
            name = f"Input {i + 1}"
            if link:
                source = node_by_id(self.app.doc, link["from"])
                name = source["label"]
                if len(ports(source, True)) > 1:
                    port = link["port"]
                    field = ST_FIELDS.get(port, port) if source["kind"] in ST_KINDS else port
                    name += " · " + field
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
            item.nw_elide = (name, 50)
            item.setStyleSheet("text-align:left; background:#21222c;")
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
        self.caption("Separator", y, muted=False, width=83, anchor="left")
        separator = QComboBox(self)
        separator.setGeometry(105, y - 16, self.w - 121, 32)
        value = self.n.get("separator", "\n\n")
        selected = next((k for k, v in SEPARATORS.items() if v == value), "Custom…")
        separator.addItems([*SEPARATORS, "Custom…"])
        separator.setCurrentText(selected)
        separator.textActivated.connect(lambda text: self.app.separator(self.key, text, value))
        y += 36
        skip = QCheckBox("Skip empty rows", self)
        skip.setChecked(self.n.get("skipEmpty", False))
        skip.setToolTip("Leave out rows whose connected value is blank or only spaces.")
        skip.setGeometry(17, y - 13, self.w - 34, 26)
        skip.toggled.connect(lambda on: self.app.patch(self.key, {"skipEmpty": on}, False))
        y += 34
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
        check = QCheckBox("Validate image prompts", self)
        check.setChecked(self.n.get("promptCheck", False))
        check.setToolTip(
            "Require one distinct, nonempty positive prompt per preset tag before starting any image job. Ignore other outputs."
        )
        check.setGeometry(17, 119, self.w - 34, 26)
        check.toggled.connect(lambda on: self.app.patch(self.key, {"promptCheck": on}, False))
        self.action(
            16, 171, self.w - 32, "Set output tags", lambda: self.app.edit_tags(self.key), "edit"
        )
        y = 212
        for name in self.n["tags"]:
            self.port(True, name, y, name)
            y += 33
        if not self.n["tags"]:
            self.caption("Run to discover XML tags", y, True)
            y += 33
        return y - 10

    def request_card(self):
        if self.kind == "llm":
            self.port(False, "system", 65, "System")
            self.port(False, "history", 95, "History")
            self.port(False, "user", 125, "User")
            count = self.n.get("imageCount", 1)
            for i, port in enumerate(VISION_PORTS[:count]):
                self.port(False, port, 155 + 24 * i, f"Image {i + 1}")
            for delta, symbol, x in ((-1, "minus", 85), (1, "plus", 49)):
                control = self.action(
                    self.w - x,
                    155,
                    31,
                    "",
                    lambda step=delta: self.app.patch(self.key, {"imageCount": count + step}),
                    symbol,
                    tip="Add image input" if delta == 1 else "Remove last unwired image input",
                )
                control.setEnabled(
                    count < 5 if delta == 1 else count > min_image_count(self.app.doc, self.n)
                )
            first = self.n.get("imagesFirst", False)
            placement = self.action(
                85,
                155,
                self.w - 173,
                "Before text" if first else "After text",
                lambda: self.app.patch(self.key, {"imagesFirst": not first}),
                flat=True,
                tip="Switch image position in the user message",
            )
            placement.setStyleSheet("color:#bdaaff; padding:1px;")
            self.port(True, "reply", 65, "Reply")
            self.port(True, "thinking", 95, "Thinking")
            option, y = "prefill", 185 + 24 * (count - 1)
            hint = "Start the assistant response..."
        else:
            self.port(False, "prompt", 65, "Prompt")
            self.port(True, "text", 65, "Text")
            self.port(True, "logprobs", 95, "Logprobs")
            option, y = "suffix", 95
            hint = "Text after the insertion..."
        self.port(False, option, y, option.title() + " (optional)")
        link = incoming(self.app.doc, self.n, option)
        if link:
            source = node_by_id(self.app.doc, link["from"])
            self.caption("Wired: " + source["label"], y + 29).setToolTip(source["label"])
            y += 54
        else:
            field = QPlainTextEdit(self)
            self.flex, self.flex_min = field, 48
            field.setAccessibleName(option.title())
            field.setPlaceholderText(hint)
            field.setPlainText(self.n.get(option, ""))
            field.setGeometry(16, y + 17, self.w - 32, 55)
            field.textChanged.connect(
                lambda: self.app.patch(
                    self.key, {option: field.toPlainText()}, False, (self.key, option)
                )
            )
            y += 92
        model = self.n["model"] or "Choose a model in settings"
        if self.kind == "llm" and self.n.get("system") and not incoming(self.app.doc, self.n, "system"):
            note = "System prompt set locally · Request settings"
            self.caption(note, y, True).setToolTip(self.n["system"][:200])
            y += 30
        self.caption(model, y, muted=False).setToolTip(model)
        self.action(
            16,
            y + 36,
            self.w - 32,
            "Request settings",
            lambda: self.app.request_options(self.key),
            "tune",
        )
        return y + 67

    def generation_card(self):
        cfg = {**generation_defaults(self.kind), **self.n}
        self.port(False, "text", 65, "Prompt")
        self.port(True, "image", 65, "Image")
        self.port(False, "negative", 94, "Negative prompt (optional)")
        wired = size_links(self.app.doc, self.n)
        for key, y in (("width", 124), ("height", 153)):
            value = horde_pixels(wired.get(key, cfg[key]))
            self.port(False, key, y)
            title = f"{key.title()}   {value} px"
            self.caption(title, y, width=118, anchor="left").setToolTip(
                title + (" (wired)" if key in wired else "")
            )
        for i, port in enumerate(LORA_PORTS, 1):
            y = 155 + 29 * i
            self.port(False, port, y)
            link = incoming(self.app.doc, self.n, port)
            title = f"LoRA {i}"
            hint = "Optional LoRA, applied in numbered order"
            if link:
                name = node_by_id(self.app.doc, link["from"])["label"]
                title, hint = f"{i}. {name}", f"LoRA {i}: {name}"
            self.caption(title, y, muted=not link, width=118, anchor="left").setToolTip(hint)
        holder = label("Run to generate", self)
        holder.setGeometry(142, 114, self.w - 158, 198)
        self.flex, self.flex_min = holder, 198
        value = self.app.image_value(self.key)
        thumbnail(holder, value, self.w - 160, 196)
        sampler = cfg["sampler"] or DEFAULT_SAMPLER
        note = f"{sampler}  /  {SCHEDULER}  /  {cfg['steps']} steps  /  CFG {cfg['cfg']:g}"
        self.caption(note, 335).setToolTip(note)
        self.action(
            16,
            375,
            self.w - 86,
            "Generation settings",
            lambda: self.app.generation_options(self.key),
            "tune",
        )
        more = self.action(
            self.w - 54,
            375,
            38,
            "",
            lambda: self.app.image_actions(self.key),
            "dots",
            tip="Full screen, copy or save image",
            anchor="right",
        )
        more.setEnabled(bool(value))
        return 405

    def st_card(self):
        reader = self.kind == "read_st_card"
        key, app = self.key, self.app
        fields = field_values(app, self.n)
        linked = incoming(app.doc, self.n, "image")
        image = portrait(app, self.n)
        result = app.results.get(key, {})
        self.port(False, "image", 67, "Card PNG (optional)" if reader else "Portrait")
        self.port(True, "image", 67, "Portrait" if reader else "Card PNG")
        photo = label("PNG" if reader else "Image", self)
        photo.setGeometry(16, 87, 72, 85)
        photo.nw_anchor = "left"
        thumbnail(photo, image, 70, 83)
        name = fields.get("name") or (
            "Unnamed character" if fields else "No card loaded" if reader else "New character"
        )
        if not reader and incoming(app.doc, self.n, "name"):
            name = "Name from connection"
        if reader:
            note = (
                "Connected PNG · Run to read"
                if linked
                else f"{self.n.get('stVersion', '')}  ·  {sum(bool(t) for t in fields.values())} fields"
                if fields
                else "Choose a PNG or JSON file"
            )
        else:
            note = "Run saves V2 + V3 in images/"
            if result.get("filename"):
                note = "images/" + result["filename"]
        for y, value in ((97, name), (121, note)):
            text = self.caption(value, y, True, y != 97, self.w - 118)
            text.setAlignment(Qt.AlignmentFlag.AlignVCenter)
            text.setToolTip(value)
        load = self.action(
            100,
            157,
            self.w - 155,
            "Load card" if reader else "Choose portrait",
            lambda: choose_card(app, key) if reader else app.load_image(key),
            "folder",
        )
        load.setEnabled(not linked)
        if linked:
            load.setToolTip("Disconnect the image input to use a local file")
        more = self.action(
            self.w - 47,
            157,
            31,
            "",
            lambda: app.image_actions(key),
            "dots",
            tip="Full screen, copy or save image",
        )
        more.setEnabled(bool(image or (reader and fields)))
        edit = self.action(
            16,
            202,
            self.w - 32,
            "View definitions" if reader else "Edit definitions",
            lambda: edit_fields(app, key),
            "display" if reader else "edit",
        )
        edit.setEnabled(not reader or bool(fields))
        expanded = self.n.get("extraPorts", False)
        wired = {
            link["port" if reader else "input"]
            for link in app.doc["links"]
            if link["from" if reader else "to"] == key
        }
        y = 239
        hidden = 0
        for i, (port, title) in enumerate(ST_FIELDS.items()):
            if i >= 6 and not expanded and port not in wired:
                hidden += 1
                continue
            self.port(reader, port, y)
            item = self.action(
                self.w - 209 if reader else 13,
                y,
                196,
                title,
                lambda p=port: edit_fields(app, key, p),
                flat=True,
                tip=port + ("  ·  connected" if port in wired else ""),
            )
            item.setEnabled(not reader or bool(fields))
            item.setGeometry(item.x(), y - 13, 196, 26)
            item.nw_anchor = "right" if reader else "left"
            align = "right" if reader else "left"
            item.setStyleSheet(f"text-align:{align}; padding:2px 3px; font-size:12px;")
            value = fields.get(port, "").replace("\n", " ")
            if not reader and port in wired:
                value = "Connected"
            self.caption(value[:120] or "—", y, not reader, width=self.w - 238)
            y += 28
        if expanded or hidden:
            self.action(
                16,
                y + 6,
                self.w - 32,
                "Fewer fields" if expanded else f"{hidden} more fields",
                lambda: app.patch(key, {"extraPorts": not expanded}),
                "up" if expanded else "down",
                True,
            )
            y += 29
        return y + 6

    def replace_card(self):
        """Find and swap text. Fields stay editable without rebuilding the card."""
        self.port(False, "text", 68, "Text")
        self.port(True, "text", 68, "Text")
        self.port(True, "count", 98, "Replaced")
        holder = QWidget(self)
        box = QVBoxLayout(holder)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(6)
        pattern = QPlainTextEdit()
        pattern.setAccessibleName("Search for")
        pattern.setPlaceholderText("Search for…")
        pattern.setPlainText(self.n.get("pattern", ""))
        box.addWidget(pattern, 2)
        replacement = QPlainTextEdit()
        replacement.setAccessibleName("Replace with")
        replacement.setPlaceholderText("Replace with…")
        replacement.setPlainText(self.n.get("replacement", ""))
        box.addWidget(replacement, 2)
        flags = QHBoxLayout()
        regex = QCheckBox("Regex")
        regex.setChecked(self.n.get("isRegex", False))
        regex.setToolTip("Treat the search as a regular expression with groups like \\1")
        icase = QCheckBox("Ignore case")
        icase.setChecked(self.n.get("ignoreCase", False))
        lines = QCheckBox("Lines")
        lines.setChecked(self.n.get("multiline", False))
        lines.setToolTip("Match ^ and $ at every line start and end")
        flags.addWidget(regex)
        flags.addWidget(icase)
        flags.addWidget(lines)
        flags.addStretch()
        box.addLayout(flags)
        # Start below the Replaced label row so that port caption stays visible.
        holder.setGeometry(16, 118, self.w - 32, 152)
        self.flex, self.flex_min = holder, 100
        pattern.textChanged.connect(
            lambda: self.app.patch(
                self.key, {"pattern": pattern.toPlainText()}, False, (self.key, "pattern")
            )
        )
        replacement.textChanged.connect(
            lambda: self.app.patch(
                self.key, {"replacement": replacement.toPlainText()}, False, (self.key, "replace")
            )
        )
        regex.toggled.connect(lambda on: self.app.patch(self.key, {"isRegex": on}, False))
        icase.toggled.connect(lambda on: self.app.patch(self.key, {"ignoreCase": on}, False))
        lines.toggled.connect(lambda on: self.app.patch(self.key, {"multiline": on}, False))
        mode = ("Regex" if self.n.get("isRegex") else "Literal") + (
            " · ignore case" if self.n.get("ignoreCase") else ""
        ) + (" · lines" if self.n.get("multiline") else "")
        self.caption(mode, 286, muted=False, width=166, anchor="left").setToolTip(
            mode
            + "\nLiteral mode finds exactly what you type. Regex uses group references in the replacement."
        )
        result = self.app.results.get(self.key, {}).get("count")
        note = f"{result} replaced" if result else "Run replaces every match"
        self.caption(note, 286, True, width=self.w - 209).setToolTip(note)
        return 312

    def extract_card(self):
        """Pull matches out of the connected text, joined by a separator."""
        self.port(False, "text", 68, "Text")
        self.port(True, "text", 68, "Matches")
        self.port(True, "count", 98, "Found")
        holder = QWidget(self)
        box = QVBoxLayout(holder)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(6)
        pattern = QPlainTextEdit()
        pattern.setAccessibleName("Search for")
        pattern.setPlaceholderText("Search for…")
        pattern.setPlainText(self.n.get("pattern", ""))
        box.addWidget(pattern, 2)
        flags = QHBoxLayout()
        regex = QCheckBox("Regex")
        regex.setChecked(self.n.get("isRegex", False))
        regex.setToolTip("Regular expressions support capture groups and classes like \\d")
        icase = QCheckBox("Ignore case")
        icase.setChecked(self.n.get("ignoreCase", False))
        lines = QCheckBox("Lines")
        lines.setChecked(self.n.get("multiline", False))
        lines.setToolTip("Match ^ and $ at every line start and end")
        flags.addWidget(regex)
        flags.addWidget(icase)
        flags.addWidget(lines)
        flags.addStretch()
        box.addLayout(flags)
        # Start below the Found label row so that port caption stays visible.
        holder.setGeometry(16, 118, self.w - 32, 118)
        self.flex, self.flex_min = holder, 100
        pattern.textChanged.connect(
            lambda: self.app.patch(
                self.key, {"pattern": pattern.toPlainText()}, False, (self.key, "pattern")
            )
        )
        regex.toggled.connect(lambda on: self.app.patch(self.key, {"isRegex": on}, False))
        icase.toggled.connect(lambda on: self.app.patch(self.key, {"ignoreCase": on}, False))
        lines.toggled.connect(lambda on: self.app.patch(self.key, {"multiline": on}, False))
        y = 252
        self.caption("Separator", y, muted=False, width=83, anchor="left")
        separator = QComboBox(self)
        separator.setGeometry(105, y - 16, self.w - 121, 32)
        value = self.n.get("separator", "\n")
        selected = next((k for k, v in SEPARATORS.items() if v == value), "Custom…")
        separator.addItems([*SEPARATORS, "Custom…"])
        separator.setCurrentText(selected)
        separator.textActivated.connect(
            lambda text: self.app.separator(self.key, text, value)
        )
        y += 34
        self.caption("Capture group", y, muted=False, width=118, anchor="left")
        group = QSpinBox(self)
        group.setAccessibleName("Capture group")
        group.setGeometry(129, y - 16, 74, 32)
        group.setRange(0, 9)
        group.setValue(self.n.get("capture", 0))
        group.setToolTip("0 keeps the whole match. Capture groups need a regex pattern.")
        group.valueChanged.connect(
            lambda value: self.app.patch(self.key, {"capture": value}, False)
        )
        y += 38
        result = self.app.results.get(self.key, {}).get("count")
        self.caption(
            f"{result} matches" if result else "Run collects every match", y, True
        ).setToolTip("The Matches port holds the joined result")
        return y + 24

    def stats_card(self):
        """Measure the connected text and show the report on the card."""
        self.port(False, "text", 68, "Text")
        self.port(True, "text", 68, "Text")
        report = QPlainTextEdit(self)
        report.setReadOnly(True)
        report.setAccessibleName("Text statistics")
        value = self.app.results.get(self.key, {}).get("text")
        report.setPlainText(value or "")
        report.setPlaceholderText("Connect text and run to measure…")
        report.setGeometry(16, 84, self.w - 32, 122)
        self.flex, self.flex_min = report, 64
        self.action(
            16,
            224,
            86,
            "Copy",
            lambda: self.app.copy(report.toPlainText()),
            "copy",
            anchor="left",
        ).setEnabled(bool(value))
        self.caption(
            "Words, characters, lines, sentences and reading time",
            224,
            True,
            width=self.w - 130,
        )
        return 250

    def sort_card(self):
        """Reorder whole lines, optionally dropping duplicates."""
        self.port(False, "text", 68, "Text")
        self.port(True, "text", 68, "Text")
        self.caption("Order", 96, muted=False, width=54, anchor="left")
        order = QComboBox(self)
        order.setAccessibleName("Sort order")
        order.addItem("A → Z", "az")
        order.addItem("Z → A", "za")
        order.addItem("Shortest", "short")
        order.addItem("Longest", "long")
        order.setCurrentIndex(max(0, order.findData(self.n.get("order", "az"))))
        order.setGeometry(76, 83, 110, 32)
        order.setToolTip(
            "Length order compares line length; equally long lines fall back to A → Z."
        )
        order.currentIndexChanged.connect(
            lambda index: self.app.patch(
                self.key, {"order": order.itemData(index)}, False, (self.key, "order")
            )
        )
        unique = QCheckBox("Unique lines", self)
        unique.setChecked(self.n.get("unique", False))
        unique.setToolTip("Keep the first copy of each line before sorting.")
        unique.setGeometry(17, 130, 118, 26)
        unique.toggled.connect(lambda on: self.app.patch(self.key, {"unique": on}, False))
        fold = QCheckBox("Ignore case", self)
        fold.setChecked(self.n.get("ignoreCase", False))
        fold.setToolTip("Compare letters case-insensitively; keep the original text of each line.")
        fold.setGeometry(150, 130, 122, 26)
        fold.toggled.connect(lambda on: self.app.patch(self.key, {"ignoreCase": on}, False))
        natural = QCheckBox("Natural numbers", self)
        natural.setChecked(self.n.get("natural", False))
        natural.setToolTip(
            "Compare digit runs as numbers, so page 2 sorts before page 10. "
            "In length order it breaks ties between equally long lines."
        )
        natural.setGeometry(17, 164, 170, 26)
        natural.toggled.connect(lambda on: self.app.patch(self.key, {"natural": on}, False))
        result = self.app.results.get(self.key, {}).get("text")
        count = len(result.splitlines()) if result else 0
        note = (
            f"Last run: {count:,} lines"
            if result
            else "Run sorts every line, keeping empty lines in place at the ends"
        )
        self.caption(note, 202, True).setToolTip(note)
        return 226

    def truncate_card(self):
        """Keep a prefix of the connected text: whole words or exact characters."""
        self.port(False, "text", 68, "Text")
        self.port(True, "text", 68, "Text")
        self.caption("Limit by", 96, muted=False, width=64, anchor="left")
        by = QComboBox(self)
        by.setAccessibleName("Limit unit")
        by.addItem("Words", "words")
        by.addItem("Characters", "characters")
        by.setCurrentIndex(0 if self.n.get("by", "words") == "words" else 1)
        by.setGeometry(86, 83, 122, 32)
        by.currentIndexChanged.connect(
            lambda index: self.app.patch(self.key, {"by": by.itemData(index)}, False)
        )
        self.caption("Limit", 137, muted=False, width=64, anchor="left")
        limit = QSpinBox(self)
        limit.setAccessibleName("Limit")
        limit.setRange(1, 1_000_000)
        limit.setValue(self.n.get("limit", 240))
        limit.setGeometry(86, 124, 122, 32)
        limit.setToolTip("Within the limit the text passes through unchanged.")
        limit.valueChanged.connect(
            lambda value: self.app.patch(self.key, {"limit": value}, False, (self.key, "limit"))
        )
        self.caption("End with", 178, muted=False, width=64, anchor="left")
        marker = QLineEdit(self)
        marker.setAccessibleName("End marker")
        marker.setMaxLength(20)
        marker.setText(self.n.get("marker", "…"))
        marker.setGeometry(86, 165, 122, 30)
        marker.setToolTip("Appended only when something was cut. Empty for no marker.")
        marker.textChanged.connect(
            lambda text: self.app.patch(self.key, {"marker": text}, False, (self.key, "mark"))
        )
        result = self.app.results.get(self.key, {}).get("text")
        note = (
            f"Last run: {len(result):,} characters"
            if result is not None
            else "Run keeps the prefix and adds the marker only on a cut"
        )
        self.caption(note, 213, True).setToolTip(note)
        return 236

    def normalize_card(self):
        """Tidy whitespace: line endings, trailing spaces, tabs and blank lines."""
        self.port(False, "text", 68, "Text")
        self.port(True, "text", 68, "Text")
        self.caption("Blank lines", 100, muted=False, width=94, anchor="left")
        blanks = QComboBox(self)
        blanks.setAccessibleName("Blank lines")
        for text, value in (
            ("Collapse to one", "collapse"),
            ("Remove all", "remove"),
            ("Keep", "keep"),
        ):
            blanks.addItem(text, value)
        blanks.setCurrentIndex(max(0, blanks.findData(self.n.get("blanks", "collapse"))))
        blanks.setGeometry(116, 84, self.w - 133, 32)
        blanks.setToolTip("Runs of empty lines become one blank line, or vanish entirely.")
        blanks.currentIndexChanged.connect(
            lambda index: self.app.patch(
                self.key, {"blanks": blanks.itemData(index)}, False, (self.key, "blanks")
            )
        )
        for text, field, tip, default, x, y in (
            (
                "Trim line ends",
                "trim",
                "Remove spaces and tabs at the end of every line.",
                True,
                17,
                124,
            ),
            (
                "Tabs to spaces",
                "tabs",
                "Replace each tab with the chosen number of spaces.",
                False,
                161,
                124,
            ),
            (
                "Collapse spaces",
                "spaces",
                "Runs of spaces and tabs inside a line become a single space; "
                "leading indentation is removed.",
                False,
                17,
                158,
            ),
            (
                "Strip edges",
                "strip",
                "Remove leading and trailing whitespace of the whole text.",
                False,
                161,
                158,
            ),
            (
                "Fix line endings",
                "endings",
                "Windows CRLF and classic Mac CR become plain LF newlines.",
                True,
                17,
                192,
            ),
            (
                "End with newline",
                "endNewline",
                "Finish the text with exactly one newline.",
                False,
                161,
                192,
            ),
        ):
            box = QCheckBox(text, self)
            box.setChecked(self.n.get(field, default))
            box.setToolTip(tip)
            box.setGeometry(x, y, 148 if x > 17 else 140, 26)
            box.toggled.connect(
                lambda on, name=field: self.app.patch(self.key, {name: on}, False)
            )
        self.caption("Tab size", 250, muted=False, width=64, anchor="left")
        size = QSpinBox(self)
        size.setAccessibleName("Tab size")
        size.setRange(1, 8)
        size.setValue(self.n.get("tabSize", 4))
        size.setGeometry(86, 237, 64, 32)
        size.setToolTip("Spaces per tab when Tabs to spaces is checked.")
        size.valueChanged.connect(
            lambda value: self.app.patch(self.key, {"tabSize": value}, False)
        )
        result = self.app.results.get(self.key, {}).get("text")
        note = (
            f"Last run: {len(result):,} characters"
            if result is not None
            else "Run tidies spacing, line endings and blank lines"
        )
        self.caption(note, 292, True).setToolTip(note)
        return 318

    def case_card(self):
        """Re-letter the text: UPPER, lower, Title or Sentence case."""
        self.port(False, "text", 68, "Text")
        self.port(True, "text", 68, "Text")
        self.caption("Case", 100, muted=False, width=44, anchor="left")
        picker = QComboBox(self)
        picker.setAccessibleName("Letter case")
        for text, value in (
            ("UPPERCASE", "upper"),
            ("lowercase", "lower"),
            ("Title Case", "title"),
            ("Sentence case", "sentence"),
        ):
            picker.addItem(text, value)
        picker.setCurrentIndex(max(0, picker.findData(self.n.get("letterCase", "upper"))))
        picker.setGeometry(66, 84, self.w - 83, 32)
        picker.setToolTip(
            "Sentence case lowercases everything, then capitalizes after ., !, ? and line starts."
        )
        picker.currentIndexChanged.connect(
            lambda index: self.app.patch(
                self.key, {"letterCase": picker.itemData(index)}, False, (self.key, "case")
            )
        )
        result = self.app.results.get(self.key, {}).get("text")
        note = (
            f"Last run: {len(result):,} characters"
            if result is not None
            else "Run re-letters every character; nothing is added or moved"
        )
        self.caption(note, 138, True).setToolTip(note)
        return 164

    def shuffle_card(self):
        """Reorder lines at random, with an optional reproducible seed."""
        self.port(False, "text", 68, "Text")
        self.port(True, "text", 68, "Text")
        self.caption("Seed", 100, muted=False, width=40, anchor="left")
        seed = QLineEdit(self)
        seed.setAccessibleName("Shuffle seed")
        seed.setMaxLength(128)
        seed.setText(self.n.get("seed", ""))
        seed.setGeometry(66, 84, self.w - 83, 30)
        seed.setPlaceholderText("Random each run")
        seed.setToolTip("The same seed draws the same order. Empty draws a new order every run.")
        seed.textChanged.connect(
            lambda text: self.app.patch(self.key, {"seed": text}, False, (self.key, "seed"))
        )
        self.caption("Pick", 144, muted=False, width=40, anchor="left")
        pick = QSpinBox(self)
        pick.setAccessibleName("Pick lines")
        pick.setRange(0, 1_000_000)
        pick.setValue(self.n.get("pick", 0))
        pick.setGeometry(66, 128, 122, 32)
        pick.setToolTip("Keep this many lines after the shuffle. 0 keeps all of them.")
        pick.valueChanged.connect(
            lambda value: self.app.patch(self.key, {"pick": value}, False, (self.key, "pick"))
        )
        unique = QCheckBox("Unique lines", self)
        unique.setChecked(self.n.get("unique", False))
        unique.setToolTip("Keep the first copy of each line before shuffling.")
        unique.setGeometry(17, 172, 140, 26)
        unique.toggled.connect(lambda on: self.app.patch(self.key, {"unique": on}, False))
        blanks = QCheckBox("Skip empty", self)
        blanks.setChecked(self.n.get("skipEmpty", False))
        blanks.setToolTip("Leave blank lines out of the draw; they are spacing, not choices.")
        blanks.setGeometry(161, 172, 128, 26)
        blanks.toggled.connect(
            lambda on: self.app.patch(self.key, {"skipEmpty": on}, False)
        )
        result = self.app.results.get(self.key, {}).get("text")
        note = (
            f"Last run: {len(result.splitlines()):,} lines"
            if result
            else "Run shuffles every line, keeping a trailing newline"
        )
        self.caption(note, 212, True).setToolTip(note)
        return 236

    def wrap_card(self):
        """Fold longer lines to a width; short lines pass through unchanged."""
        self.port(False, "text", 68, "Text")
        self.port(True, "text", 68, "Text")
        self.caption("Width", 100, muted=False, width=64, anchor="left")
        width = QSpinBox(self)
        width.setAccessibleName("Wrap width")
        width.setRange(20, 200)
        width.setValue(self.n.get("wrapWidth", 80))
        width.setGeometry(86, 84, 96, 32)
        width.setToolTip("Columns per line. Lines already within it pass through unchanged.")
        width.valueChanged.connect(
            lambda value: self.app.patch(self.key, {"wrapWidth": value}, False, (self.key, "wrap"))
        )
        reflow = QCheckBox("Reflow paragraphs", self)
        reflow.setChecked(self.n.get("reflow", False))
        reflow.setToolTip("Join consecutive nonblank lines into paragraphs before wrapping.")
        reflow.setGeometry(17, 130, self.w - 34, 26)
        reflow.toggled.connect(lambda on: self.app.patch(self.key, {"reflow": on}, False))
        breaking = QCheckBox("Break long words", self)
        breaking.setChecked(self.n.get("breakWords", False))
        breaking.setToolTip(
            "Split a word longer than the width across lines. "
            "Off keeps it whole on its own row."
        )
        breaking.setGeometry(17, 162, self.w - 34, 26)
        breaking.toggled.connect(lambda on: self.app.patch(self.key, {"breakWords": on}, False))
        result = self.app.results.get(self.key, {}).get("text")
        note = (
            f"Last run: {len(result.splitlines()):,} lines"
            if result
            else "Run wraps at the width; lines within it stay untouched"
        )
        self.caption(note, 200, True).setToolTip(note)
        return 224

    def number_card(self):
        """Prefix every line with its running number."""
        self.port(False, "text", 68, "Text")
        self.port(True, "text", 68, "Text")
        self.caption("Start", 100, muted=False, width=64, anchor="left")
        start = QSpinBox(self)
        start.setAccessibleName("Start number")
        start.setRange(0, 1_000_000)
        start.setValue(self.n.get("start", 1))
        start.setGeometry(86, 84, 96, 32)
        start.setToolTip("The first line gets this number.")
        start.valueChanged.connect(
            lambda value: self.app.patch(self.key, {"start": value}, False, (self.key, "start"))
        )
        self.caption("Separator", 140, muted=False, width=84, anchor="left")
        separator = QLineEdit(self)
        separator.setAccessibleName("Number separator")
        separator.setMaxLength(20)
        separator.setText(self.n.get("separator", ". "))
        separator.setGeometry(110, 124, 96, 30)
        separator.setToolTip("Printed after every number, for example “. ” or “) ”.")
        separator.textChanged.connect(
            lambda text: self.app.patch(self.key, {"separator": text}, False, (self.key, "num"))
        )
        pad = QCheckBox("Align numbers", self)
        pad.setChecked(self.n.get("pad", True))
        pad.setToolTip("Pad numbers with spaces so the digits line up in a column.")
        pad.setGeometry(17, 172, 160, 26)
        pad.toggled.connect(lambda on: self.app.patch(self.key, {"pad": on}, False))
        result = self.app.results.get(self.key, {}).get("text")
        note = (
            f"Last run: {len(result.splitlines()):,} lines"
            if result
            else "Run numbers every line, keeping blank lines in place"
        )
        self.caption(note, 212, True).setToolTip(note)
        return 236

    def wordfreq_card(self):
        """Count every word and rank the counts."""
        self.port(False, "text", 68, "Text")
        self.port(True, "text", 68, "Report")
        self.port(True, "count", 98, "Distinct")
        self.caption("Top", 100, muted=False, width=40, anchor="left")
        top = QSpinBox(self)
        top.setAccessibleName("Top words")
        top.setRange(0, 1_000_000)
        top.setValue(self.n.get("top", 25))
        top.setGeometry(86, 84, 96, 32)
        top.setToolTip("List this many words. 0 lists all of them.")
        top.valueChanged.connect(
            lambda value: self.app.patch(self.key, {"top": value}, False, (self.key, "top"))
        )
        self.caption("Min letters", 140, muted=False, width=84, anchor="left")
        shortest = QSpinBox(self)
        shortest.setAccessibleName("Minimum word length")
        shortest.setRange(1, 100)
        shortest.setValue(self.n.get("minLength", 1))
        shortest.setGeometry(110, 124, 64, 32)
        shortest.setToolTip("Skip words shorter than this, so 1-letter fillers drop out.")
        shortest.valueChanged.connect(
            lambda value: self.app.patch(self.key, {"minLength": value}, False)
        )
        fold = QCheckBox("Ignore case", self)
        fold.setChecked(self.n.get("ignoreCase", True))
        fold.setToolTip("Count The and the as one word.")
        fold.setGeometry(196, 140, self.w - 213, 26)
        fold.toggled.connect(lambda on: self.app.patch(self.key, {"ignoreCase": on}, False))
        self.caption("Order", 182, muted=False, width=48, anchor="left")
        rank = QComboBox(self)
        rank.setAccessibleName("Report order")
        for text, value in (("Most frequent", "count"), ("A → Z", "az")):
            rank.addItem(text, value)
        rank.setCurrentIndex(max(0, rank.findData(self.n.get("rank", "count"))))
        rank.setGeometry(86, 166, 130, 32)
        rank.setToolTip("Most frequent first, or alphabetically. Ties always fall back to A → Z.")
        rank.currentIndexChanged.connect(
            lambda index: self.app.patch(self.key, {"rank": rank.itemData(index)}, False)
        )
        result = self.app.results.get(self.key, {}).get("count")
        note = (
            f"Last run: {result} distinct words"
            if result
            else "Run counts every word and ranks the counts"
        )
        self.caption(note, 216, True).setToolTip(note)
        return 240

    def diff_card(self):
        """Compare two texts line by line and show the unified changes."""
        self.port(False, "a", 68, "A")
        self.port(False, "b", 98, "B")
        self.port(True, "text", 68, "Diff")
        self.port(True, "count", 98, "Changed")
        self.caption("Context", 100, muted=False, width=64, anchor="left")
        context = QSpinBox(self)
        context.setAccessibleName("Context lines")
        context.setRange(0, 9)
        context.setValue(self.n.get("context", 1))
        context.setGeometry(86, 84, 64, 32)
        context.setToolTip("Unchanged lines kept around each change. 0 lists only the changes.")
        context.valueChanged.connect(
            lambda value: self.app.patch(self.key, {"context": value}, False)
        )
        result = self.app.results.get(self.key, {})
        changed = result.get("count")
        if changed is None:
            note = "Run reports what changed from A to B, line by line"
        elif changed == "0":
            note = "Last run: identical texts"
        else:
            note = f"Last run: {changed} changed lines"
        self.caption(note, 146, True).setToolTip(note)
        return 170

    def template_card(self):
        """Assemble text from a pattern written with {a} through {d}."""
        self.port(False, "a", 68, "A")
        self.port(False, "b", 96, "B")
        self.port(False, "c", 124, "C")
        self.port(False, "d", 152, "D")
        field = QPlainTextEdit(self)
        self.flex, self.flex_min = field, 64
        field.setAccessibleName("Template body")
        field.setPlainText(self.n.get("text", ""))
        field.setPlaceholderText("Write a pattern with {a}, {b}, {c} and {d}…")
        field.setGeometry(14, 176, self.w - 28, 104)
        field.textChanged.connect(
            lambda: self.app.input_text(self.key, field.toPlainText())
        )
        keep = QCheckBox("Keep unwired placeholders", self)
        keep.setChecked(self.n.get("keepUnused", False))
        keep.setToolTip(
            "Print a placeholder as written when its input is not wired. "
            "Off replaces it with nothing."
        )
        keep.setGeometry(17, 292, self.w - 34, 26)
        keep.toggled.connect(lambda on: self.app.patch(self.key, {"keepUnused": on}, False))
        result = self.app.results.get(self.key, {}).get("text")
        note = (
            f"Last run: {len(result):,} characters"
            if result is not None
            else "Run fills each placeholder with its input's text"
        )
        self.caption(note, 330, True).setToolTip(note)
        self.port(True, "text", 366, "Text")
        return 388

    def slice_card(self):
        """Keep a head, a tail, the rest after a skip, or every Nth line."""
        self.port(False, "text", 68, "Text")
        self.port(True, "text", 68, "Kept")
        self.port(True, "count", 98, "Lines")
        self.caption("Keep", 100, muted=False, width=64, anchor="left")
        mode = QComboBox(self)
        mode.setAccessibleName("Slice mode")
        for text, value in (
            ("First lines", "first"),
            ("Last lines", "last"),
            ("After skip", "skip"),
            ("Every Nth", "every"),
        ):
            mode.addItem(text, value)
        mode.setCurrentIndex(max(0, mode.findData(self.n.get("mode", "first"))))
        mode.setGeometry(86, 84, 132, 32)
        mode.setToolTip(
            "First keeps the top lines; Last keeps the bottom ones; "
            "After skip keeps the rest below the first lines; Every Nth keeps 1st, 1+Nth, 1+2Nth…"
        )
        mode.currentIndexChanged.connect(
            lambda index: self.app.patch(self.key, {"mode": mode.itemData(index)}, False)
        )
        self.caption("Count", 140, muted=False, width=64, anchor="left")
        number = QSpinBox(self)
        number.setAccessibleName("Slice count")
        number.setRange(0, 1_000_000)
        number.setValue(self.n.get("sliceCount", 5))
        number.setGeometry(86, 124, 96, 32)
        number.setToolTip(
            "How many lines to keep, skip or step by. First and Last keep nothing at 0."
        )
        number.valueChanged.connect(
            lambda value: self.app.patch(self.key, {"sliceCount": value}, False)
        )
        blanks = QCheckBox("Skip empty lines", self)
        blanks.setChecked(self.n.get("skipEmpty", False))
        blanks.setToolTip("Leave blank lines out before slicing; they are spacing, not content.")
        blanks.setGeometry(17, 172, self.w - 34, 26)
        blanks.toggled.connect(
            lambda on: self.app.patch(self.key, {"skipEmpty": on}, False)
        )
        result = self.app.results.get(self.key, {})
        kept = result.get("count")
        note = (
            f"Last run: kept {kept} lines"
            if kept is not None
            else "Run keeps a slice of the connected lines"
        )
        self.caption(note, 212, True).setToolTip(note)
        return 236

    def indent_card(self):
        """Add or remove leading spaces on every line."""
        self.port(False, "text", 68, "Text")
        self.port(True, "text", 68, "Text")
        self.caption("Spaces", 100, muted=False, width=64, anchor="left")
        width = QSpinBox(self)
        width.setAccessibleName("Indent spaces")
        width.setRange(1, 16)
        width.setValue(self.n.get("indentWidth", 4))
        width.setGeometry(86, 84, 96, 32)
        width.setToolTip("How many spaces to add to, or remove from, every line.")
        width.valueChanged.connect(
            lambda value: self.app.patch(self.key, {"indentWidth": value}, False)
        )
        remove = QCheckBox("Remove indentation", self)
        remove.setChecked(self.n.get("dedent", False))
        remove.setToolTip(
            "Take the spaces back off each line, up to the count. Blank lines are untouched."
        )
        remove.setGeometry(17, 172, self.w - 34, 26)
        remove.toggled.connect(lambda on: self.app.patch(self.key, {"dedent": on}, False))
        result = self.app.results.get(self.key, {}).get("text")
        note = (
            f"Last run: {len(result.splitlines()):,} lines"
            if result
            else "Run shifts every line; blank lines never gain spaces"
        )
        self.caption(note, 212, True).setToolTip(note)
        return 236

    def escape_card(self):
        """Rewrite characters that break XML, JSON or a URL."""
        self.port(False, "text", 68, "Text")
        self.port(True, "text", 68, "Escaped")
        self.port(True, "count", 98, "Characters")
        self.caption("Mode", 100, muted=False, width=64, anchor="left")
        mode = QComboBox(self)
        mode.setAccessibleName("Escape mode")
        for text, value in (("XML entities", "xml"), ("JSON string", "json"), ("URL percent", "url")):
            mode.addItem(text, value)
        mode.setCurrentIndex(max(0, mode.findData(self.n.get("escapeMode", "xml"))))
        mode.setGeometry(86, 84, 132, 32)
        mode.setToolTip(
            "XML writes &amp; &lt; &gt; for & < >. JSON quotes the text for use inside "
            "a string. URL percent-encodes every space, symbol and letter outside A to Z."
        )
        decode = QCheckBox("Decode % escapes", self)
        url_mode = mode.itemData(mode.currentIndex()) == "url"
        decode.setChecked(self.n.get("escapeDecode", False) and url_mode)
        decode.setEnabled(url_mode)
        decode.setToolTip(
            "URL mode turns every %XX escape back into its character. "
            "A percent sign that is not a complete escape stops the run."
        )
        decode.setGeometry(17, 200, self.w - 34, 26)
        decode.toggled.connect(
            lambda on: self.app.patch(self.key, {"escapeDecode": on}, False)
        )

        def change_mode(index):
            data = mode.itemData(index)
            values = {"escapeMode": data}
            if data != "url" and decode.isChecked():
                # The switch only means something to URL mode; clear it in the
                # same patch so one undo returns both fields.
                decode.blockSignals(True)
                decode.setChecked(False)
                decode.blockSignals(False)
                values["escapeDecode"] = False
            self.app.patch(self.key, values, False)
            decode.setEnabled(data == "url")

        mode.currentIndexChanged.connect(change_mode)
        quotes = QCheckBox("Escape quotes", self)
        quotes.setChecked(self.n.get("escapeQuotes", False))
        quotes.setToolTip(
            "XML mode also writes &quot; and &apos; for \" and '. "
            "JSON always quotes \"; the switch does not change it."
        )
        quotes.setGeometry(17, 172, self.w - 34, 26)
        quotes.toggled.connect(
            lambda on: self.app.patch(self.key, {"escapeQuotes": on}, False)
        )
        result = self.app.results.get(self.key, {})
        count = result.get("count")
        decoded = self.n.get("escapeDecode", False) and self.n.get("escapeMode", "xml") == "url"
        note = (
            f"Last run: decoded {count} escapes"
            if count is not None and decoded
            else f"Last run: escaped {count} characters"
            if count is not None
            else "Run rewrites characters that break XML, JSON or a URL"
        )
        self.caption(note, 240, True).setToolTip(note)
        return 264

    def jsonfmt_card(self):
        """Validate JSON and print it again, pretty or compact."""
        self.port(False, "text", 68, "JSON text")
        self.port(True, "text", 68, "Formatted")
        self.port(True, "count", 98, "Keys")
        self.caption("Style", 100, muted=False, width=64, anchor="left")
        style = QComboBox(self)
        style.setAccessibleName("JSON style")
        for text, value in (("Compact", 0), ("2 spaces", 2), ("4 spaces", 4)):
            style.addItem(text, value)
        style.setCurrentIndex(max(0, style.findData(self.n.get("jsonIndent", 2))))
        style.setGeometry(86, 84, 132, 32)
        style.setToolTip(
            "Compact prints one line; the indents print every key on its own row."
        )
        style.currentIndexChanged.connect(
            lambda index: self.app.patch(self.key, {"jsonIndent": style.itemData(index)}, False)
        )
        sort = QCheckBox("Sort keys", self)
        sort.setChecked(self.n.get("sortKeys", False))
        sort.setToolTip("Print object keys in A → Z order instead of the original order.")
        sort.setGeometry(17, 172, self.w - 34, 26)
        sort.toggled.connect(lambda on: self.app.patch(self.key, {"sortKeys": on}, False))
        result = self.app.results.get(self.key, {})
        count = result.get("count")
        note = (
            f"Last run: {count} top-level keys"
            if count is not None
            else "Run checks the JSON first, then prints it again"
        )
        self.caption(note, 212, True).setToolTip(note)
        return 236

    def jsonget_card(self):
        """Read one value out of JSON along a key path."""
        self.port(False, "text", 68, "JSON text")
        self.port(True, "text", 68, "Value")
        self.port(True, "count", 98, "Values")
        self.caption("Key path", 100, muted=False, width=76, anchor="left")
        path = QLineEdit(self)
        path.setAccessibleName("JSON key path")
        path.setText(self.n.get("jsonPath", ""))
        path.setPlaceholderText("scenes.0.name")
        path.setGeometry(94, 84, self.w - 110, 32)
        path.setToolTip(
            "Object keys joined by dots, array positions as numbers; an empty "
            "path hands over the whole document."
        )
        path.textChanged.connect(
            lambda text: self.app.patch(self.key, {"jsonPath": text}, False)
        )
        self.caption("If missing", 148, muted=False, width=76, anchor="left")
        missing = QComboBox(self)
        missing.setAccessibleName("Missing key behavior")
        for text, value in (("Stop the run", "stop"), ("Leave empty", "empty")):
            missing.addItem(text, value)
        missing.setCurrentIndex(max(0, missing.findData(self.n.get("jsonMissing", "stop"))))
        missing.setGeometry(94, 132, self.w - 110, 32)
        missing.setToolTip(
            "Stop the run reports the missing key; Leave empty returns blank "
            "text, so an optional field can branch instead of failing."
        )
        missing.currentIndexChanged.connect(
            lambda index: self.app.patch(self.key, {"jsonMissing": missing.itemData(index)}, False)
        )
        spread = QCheckBox("Array items as lines", self)
        spread.setChecked(self.n.get("jsonArrayLines", False))
        spread.setToolTip("Print every element of an array on its own line.")
        spread.setGeometry(17, 180, self.w - 34, 26)
        spread.toggled.connect(lambda on: self.app.patch(self.key, {"jsonArrayLines": on}, False))
        result = self.app.results.get(self.key, {})
        count = result.get("count")
        note = (
            f"Last run: read {count} value(s)"
            if count is not None
            else "Run reads the JSON first, then follows the key path"
        )
        self.caption(note, 220, True).setToolTip(note)
        return 244

    def mdtext_card(self):
        """Rewrite the Markdown of a model reply into plain text."""
        self.port(False, "text", 68, "Markdown")
        self.port(True, "text", 68, "Text")
        self.port(True, "count", 98, "Marks")
        markers = QCheckBox("Keep list markers", self)
        markers.setChecked(self.n.get("mdKeepMarkers", False))
        markers.setToolTip(
            "Leave -, * and 1. at the start of every list row, so an assembled "
            "list keeps its shape."
        )
        markers.setGeometry(17, 114, self.w - 34, 26)
        markers.toggled.connect(
            lambda on: self.app.patch(self.key, {"mdKeepMarkers": on}, False)
        )
        urls = QCheckBox("Keep link URLs", self)
        urls.setChecked(self.n.get("mdKeepUrls", False))
        urls.setToolTip(
            "Print a link as words followed by its address in parentheses, "
            "instead of the words alone."
        )
        urls.setGeometry(17, 146, self.w - 34, 26)
        urls.toggled.connect(lambda on: self.app.patch(self.key, {"mdKeepUrls": on}, False))
        result = self.app.results.get(self.key, {})
        count = result.get("count")
        note = (
            f"Last run: rewrote {count} marks"
            if count is not None
            else "Run strips headings, emphasis, links, fences and more"
        )
        self.caption(note, 186, True).setToolTip(note)
        return 210

    def repeat_card(self):
        """Print the connected text again, the chosen number of times."""
        self.port(False, "text", 68, "Text")
        self.port(True, "text", 68, "Text")
        self.port(True, "count", 98, "Copies")
        self.caption("Times", 100, muted=False, width=64, anchor="left")
        times = QSpinBox(self)
        times.setAccessibleName("Repeat times")
        times.setRange(1, 1000)
        times.setValue(self.n.get("times", 2))
        times.setGeometry(86, 84, 96, 32)
        times.setToolTip("How many copies to print. One copy passes the text through.")
        times.valueChanged.connect(
            lambda value: self.app.patch(self.key, {"times": value}, False, (self.key, "times"))
        )
        self.caption("Separator", 140, muted=False, width=83, anchor="left")
        separator = QComboBox(self)
        separator.setAccessibleName("Repeat separator")
        value = self.n.get("separator", "\n")
        selected = next((k for k, v in SEPARATORS.items() if v == value), "Custom…")
        separator.addItems([*SEPARATORS, "Custom…"])
        separator.setCurrentText(selected)
        separator.setGeometry(105, 124, self.w - 121, 32)
        separator.setToolTip("Printed between the copies. Custom… asks for any text.")
        separator.textActivated.connect(lambda text: self.app.separator(self.key, text, value))
        result = self.app.results.get(self.key, {})
        count = result.get("count")
        note = (
            f"Last run: {count} copies"
            if count is not None
            else "Run joins the copies with the separator"
        )
        self.caption(note, 196, True).setToolTip(note)
        return 220

    def pad_card(self):
        """Widen short lines to a width with a fill character."""
        self.port(False, "text", 68, "Text")
        self.port(True, "text", 68, "Text")
        self.port(True, "count", 98, "Padded")
        self.caption("Width", 100, muted=False, width=64, anchor="left")
        width = QSpinBox(self)
        width.setAccessibleName("Pad width")
        width.setRange(1, 200)
        width.setValue(self.n.get("padWidth", 24))
        width.setGeometry(86, 84, 96, 32)
        width.setToolTip("Shorter lines gain fill characters up to this width.")
        width.valueChanged.connect(
            lambda value: self.app.patch(self.key, {"padWidth": value}, False, (self.key, "pad"))
        )
        self.caption("Align", 140, muted=False, width=64, anchor="left")
        align = QComboBox(self)
        align.setAccessibleName("Pad align")
        for text, value in (("Pad end", "end"), ("Pad start", "start"), ("Center", "center")):
            align.addItem(text, value)
        align.setCurrentIndex(max(0, align.findData(self.n.get("padAlign", "end"))))
        align.setGeometry(86, 124, 130, 32)
        align.setToolTip(
            "Pad end keeps the text at the left and fills the right; "
            "Pad start fills the left for right-aligned columns; Center "
            "splits the fill around the text, extra character to the right."
        )
        align.currentIndexChanged.connect(
            lambda index: self.app.patch(self.key, {"padAlign": align.itemData(index)}, False)
        )
        self.caption("Fill", 182, muted=False, width=64, anchor="left")
        fill = QLineEdit(self)
        fill.setAccessibleName("Pad character")
        fill.setMaxLength(1)
        fill.setText(self.n.get("padChar", " "))
        fill.setGeometry(86, 166, 64, 30)
        fill.setToolTip("One character placed in every gap. A new line is not allowed.")
        fill.textChanged.connect(
            lambda text: self.app.patch(self.key, {"padChar": text or " "}, False, (self.key, "fill"))
        )
        result = self.app.results.get(self.key, {})
        count = result.get("count")
        note = (
            f"Last run: padded {count} lines"
            if count is not None
            else "Run widens short lines; blanks and long lines pass through"
        )
        self.caption(note, 216, True).setToolTip(note)
        return 240

    def interleave_card(self):
        """Weave two connected texts line by line, alternating."""
        self.port(False, "text", 68, "Text")
        self.port(False, "with", 98, "With")
        self.port(True, "text", 68, "Text")
        self.port(True, "count", 98, "Lines")
        blanks = QCheckBox("Skip empty lines", self)
        blanks.setChecked(self.n.get("skipEmpty", False))
        blanks.setToolTip(
            "Leave blank lines out of the weave on both sides; they are spacing, not rows."
        )
        blanks.setGeometry(17, 100, self.w - 34, 26)
        blanks.toggled.connect(lambda on: self.app.patch(self.key, {"skipEmpty": on}, False))
        result = self.app.results.get(self.key, {})
        count = result.get("count")
        note = (
            f"Last run: wove {count} lines"
            if count is not None
            else "Run alternates the two texts line by line"
        )
        self.caption(note, 140, True).setToolTip(note)
        return 164

    def hash_card(self):
        """Digest the connected text into a hexadecimal checksum."""
        self.port(False, "text", 68, "Text")
        self.port(True, "text", 68, "Digest")
        self.port(True, "count", 98, "Characters")
        self.caption("Algorithm", 100, muted=False, width=76, anchor="left")
        algo = QComboBox(self)
        algo.setAccessibleName("Hash algorithm")
        for text, value in (("SHA-256", "sha256"), ("SHA-1", "sha1"), ("MD5", "md5")):
            algo.addItem(text, value)
        algo.setCurrentIndex(max(0, algo.findData(self.n.get("hashAlgo", "sha256"))))
        algo.setGeometry(94, 84, self.w - 110, 32)
        algo.setToolTip(
            "SHA-256 is today's default. SHA-1 and MD5 exist for legacy checksums "
            "and must not guard secrets."
        )
        algo.currentIndexChanged.connect(
            lambda index: self.app.patch(self.key, {"hashAlgo": algo.itemData(index)}, False)
        )
        upper = QCheckBox("Uppercase letters", self)
        upper.setChecked(self.n.get("hashUpper", False))
        upper.setToolTip("Print the digest with A to F in capitals.")
        upper.setGeometry(17, 132, self.w - 34, 26)
        upper.toggled.connect(lambda on: self.app.patch(self.key, {"hashUpper": on}, False))
        result = self.app.results.get(self.key, {})
        count = result.get("count")
        note = (
            f"Last run: hashed {count} characters"
            if count is not None
            else "Run digests every character of the text"
        )
        self.caption(note, 172, True).setToolTip(note)
        return 196

    def join_card(self):
        """Merge every line into one assembled string with a separator."""
        self.port(False, "text", 68, "Text")
        self.port(True, "text", 68, "Text")
        self.port(True, "count", 98, "Parts")
        self.caption("Separator", 100, muted=False, width=83, anchor="left")
        separator = QComboBox(self)
        separator.setAccessibleName("Join separator")
        value = self.n.get("separator", ", ")
        selected = next((k for k, v in SEPARATORS.items() if v == value), "Custom…")
        separator.addItems([*SEPARATORS, "Custom…"])
        separator.setCurrentText(selected)
        separator.setGeometry(105, 84, self.w - 121, 32)
        separator.setToolTip("Printed between the joined lines. Custom… asks for any text.")
        separator.textActivated.connect(lambda text: self.app.separator(self.key, text, value))
        blanks = QCheckBox("Skip empty lines", self)
        blanks.setChecked(self.n.get("skipEmpty", False))
        blanks.setToolTip("Leave blank lines out of the join; they are spacing, not parts.")
        blanks.setGeometry(17, 140, self.w - 34, 26)
        blanks.toggled.connect(lambda on: self.app.patch(self.key, {"skipEmpty": on}, False))
        trim = QCheckBox("Trim line ends", self)
        trim.setChecked(self.n.get("trim", False))
        trim.setToolTip("Remove spaces and tabs from the ends of every line before joining.")
        trim.setGeometry(17, 174, self.w - 34, 26)
        trim.toggled.connect(lambda on: self.app.patch(self.key, {"trim": on}, False))
        result = self.app.results.get(self.key, {})
        count = result.get("count")
        note = (
            f"Last run: joined {count} parts"
            if count is not None
            else "Run merges the lines into one string"
        )
        self.caption(note, 214, True).setToolTip(note)
        return 236

    def dedupe_card(self):
        """Keep the first copy of each line and drop later repeats."""
        self.port(False, "text", 68, "Text")
        self.port(True, "text", 68, "Text")
        self.port(True, "count", 98, "Removed")
        fold = QCheckBox("Ignore case", self)
        fold.setChecked(self.n.get("ignoreCase", False))
        fold.setToolTip("Compare letters without changing them, so The and the count as one line.")
        fold.setGeometry(17, 172, self.w - 34, 26)
        fold.toggled.connect(lambda on: self.app.patch(self.key, {"ignoreCase": on}, False))
        result = self.app.results.get(self.key, {})
        count = result.get("count")
        note = (
            f"Last run: removed {count} lines"
            if count is not None
            else "Run drops repeated lines, keeping the first of each"
        )
        self.caption(note, 212, True).setToolTip(note)
        return 236

    def reverse_card(self):
        """Flip the line order: the last line comes first."""
        self.port(False, "text", 68, "Text")
        self.port(True, "text", 68, "Text")
        self.port(True, "count", 98, "Lines")
        blanks = QCheckBox("Skip empty lines", self)
        blanks.setChecked(self.n.get("skipEmpty", False))
        blanks.setToolTip("Leave blank lines out before flipping; they are spacing, not content.")
        blanks.setGeometry(17, 172, self.w - 34, 26)
        blanks.toggled.connect(lambda on: self.app.patch(self.key, {"skipEmpty": on}, False))
        result = self.app.results.get(self.key, {})
        count = result.get("count")
        note = (
            f"Last run: flipped {count} lines"
            if count is not None
            else "Run flips the order, last line first"
        )
        self.caption(note, 212, True).setToolTip(note)
        return 236

    def split_card(self):
        """Cut the connected text into lines on a separator."""
        self.port(False, "text", 68, "Text")
        self.port(True, "text", 68, "Text")
        self.port(True, "count", 98, "Parts")
        self.caption("Separator", 100, muted=False, width=83, anchor="left")
        separator = QComboBox(self)
        separator.setAccessibleName("Split separator")
        value = self.n.get("separator", ",")
        selected = next((k for k, v in SPLIT_SEPARATORS.items() if v == value), "Custom…")
        separator.addItems([*SPLIT_SEPARATORS, "Custom…"])
        separator.setCurrentText(selected)
        separator.setGeometry(105, 84, self.w - 121, 32)
        separator.setToolTip(
            "The text is cut wherever this separator appears. Custom… asks for any text."
        )
        separator.textActivated.connect(lambda text: self.app.separator(self.key, text, value))
        trim = QCheckBox("Trim parts", self)
        trim.setChecked(self.n.get("trim", True))
        trim.setToolTip(
            "Remove spaces, tabs and line breaks from the ends of every part."
        )
        trim.setGeometry(17, 140, self.w - 34, 26)
        trim.toggled.connect(lambda on: self.app.patch(self.key, {"trim": on}, False))
        empties = QCheckBox("Keep empty parts", self)
        empties.setChecked(self.n.get("keepEmpty", False))
        empties.setToolTip(
            "Keep the gaps between neighboring separators as blank lines, "
            "instead of dropping them."
        )
        empties.setGeometry(17, 174, self.w - 34, 26)
        empties.toggled.connect(lambda on: self.app.patch(self.key, {"keepEmpty": on}, False))
        result = self.app.results.get(self.key, {})
        count = result.get("count")
        note = (
            f"Last run: {count} parts"
            if count is not None
            else "Run cuts the text into one line per part"
        )
        self.caption(note, 214, True).setToolTip(note)
        return 236

    def filter_card(self):
        """Keep the lines that contain a match — or drop them with Remove."""
        self.port(False, "text", 68, "Text")
        self.port(True, "text", 68, "Text")
        self.port(True, "count", 98, "Kept")
        holder = QWidget(self)
        box = QVBoxLayout(holder)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(6)
        pattern = QPlainTextEdit()
        pattern.setAccessibleName("Search for")
        pattern.setPlaceholderText("Search for…")
        pattern.setPlainText(self.n.get("pattern", ""))
        box.addWidget(pattern, 2)
        flags = QHBoxLayout()
        regex = QCheckBox("Regex")
        regex.setChecked(self.n.get("isRegex", False))
        regex.setToolTip("Treat the search as a regular expression; each line is matched on its own")
        icase = QCheckBox("Ignore case")
        icase.setChecked(self.n.get("ignoreCase", False))
        flags.addWidget(regex)
        flags.addWidget(icase)
        flags.addStretch()
        box.addLayout(flags)
        holder.setGeometry(16, 118, self.w - 32, 118)
        self.flex, self.flex_min = holder, 100
        pattern.textChanged.connect(
            lambda: self.app.patch(
                self.key, {"pattern": pattern.toPlainText()}, False, (self.key, "pattern")
            )
        )
        regex.toggled.connect(lambda on: self.app.patch(self.key, {"isRegex": on}, False))
        icase.toggled.connect(lambda on: self.app.patch(self.key, {"ignoreCase": on}, False))
        remove = QCheckBox("Remove matching lines", self)
        remove.setChecked(self.n.get("invert", False))
        remove.setToolTip(
            "Drop the lines that match and keep every other line, "
            "instead of keeping the matches."
        )
        remove.setGeometry(17, 246, self.w - 34, 26)
        remove.toggled.connect(lambda on: self.app.patch(self.key, {"invert": on}, False))
        result = self.app.results.get(self.key, {})
        kept = result.get("count")
        verb = "removed" if self.n.get("invert") else "kept"
        note = (
            f"Last run: {verb} {kept} lines"
            if kept is not None
            else f"Run {verb} the lines that match"
        )
        self.caption(note, 288, True).setToolTip(note)
        return 312

    def listfilter_card(self):
        """Keep or drop the lines that appear in a connected list."""
        self.port(False, "text", 68, "Text")
        self.port(False, "list", 98, "List")
        self.port(True, "text", 68, "Text")
        self.port(True, "count", 98, "Kept")
        self.caption("Mode", 146, muted=False, width=64, anchor="left")
        mode = QComboBox(self)
        mode.setAccessibleName("List filter mode")
        for text, value in (("Shared lines", "shared"), ("Not in list", "except")):
            mode.addItem(text, value)
        mode.setCurrentIndex(max(0, mode.findData(self.n.get("mode", "shared"))))
        mode.setGeometry(86, 130, 140, 32)
        mode.setToolTip(
            "Shared keeps the lines that appear in the list. "
            "Not in list drops exactly those lines."
        )
        mode.currentIndexChanged.connect(
            lambda index: self.app.patch(self.key, {"mode": mode.itemData(index)}, False)
        )
        fold = QCheckBox("Ignore case", self)
        fold.setChecked(self.n.get("ignoreCase", False))
        fold.setToolTip(
            "Compare lines without changing them, so The and the count as one entry."
        )
        fold.setGeometry(17, 172, self.w - 34, 26)
        fold.toggled.connect(lambda on: self.app.patch(self.key, {"ignoreCase": on}, False))
        result = self.app.results.get(self.key, {})
        kept = result.get("count")
        note = (
            f"Last run: kept {kept} lines"
            if kept is not None
            else "Run keeps or drops the lines listed in the second input"
        )
        self.caption(note, 212, True).setToolTip(note)
        return 236

    def metadata_card(self):
        self.port(False, "image", 68, "Image")
        self.port(True, "prompt", 68, "Prompt")
        self.port(True, "negative", 96, "Negative Prompt")
        self.port(True, "metadata", 124, "Metadata")
        result = self.app.results.get(self.key, {})
        field = metadata_field(self, result)
        field.setGeometry(16, 145, self.w - 32, 142)
        self.flex, self.flex_min = field, 64
        self.action(
            16,
            318,
            175,
            "Inspect",
            lambda: self.app.inspect_metadata(result),
            "display",
            anchor="left",
        ).setEnabled(bool(result))
        self.action(
            202, 318, self.w - 218, "Copy", lambda: self.app.copy(field.toPlainText()), "copy"
        ).setEnabled(bool(result.get("metadata")))
        return 349

    def output_card(self):
        saving = self.kind == "save_image"
        grading = self.kind == "postprocessing"
        self.port(False, "image", 68, "Image")
        if self.kind == "strip_metadata":
            self.port(True, "image", 68, "Clean image")
        if grading:
            self.port(True, "image", 68, "Adjusted image")
        result = self.app.results.get(self.key, {})
        value = result.get("image")
        holder = label("Connect an image and run", self)
        holder.setGeometry(16, 90, self.w - 32, 226)
        self.flex, self.flex_min = holder, 92
        thumbnail(holder, value, self.w - 34, 224)
        note = "Run saves a PNG in images/" if saving else "Preview only · No automatic save"
        if self.kind == "strip_metadata":
            note = "Metadata removed" if value else "Original image stays unchanged"
        if grading:
            count = sum(bool(v) for v in self.n.get("adjustments", {}).values())
            note = f"{count} active · Local processing" if count else "Neutral · Original pixels"
            turn = self.n.get("rotate", 0) * 90
            if turn:
                note += f" · {turn}°"
            if self.n.get("flipH") or self.n.get("flipV"):
                note += " · flipped"
        if result.get("filename"):
            note = "images/" + result["filename"]
        self.caption(note, 338).setToolTip(note)
        if grading:
            self.action(
                16,
                375,
                self.w - 171,
                "Adjust",
                lambda: edit_adjustments(self.app, self.key),
                "postprocessing",
            )
        else:
            self.action(
                16,
                375,
                self.w - 171,
                "Full screen",
                lambda: self.app.preview_image(self.key),
                "fit",
            ).setEnabled(bool(value))
        self.action(
            self.w - 146,
            375,
            91,
            "Copy",
            lambda: self.app.copy_image(self.key),
            "copy",
            anchor="right",
        ).setEnabled(bool(value))
        self.action(
            self.w - 47,
            375,
            31,
            "",
            lambda: self.app.image_actions(self.key),
            "dots",
            tip="Image actions",
        ).setEnabled(bool(value))
        return 406

    def image_card(self):
        self.port(True, "image", 69, "Image")
        holder = label("Choose or paste an image", self)
        holder.setGeometry(16, 93, self.w - 32, 144)
        self.flex, self.flex_min = holder, 72
        dims = thumbnail(holder, self.n.get("image"), self.w - 34, 142)
        self.action(
            16,
            266,
            self.w - 165,
            "Choose file",
            lambda: self.app.load_image(self.key),
            "folder",
        )
        self.action(
            self.w - 141,
            266,
            86,
            "Paste",
            lambda: self.app.load_image(self.key, True),
            "copy",
            anchor="right",
        )
        more = self.action(
            self.w - 47,
            266,
            31,
            "",
            lambda: self.app.image_actions(self.key),
            "dots",
            tip="Preview, copy or save the output",
        )
        more.setEnabled(bool(self.n.get("image")))
        resize = ResizeControl(self.app, self.n, dims, self)
        resize.setGeometry(16, 297, self.w - 32, 65)
        self.port(True, "caption", 383, "Caption")
        field = QPlainTextEdit(self)
        field.setPlaceholderText("Optional text caption…")
        field.setGeometry(16, 402, self.w - 32, 70)
        field.setPlainText(self.n.get("text", ""))
        field.textChanged.connect(lambda: self.app.input_text(self.key, field.toPlainText()))
        image_required(self.app, self.n, self).setGeometry(16, 477, 142, 26)
        return 513


class Lite(QScrollArea):
    """A form for the exact same working copy, never a second graph."""

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.setWidgetResizable(True)

    def rebuild(self):
        position = self.verticalScrollBar().value()
        body = QWidget()
        body.setObjectName("lite")
        layout = QVBoxLayout(body)
        layout.setContentsMargins(26, 18, 26, 18)
        layout.setSpacing(14)
        title = label(elide(self, self.app.doc["name"], max(250, self.width() - 74)), name="title")
        title.setToolTip(self.app.doc["name"])
        layout.addWidget(title)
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
            title = label(elide(self, node["label"], max(150, self.width() - 550)), name="title")
            title.setToolTip(node["label"])
            bar.addWidget(title)
            bar.addStretch()
            if node["label"] != TITLES[kind] and self.width() >= 730:
                bar.addWidget(label(TITLES[kind], name="hint"))
            wrap.addLayout(bar)
            if kind == "size":
                control = SizeControl(self.app, node)
                control.setMaximumWidth(425)
                wrap.addWidget(control)
            elif kind == "lora":
                control = LoraControl(self.app, node)
                control.setMaximumWidth(475)
                wrap.addWidget(control)
            elif kind in ST_KINDS:
                reader = kind == "read_st_card"
                fields = field_values(self.app, node)
                picture = portrait(self.app, node)
                info = QHBoxLayout()
                photo = label("Card" if reader else "Portrait")
                photo.setFixedSize(90, 116)
                thumbnail(photo, picture, 88, 114)
                info.addWidget(photo)
                info.addSpacing(8)
                actions = QVBoxLayout()
                name = fields.get("name", "") or ("Read ST card" if reader else "New character")
                actions.addWidget(
                    label(elide(self, name, max(160, self.width() - 250)), name="title")
                )
                note = self.app.results.get(key, {}).get("filename")
                hint = (
                    "images/" + note
                    if note
                    else "Load a PNG or JSON to read definitions"
                    if reader
                    else "Run saves the card to images/"
                )
                if reader and fields:
                    hint = f"{sum(bool(t) for t in fields.values())} fields · Ready to use"
                actions.addWidget(
                    label(elide(self, hint, max(190, self.width() - 225)), name="hint")
                )
                row = QHBoxLayout()
                if not incoming(self.app.doc, node, "image"):
                    if reader:
                        row.addWidget(
                            button("Load card", "folder", lambda k=key: choose_card(self.app, k))
                        )
                    else:
                        row.addWidget(
                            button("Portrait", "folder", lambda k=key: self.app.load_image(k))
                        )
                fields_btn = button(
                    "View fields" if reader else "Edit fields",
                    "edit",
                    lambda k=key: edit_fields(self.app, k),
                )
                fields_btn.setEnabled(not reader or bool(fields))
                row.addWidget(fields_btn)
                if picture or (reader and fields):
                    row.addWidget(
                        button(
                            symbol="dots",
                            callback=lambda k=key: self.app.image_actions(k),
                            tip="Image actions",
                        )
                    )
                row.addStretch()
                actions.addLayout(row)
                info.addLayout(actions, 1)
                wrap.addLayout(info)
            elif kind == "read_metadata":
                result = self.app.results.get(key, {})
                field = metadata_field(panel, result)
                field.setMinimumHeight(140)
                wrap.addWidget(field)
                if result:
                    bar.addWidget(
                        button("Inspect", "display", lambda r=result: self.app.inspect_metadata(r))
                    )
                    bar.addWidget(
                        button("Copy", "copy", lambda f=field: self.app.copy(f.toPlainText()))
                    )
            elif kind in IMAGE_KINDS:
                pic = label("Run to generate an image" if kind in HORDE_MODELS else "Image preview")
                pic.setFixedHeight(200)
                value = node.get("image") if kind == "image" else self.app.image_value(key)
                dims = thumbnail(pic, value, 420, 196)
                wrap.addWidget(pic)
                if kind in IMAGE_VIEWS:
                    if value:
                        bar.addWidget(
                            button("Full screen", "fit", lambda k=key: self.app.preview_image(k))
                        )
                    if kind == "postprocessing":
                        row = QHBoxLayout()
                        row.addWidget(
                            button(
                                "Adjust",
                                "postprocessing",
                                lambda k=key: edit_adjustments(self.app, k),
                            )
                        )
                        count = sum(bool(v) for v in node.get("adjustments", {}).values())
                        row.addWidget(
                            label(
                                f"{count} active · Local processing" if count else "Neutral",
                                name="hint",
                            )
                        )
                        row.addStretch()
                        wrap.addLayout(row)
                    if kind == "save_image":
                        name = self.app.results.get(key, {}).get("filename", "")
                        wrap.addWidget(
                            label(
                                "images/" + name if name else "Run saves a PNG to images/",
                                name="hint",
                            )
                        )
                elif kind in HORDE_MODELS:
                    bar.addWidget(
                        button("Settings", "tune", lambda k=key: self.app.generation_options(k))
                    )
                else:
                    bar.addWidget(button("Choose", callback=lambda k=key: self.app.load_image(k)))
                    bar.addWidget(
                        button("Paste", callback=lambda k=key: self.app.load_image(k, True))
                    )
                if kind == "image":
                    resize = ResizeControl(self.app, node, dims)
                    resize.setMaximumWidth(425)
                    wrap.addWidget(resize)
                    caption = QPlainTextEdit()
                    caption.setPlainText(node.get("text", ""))
                    caption.setPlaceholderText("Optional text caption…")
                    caption.setFixedHeight(90)
                    caption.textChanged.connect(
                        lambda k=key, f=caption: self.app.input_text(k, f.toPlainText())
                    )
                    wrap.addWidget(caption)
                    wrap.addWidget(image_required(self.app, node))
                if value:
                    bar.addWidget(
                        button(symbol="dots", callback=lambda k=key: self.app.image_actions(k))
                    )
            else:
                field = QPlainTextEdit()
                value = node.get("text", "")
                if kind in ("wildcards_read", "wildcards_write"):
                    row = QHBoxLayout()
                    row.addWidget(label("Bank", name="muted"))
                    row.addWidget(bank_control(self.app, node), 1)
                    wrap.addLayout(row)
                if kind == "chat_input":
                    from .conversation import history, latest_input

                    value = latest_input(history(self.app.chat.turns))
                elif kind == "history":
                    value = self.app.chat.transcript_text()
                elif kind == "template":
                    # The pattern is edited here; the filled result lives on the card.
                    value = node.get("text", "")
                elif kind in TEXT_TOOLS:
                    outputs = self.app.results.get(key, {})
                    value = outputs.get("text", "")
                elif kind == "read_text":
                    value = node.get("text", "")
                elif kind == "save_text":
                    value = self.app.results.get(key, {}).get("text", "")
                elif kind == "wildcards_read":
                    value = self.app.results.get(key, {}).get("text", "")
                elif kind == "wildcards_write":
                    value = self.app.results.get(key, {}).get("report", "")
                elif kind not in ("text", "display"):
                    outputs = self.app.results.get(key, {})
                    value = "\n\n".join(f"{k}: {v}" for k, v in outputs.items())
                if kind in ("chat_input", "history", "return"):
                    bar.addWidget(button("Chat", "chat", lambda: self.app.switch(2)))
                if kind in LLM_KINDS:
                    bar.addWidget(
                        button("Settings", "tune", lambda k=key: self.app.request_options(k))
                    )
                if kind in TEXT_TOOLS and kind != "stats":
                    bar.addWidget(
                        button("Settings", "tune", lambda k=key: self.app.text_options(k))
                    )
                if kind == "read_text":
                    bar.addWidget(button("Choose file", "folder", lambda k=key: self.app.load_text(k)))
                field.setPlainText(value)
                field.setReadOnly(kind not in ("text", "template"))
                field.setPlaceholderText(
                    "Enter text…"
                    if kind == "text"
                    else "Choose a text file…"
                    if kind == "read_text"
                    else "Write a pattern with {a}, {b}, {c} and {d}…"
                    if kind == "template"
                    else "Run to see output…"
                )
                field.setMinimumHeight(104 if kind == "text" else 146)
                field.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
                wrap.addWidget(field)
                if kind == "text":
                    controls = QHBoxLayout()
                    controls.addWidget(dynamic_toggle(self.app, node))
                    controls.addStretch()
                    wrap.addLayout(controls)
                if kind in ("text", "template"):
                    field.textChanged.connect(
                        lambda k=key, f=field: self.app.input_text(k, f.toPlainText())
                    )
                if kind not in ("text", "template"):
                    bar.addWidget(
                        button("Copy", "copy", lambda f=field: self.app.copy(f.toPlainText()))
                    )
                if kind == "save_text":
                    name = self.app.results.get(key, {}).get("filename", "")
                    wrap.addWidget(
                        label(
                            "exports/" + name if name else "Run saves the wired text to exports/",
                            name="hint",
                        )
                    )
            layout.addWidget(panel)
        layout.addStretch(1)
        self.setWidget(body)
        self.verticalScrollBar().setValue(position)
