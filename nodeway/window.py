"""NodeWay desktop application controller and library."""

from __future__ import annotations

import logging
import time
from copy import deepcopy
from pathlib import Path
from threading import Event

from PyQt6.QtCore import QRectF, QSize, Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtGui import QCursor, QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from . import __version__, dialogs
from .canvas import Canvas
from .card_editor import portrait
from .cards import WIDTHS, Lite, elide
from .chat import Chat
from .conversation import chat_branch, history
from .engine import execute
from .horde import ANONYMOUS, horde_key
from .images import decode, input_value, save_images
from .library import FOLDER_ROLE, ID_ROLE, LibraryTree
from .model import (
    HORDE_MODELS,
    IMAGE_KINDS,
    IMAGE_VIEWS,
    LLM_KINDS,
    SEPARATORS,
    ST_KINDS,
    TITLES,
    WorkflowError,
    blank,
    clean_tags,
    connect,
    entry,
    incoming,
    make_node,
    node_by_id,
    uid,
    validate,
)
from .remote import api_base
from .storage import Store, read_json, save_json
from .visuals import ACCENT, COLORS, button, icon, label, pixmap

log = logging.getLogger(__name__)

HELP = f"""NodeWay {__version__}   ·   Desktop shortcuts

Double-click the canvas to add a Text Input. Use Ctrl+K to find any
node by name. Move a node by its header, drag empty space to pan,
and scroll to zoom. Click or drag between compatible dots to connect.
Right-click a dot to disconnect it. An output can have several wires.

To compose text, connect a Text Input to a Text Display and press Run.
Dynamic prompts samples choices such as {{red|blue}} once per input.
Use __colors__ for a list in wildcards/colors.txt. Turn the option off
for literal text. Use Combine to join several inputs; click a row to
set its order, prefix and postfix. XML Parser can discover output tags.

Image Input can limit the long edge, short edge or total megapixels.
Size Pick supplies width and height to either Stable Horde model.
Wire up to five LoRA outputs to a model. Triggers follow the positive
prompt in socket order. Fetch samplers in Generation settings.
Display Image previews in memory. Save Image writes to images/ on Run.
Use the image menu to view full-screen, copy or save manually.

Use a node’s menu to choose Available in Lite Mode. Chat can connect
a model on demand. For manual wiring use Chat History → LLM Request
→ Return Chat Response. Retry adds an alternative, not another turn.

Ctrl+Enter   Run workflow               Ctrl+S   Save
Ctrl+O         Import JSON                  Ctrl+N   New workflow
Ctrl+Z         Undo                               Ctrl+Y   Redo
Ctrl+D         Duplicate selection      Ctrl+K   Find a node
F                 Fit graph                         Esc       Cancel connection

LLM Request can end with an assistant Prefill for supported models.
Text Completion sends a raw Prompt to /completions, with an optional
Suffix for insertion. Wires override typed Prefill and Suffix values.

Set a hosted HTTPS API base URL in API settings. Only the URL
and Stable Horde key are saved to config/settings.json. The LLM key
is kept in memory. Connected inputs may go to paid APIs. Anonymous
image requests are shared. Review imported workflows before running.

Read ST card loads a PNG or JSON. Connect individual definitions as text.
Write ST card accepts a portrait and optional fields. Wires override typed
values. Run saves a V2/V3 character PNG in images/. More fields reveals
additional sockets. Read new cards with Load card, not a screenshot.

Save as preset creates a reusable copy. Use Ctrl+Shift+N for folders.
Drag a file to a folder or right-click to move, rename, export or delete.
Ctrl+F searches names and paths. Enter opens a match. Alt+Left and
Alt+Right revisit saved workflows; F5 rescans without replacing your work.
The most recent working copy is restored on startup."""


class Worker(QThread):
    completed = pyqtSignal(object, object)
    failed = pyqtSignal(str)
    progress = pyqtSignal(str)

    def __init__(self, doc, credentials, parent, messages, chat_only):
        super().__init__(parent)
        self.doc, self.credentials = doc, credentials
        self.messages, self.chat_only = messages, chat_only
        self.stop = Event()
        self.root = parent.store.root

    def run(self):
        try:
            graph, values = execute(
                self.doc,
                self.credentials,
                lambda n: self.progress.emit("Running " + n["label"] + "..."),
                root=self.root,
                chat_only=self.chat_only,
                history=self.messages,
                cancel=self.stop,
                progress=self.progress.emit,
            )
            self.completed.emit(graph, values)
        except WorkflowError as exc:
            self.failed.emit(str(exc))
        except Exception:
            log.exception("Unexpected workflow failure")
            self.failed.emit("Unexpected workflow failure. See the log for details.")
        finally:
            self.credentials.clear()


def bar(name, height, padding=14):
    frame = QFrame()
    frame.setFixedHeight(height)
    frame.setObjectName(name)
    row = QHBoxLayout(frame)
    row.setContentsMargins(padding, 0, padding, 0)
    row.setSpacing(7)
    return frame, row


class Window(QMainWindow):
    def __init__(self, store: Store):
        super().__init__()
        self.store = store
        self.credentials = store.settings()
        self.compact = None
        self.fit_on_redraw = False
        self.doc = deepcopy(store.restore() or blank())
        self.results = {}
        self.undo_stack, self.redo_stack = [], []
        self.last_change = (None, 0)
        self.running = False
        self.mode = 0
        self.setWindowIcon(icon("brand"))
        # Keep the restored size usable even if the desktop ignores maximization.
        area = self.screen().availableGeometry()
        self.resize(min(1430, area.width()), min(890, area.height() - 40))
        self.setMinimumSize(720, 460)
        self.setObjectName("main")
        self.base = QWidget()
        self.base.setObjectName("base")
        self.setCentralWidget(self.base)
        self.root = QVBoxLayout(self.base)
        self.root.setContentsMargins(0, 0, 0, 0)
        self.root.setSpacing(0)
        self.header()
        body = QHBoxLayout()
        body.setSpacing(0)
        self.root.addLayout(body, 1)
        self.sidebar = self.build_sidebar()
        body.addWidget(self.sidebar)
        workspace = QVBoxLayout()
        workspace.setSpacing(0)
        body.addLayout(workspace, 1)
        workspace.addWidget(self.toolbar())
        self.stack = QStackedWidget()
        self.stack.setMinimumSize(160, 120)
        self.view = Canvas(self)
        self.lite = Lite(self)
        self.stack.addWidget(self.view)
        self.stack.addWidget(self.lite)
        self.chat = Chat(self)
        self.stack.addWidget(self.chat)
        workspace.addWidget(self.stack, 1)
        self.footer()
        self.session_timer = QTimer(self)
        self.session_timer.setSingleShot(True)
        self.session_timer.timeout.connect(self.write_session)
        self.refresh_timer = QTimer(self)
        self.refresh_timer.setSingleShot(True)
        self.refresh_timer.timeout.connect(self.redraw)
        for keys, action in [
            ("Ctrl+S", self.save),
            ("Ctrl+N", self.new),
            ("Ctrl+O", self.import_file),
            ("Ctrl+Return", self.run),
            ("Ctrl+Enter", self.run),
            ("Ctrl+Z", self.undo),
            ("Ctrl+Y", self.redo),
            ("Ctrl+Shift+Z", self.redo),
            ("Ctrl+K", self.focus_palette),
            ("Ctrl+F", self.find),
            ("Ctrl+Shift+N", self.list.new_folder),
            ("Alt+Left", self.list.travel),
            ("Alt+Right", lambda: self.list.travel(True)),
            ("F5", self.list.reload),
            ("F1", self.help),
        ]:
            QShortcut(QKeySequence(keys), self).activated.connect(action)
        self.refresh_library()
        self.redraw()
        self.update_chrome()
        self.view.setFocus()
        QTimer.singleShot(0, self.view.fit)

    def header(self):
        top, row = bar("top", 59, 20)
        self.top = top
        logo = label()
        logo.setPixmap(pixmap("brand", size=30))
        row.addWidget(logo)
        brand = label("NodeWay", name="brand")
        self.brand = brand
        brand.setMinimumWidth(180)
        row.addWidget(brand)
        self.tabs = []
        for i, (name, symbol) in enumerate(
            [("Editor", "graph"), ("Lite", "lite"), ("Chat", "chat")]
        ):
            b = button(name, symbol, lambda k=i: self.switch(k), flat=True)
            b.setObjectName("tab")
            b.setFixedHeight(58)
            b.setCheckable(True)
            b.setChecked(i == 0)
            self.tabs.append(b)
            row.addWidget(b)
        row.addStretch()
        row.addWidget(button("API settings", "tune", self.settings))
        row.addWidget(button("Help", "help", self.help, tip="Desktop shortcuts (F1)", flat=True))
        self.root.addWidget(top)

    def build_sidebar(self):
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(254)
        col = QVBoxLayout(sidebar)
        col.setContentsMargins(13, 14, 13, 10)
        col.setSpacing(11)
        head = QHBoxLayout()
        head.setSpacing(3)
        self.library_title = label("Workflow Library", name="title")
        head.addWidget(self.library_title)
        head.addStretch(1)
        head.addWidget(
            button(
                symbol="new_folder",
                callback=lambda: self.list.new_folder(),
                tip="New folder (Ctrl+Shift+N)",
                flat=True,
            )
        )
        head.addWidget(button(symbol="plus", callback=self.new, tip="New workflow (Ctrl+N)"))
        col.addLayout(head)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search workflows…")
        self.search.setClearButtonEnabled(True)
        self.search.addAction(icon("search", "#a2a2a2"), QLineEdit.ActionPosition.LeadingPosition)
        self.search.textChanged.connect(self.refresh_library)
        col.addWidget(self.search)
        self.list = LibraryTree(self)
        self.search.returnPressed.connect(self.list.first_match)
        self.search.setToolTip("Search all folders · Enter opens a match")
        col.addWidget(self.list, 3)
        filebar = QHBoxLayout()
        filebar.addWidget(button("Import", "import", self.import_file, "Import JSON (Ctrl+O)"))
        filebar.addWidget(button("Export", "export", self.export_file, "Export current workflow"))
        col.addLayout(filebar)
        divider = QFrame()
        divider.setFixedHeight(2)
        divider.setObjectName("divider")
        col.addWidget(divider)
        palette_title = label("Node Palette", name="title")
        col.addWidget(palette_title)
        self.node_search = QLineEdit()
        self.node_search.addAction(
            icon("search", "#a2a2a2"), QLineEdit.ActionPosition.LeadingPosition
        )
        self.node_search.setPlaceholderText("Find a node…   Ctrl+K")
        self.node_search.setClearButtonEnabled(True)
        self.node_search.textChanged.connect(self.filter_nodes)
        self.node_search.returnPressed.connect(self.add_first_match)
        col.addWidget(self.node_search)
        self.node_buttons = {}
        scroller = QScrollArea()
        scroller.setWidgetResizable(True)
        palette = QWidget()
        palette.setStyleSheet("QWidget#paletteWrap {background:#262626;}")
        palette.setObjectName("paletteWrap")
        rows = QVBoxLayout(palette)
        rows.setSpacing(2)
        rows.setContentsMargins(0, 0, 0, 0)
        for kind, name in TITLES.items():
            b = button(
                "  " + name,
                kind,
                lambda k=kind: self.add_node(k),
                "Add " + name,
                True,
                COLORS[kind],
            )
            b.setIconSize(QSize(19, 19))
            b.setObjectName("palette")
            b.setMinimumHeight(30)
            self.node_buttons[kind] = b
            rows.addWidget(b)
        self.no_nodes = label("No matching nodes", name="hint")
        self.no_nodes.hide()
        rows.addWidget(self.no_nodes)
        rows.addStretch()
        scroller.setWidget(palette)
        col.addWidget(scroller, 5)
        self.palette_controls = (divider, palette_title, self.node_search, scroller)
        return sidebar

    def filter_nodes(self, text):
        term = text.strip().casefold()
        aliases = {
            "llm": "chat completion prefill",
            "text_completion": "llm prompt",
            "lora": "stable horde adapter",
            "anima": "stable horde image request",
            "krea": "stable horde image request",
        }
        matched = False
        for kind, btn in self.node_buttons.items():
            show = term in f"{TITLES[kind]} {kind} {aliases.get(kind, '')}".casefold()
            btn.setVisible(show)
            matched |= show
        self.no_nodes.setVisible(not matched)

    def add_first_match(self):
        for kind, btn in self.node_buttons.items():
            if not btn.isHidden():
                self.add_node(kind)
                self.node_search.clear()
                self.view.setFocus()
                return

    def focus_palette(self):
        if not self.running:
            self.switch(0)
            self.sidebar.show()
            self.node_search.setFocus()
            self.node_search.selectAll()

    def find(self):
        if self.running:
            return
        if self.mode == 2:
            self.chat.find()
            return
        self.sidebar.show()
        self.search.setFocus()
        self.search.selectAll()

    def toolbar(self):
        panel, row = bar("strip", 57)
        self.strip = panel
        row.addWidget(
            button(
                symbol="panel",
                callback=lambda: self.sidebar.setVisible(self.sidebar.isHidden()),
                tip="Toggle library",
                flat=True,
            )
        )
        self.back_btn = button(
            symbol="prev", callback=self.list.travel, flat=True, tip="Previous workflow (Alt+Left)"
        )
        self.next_btn = button(
            symbol="next",
            callback=lambda: self.list.travel(True),
            flat=True,
            tip="Next workflow (Alt+Right)",
        )
        row.addWidget(self.back_btn)
        row.addWidget(self.next_btn)
        self.name_button = button("Workflow", "down", self.workflow_menu, "Workflow options", True)
        self.name_button.setStyleSheet("font-weight:600; font-size:14px;")
        row.addWidget(self.name_button)
        row.addWidget(button(symbol="save", callback=self.save, tip="Save (Ctrl+S)", flat=True))
        self.undo_btn = button(symbol="undo", callback=self.undo, tip="Undo (Ctrl+Z)", flat=True)
        self.redo_btn = button(symbol="redo", callback=self.redo, tip="Redo (Ctrl+Y)", flat=True)
        row.addWidget(self.undo_btn)
        row.addWidget(self.redo_btn)
        row.addStretch()
        self.add_button = button("Add Node", "plus", lambda: self.add_menu(QCursor.pos(), None))
        self.add_button.setMinimumHeight(35)
        self.add_button.setToolTip("Add Node")
        row.addWidget(self.add_button)
        self.run_button = button(
            "Run", "play", self.run, "Run workflow (Ctrl+Enter)", color="#172108"
        )
        self.run_button.setObjectName("run")
        row.addWidget(self.run_button)
        return panel

    def footer(self):
        panel, row = bar("status", 37)
        self.status = label("●  Ready", name="small")
        self.status.setStyleSheet("color:" + ACCENT)
        self.status.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.status.setMinimumWidth(60)
        row.addWidget(self.status, 1)
        self.stop_button = button("Cancel run", "close", self.cancel_run)
        self.stop_button.hide()
        row.addWidget(self.stop_button)
        self.counts = label(name="muted")
        row.addWidget(self.counts)
        row.addSpacing(15)
        self.zoom_controls = QWidget()
        zoom = QHBoxLayout(self.zoom_controls)
        zoom.setContentsMargins(0, 0, 0, 0)
        zoom.setSpacing(4)
        self.zoom_label = label("100%", name="small")
        self.zoom_label.setFixedWidth(44)
        self.zoom_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        zoom.addWidget(
            button(symbol="minus", callback=lambda: self.view.zoom(0.9), tip="Zoom out", flat=True)
        )
        zoom.addWidget(self.zoom_label)
        zoom.addWidget(
            button(
                symbol="plus", callback=lambda: self.view.zoom(1 / 0.9), tip="Zoom in", flat=True
            )
        )
        zoom.addWidget(
            button(symbol="fit", callback=self.view.fit, tip="Fit canvas (F)", flat=True)
        )
        row.addWidget(self.zoom_controls)
        row.addWidget(button("Logs", "log", self.show_logs, flat=True))
        self.root.addWidget(panel)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not hasattr(self, "run_button"):
            return
        compact = self.width() < 1050 or self.height() < 690
        if self.compact != compact:
            self.compact = compact
            self.top.setFixedHeight(45 if compact else 59)
            self.brand.setMinimumWidth(115 if compact else 180)
            for tab in self.tabs:
                tab.setFixedHeight(44 if compact else 58)
                tab.setStyleSheet("padding:5px 10px;" if compact else "")
            self.strip.setFixedHeight(44 if compact else 57)
            self.strip.layout().setSpacing(3 if compact else 7)
            m = 6 if compact else 14
            self.strip.layout().setContentsMargins(m, 0, m, 0)
            self.sidebar.setFixedWidth(232 if compact else 254)
            self.sidebar.layout().setContentsMargins(
                *((8, 6, 8, 6) if compact else (13, 14, 13, 10))
            )
            self.sidebar.layout().setSpacing(5 if compact else 11)
            self.library_title.setStyleSheet("font-size:13px;" if compact else "")
            self.add_button.setText("" if compact else "  Add Node")
            self.add_button.setFixedWidth(36 if compact else 119)
            self.run_button.setStyleSheet("padding:6px 13px;" if compact else "")
            self.name_button.setMaximumWidth(126 if compact else 265)
        self.update_chrome()

    def switch(self, mode):
        # Lite edits deliberately avoid rebuilding the form while typing. Sync
        # the scene when leaving it, even if the user has not executed yet.
        if self.mode == 1 and mode != 1:
            self.view.rebuild()
        self.mode = mode
        for i, tab in enumerate(self.tabs):
            tab.setChecked(i == mode)
        if mode == 1:
            self.lite.rebuild()
        if mode == 2:
            self.chat.rebuild()
        self.stack.setCurrentIndex(mode)
        for widget in self.palette_controls:
            widget.setVisible(mode == 0)
        self.add_button.setVisible(mode == 0)
        self.zoom_controls.setVisible(mode == 0)
        self.run_button.setVisible(mode != 2)
        self.undo_btn.setVisible(mode != 2)
        self.redo_btn.setVisible(mode != 2)
        if mode == 2:
            self.chat.field.setFocus()

    def notify(self, text, error=False):
        self.status.setText("●  " + elide(self.status, text, max(270, self.width() - 540)))
        self.status.setToolTip(text)
        self.status.setStyleSheet("color:" + ("#ff9898" if error else ACCENT))
        if error:
            log.error("%s", text)

    def help(self):
        dialogs.show_text(self, "NodeWay help", HELP)

    def settings(self):
        settings = dialogs.api_settings(self, self.credentials)
        if settings is None:
            return
        try:
            if settings["url"]:
                api_base(settings)
            self.store.save_settings(settings)
            self.credentials = settings
            self.chat.approved = False
            self.notify("Settings saved")
        except WorkflowError as exc:
            self.notify(str(exc), True)
            QMessageBox.warning(self, "Invalid settings", str(exc))
        except OSError:
            self.notify("Cannot save settings. Check config/ permissions.", True)

    def show_logs(self):
        try:
            path = self.store.log_path
            text = (
                path.read_text(encoding="utf-8", errors="replace")
                if path.exists()
                else "No events."
            )
        except OSError:
            self.notify("Cannot read logs/nodeway.log.", True)
            return
        dialogs.show_text(
            self, "NodeWay log · latest first", "\n".join(reversed(text.splitlines()[-1500:]))
        )

    def copy(self, value):
        QApplication.clipboard().setText(value)
        self.notify("Copied to clipboard")

    @property
    def dirty(self):
        saved = self.store.library.get(self.doc["id"])
        if saved:
            return saved[0] != self.doc
        return bool(self.doc["nodes"] or self.doc["name"] != "Untitled Workflow")

    def update_chrome(self):
        title = self.doc["name"] + ("  *" if self.dirty else "")
        width = 80 if self.compact else min(215, max(135, self.width() - 825))
        short = elide(self.name_button, self.doc["name"], width - (12 if self.dirty else 0))
        self.name_button.setText("  " + short + (" *" if self.dirty else ""))
        self.name_button.setToolTip(title + "  ·  Workflow options")
        self.setWindowTitle(title + " — NodeWay")
        self.undo_btn.setEnabled(bool(self.undo_stack))
        self.redo_btn.setEnabled(bool(self.redo_stack))
        self.counts.setText(
            f"{len(self.doc['nodes'])} nodes   ·   {len(self.doc['links'])} connections"
        )

    def redraw(self):
        if self.mode == 1:
            self.lite.rebuild()
            return
        self.view.rebuild()
        if self.fit_on_redraw:
            self.view.fit()
            self.fit_on_redraw = False

    def write_session(self):
        try:
            save_json(self.store.session_path, validate(self.doc))
        except Exception:
            log.exception("Recovery save failed")
            self.notify("Cannot update recovery file. Check permissions and file size.", True)

    def apply(self, doc, redraw=True, group=None):
        if self.doc == doc:
            return
        previous, stamp = self.last_change
        now = time.monotonic()
        if not group or group != previous or now - stamp > 0.75:
            self.undo_stack = (self.undo_stack + [self.doc])[-60:]
        self.last_change = (group, now)
        self.redo_stack.clear()
        self.doc = doc
        self.chat.approved = False
        self.update_chrome()
        self.session_timer.start(650)
        if redraw:
            self.refresh_timer.start(0)

    def undo(self, reverse=False):
        if self.running or self.mode == 2:
            return
        src, dst = (
            (self.redo_stack, self.undo_stack) if reverse else (self.undo_stack, self.redo_stack)
        )
        if src:
            dst.append(self.doc)
            self.doc = src.pop()
            self.chat.approved = False
            self.last_change = (None, 0)
            self.update_chrome()
            self.refresh_timer.start(0)
            self.session_timer.start(650)

    def redo(self):
        self.undo(True)

    def patch(self, key, values, redraw=True, group=None):
        # Copy only the edited node. Immutable strings, other nodes, and links
        # can be shared by undo records on every keystroke.
        original = node_by_id(self.doc, key)
        if not original:
            return
        target = original.copy()
        doc = {**self.doc, "nodes": [target if n is original else n for n in self.doc["nodes"]]}
        for k, value in values.items():
            if value is None:
                target.pop(k, None)
            else:
                target[k] = value
        if "image" in values or "stFields" in values:
            self.results.pop(key, None)
            self.clear_previews(key)
        self.apply(doc, redraw, group)

    def clear_previews(self, key):
        for link in self.doc["links"]:
            if link["from"] == key and link["port"] == "image":
                self.results.pop(link["to"], None)

    def input_text(self, key, value):
        self.patch(key, {"text": value}, False, key)

    def refresh_library(self):
        self.list.refresh()

    def can_leave(self):
        if not self.dirty:
            return True
        opt = QMessageBox.StandardButton
        reply = QMessageBox.question(
            self,
            "Unsaved workflow",
            "Save the current workflow before switching?",
            opt.Save | opt.Discard | opt.Cancel,
            opt.Save,
        )
        return reply == opt.Discard or (reply == opt.Save and self.save())

    def open_doc(self, doc, *, remember=True):
        if remember and self.doc["id"] != doc["id"]:
            self.list.remember(self.doc["id"])
        self.doc = deepcopy(doc)
        self.chat.load()
        self.results = {}
        self.last_change = (None, 0)
        self.undo_stack.clear()
        self.redo_stack.clear()
        self.view.selected = None
        self.node_search.clear()
        self.refresh_library()
        self.switch(0)
        self.redraw()
        self.view.fit()
        self.update_chrome()
        self.notify("Ready")
        self.session_timer.start(250)

    def select_library(self, item):
        if self.running:
            return
        key = item.data(0, ID_ROLE)
        if not key:
            if item.data(0, FOLDER_ROLE):
                item.setExpanded(not item.isExpanded())
            return
        if key == self.doc["id"]:
            return
        if not self.can_leave():
            self.refresh_library()
            return
        doc, preset, _ = self.store.library[key]
        self.open_doc({**doc, "id": uid()} if preset else doc)
        if preset:
            self.notify("Opened preset as a new workflow")

    def workflow_menu(self):
        menu = QMenu(self)
        for text, callback in [
            ("New workflow…", self.new),
            ("Rename…", self.rename),
            ("Save", self.save),
            ("Save as…", lambda: self.save(True)),
            ("Save as preset…", lambda: self.save(True, True)),
            ("Import JSON…", self.import_file),
            ("Export JSON…", self.export_file),
        ]:
            menu.addAction(text, callback)
        menu.exec(QCursor.pos())

    def new(self, parent=None):
        if self.running or not self.can_leave():
            return
        name, folder = self.list.save_destination(
            "New workflow", "Untitled Workflow", parent=parent
        )
        if name:
            doc = blank(name)
            try:
                self.store.write(doc, folder=folder)
            except (OSError, WorkflowError, RuntimeError):
                log.exception("Create workflow failed")
                self.notify("Could not create workflow. Check the library folder.", True)
                return
            self.search.clear()
            self.open_doc(doc)

    def rename(self):
        name = dialogs.ask(self, "Rename workflow", self.doc["name"])
        if name:
            self.apply({**self.doc, "name": name})

    def save(self, copy=False, preset=False):
        if self.running:
            return False
        doc = deepcopy(self.doc)
        folder = self.list.selection_folder(preset)
        if copy:
            name, folder = self.list.save_destination(
                "Save as preset" if preset else "Save as",
                doc["name"] + ("" if preset else " copy"),
                preset,
            )
            if not name:
                return False
            doc.update(id=uid(), name=name)
        try:
            self.store.write(doc, preset, folder)
        except Exception as exc:
            log.exception("Save failed")
            self.notify("Could not save: " + str(exc), True)
            return False
        if copy:
            self.search.clear()
        if copy and not preset:
            self.open_doc(doc)
        self.list.refresh(reveal=doc["id"])
        self.update_chrome()
        self.notify("Preset saved" if preset else "Workflow saved")
        return True

    def import_file(self, filename=None):
        if self.running:
            return
        if not filename:
            filename, _ = QFileDialog.getOpenFileName(
                self,
                "Import workflow",
                str(self.store.root),
                "NodeWay JSON (*.json)",
                options=QFileDialog.Option.ReadOnly,
            )
        if filename:
            try:
                doc = validate(read_json(Path(filename)))
                if self.can_leave():
                    self.open_doc({**doc, "id": uid()})
                    self.notify("Imported · Save to add to library")
            except Exception:
                log.exception("Import failed")
                self.notify("Could not open this NodeWay file. See Logs.", True)

    def export_file(self, doc=None):
        doc = doc or self.doc
        filename = dialogs.ask(
            self,
            "Export workflow",
            doc["name"],
            "File name",
            100,
            "Create a JSON copy in exports/ next to nw.py. Existing copies are kept.",
        )
        if filename:
            try:
                path = self.store.export(doc, filename)
                self.notify("Exported to exports/" + path.name)
            except WorkflowError as exc:
                self.notify(str(exc), True)
            except OSError:
                self.notify("Cannot export the workflow. Check exports/ permissions.", True)

    def add_menu(self, point, scene_pos):
        menu = QMenu(self)
        for kind, title in TITLES.items():
            menu.addAction(
                icon(kind, COLORS[kind]),
                title,
                lambda checked=False, k=kind: self.add_node(k, scene_pos),
            )
        menu.exec(point)

    def add_node(self, kind, position=None):
        if len(self.doc["nodes"]) >= 300:
            self.notify("Maximum of 300 nodes reached.", True)
            return
        if position is not None:
            x, y = position.x(), position.y()
        else:
            center = self.view.center()
            cx, cy = center.x() - WIDTHS[kind] / 2, center.y() - 130
            occupied = [
                card.sceneBoundingRect().adjusted(-28, -28, 28, 28)
                for card in self.view.cards.values()
            ]
            height = (
                490
                if kind in ("image", *ST_KINDS)
                else (410 if kind in (*IMAGE_VIEWS, *HORDE_MODELS) else 344)
            )
            side = (
                -395
                if kind in ("text", "image", "size", "lora", "history", "read_st_card")
                else 395
            )
            offsets = [
                (0, 0),
                (side, 0),
                (0, 360),
                (0, -360),
                (-side, 0),
                (side, 360),
                (-side, 360),
            ]
            x, y = max((r.right() for r in occupied), default=cx) + 60, cy
            for dx, dy in offsets:
                area = QRectF(cx + dx, cy + dy, WIDTHS[kind], height)
                if not any(r.intersects(area) for r in occupied):
                    x, y = area.x(), area.y()
                    break
            visible = self.view.mapToScene(self.view.viewport().rect()).boundingRect()
            self.fit_on_redraw = not visible.contains(QRectF(x, y, WIDTHS[kind], height))
        if max(abs(x), abs(y)) > 100000:
            self.notify("Add nodes closer to the center of the canvas.", True)
            return
        node = make_node(kind, round(x), round(y))
        number = 2
        while any(n["label"] == node["label"] for n in self.doc["nodes"]):
            node["label"] = f"{TITLES[kind]} {number}"
            number += 1
        self.view.selected = node["id"]
        self.apply({**self.doc, "nodes": self.doc["nodes"] + [node]})

    def node_menu(self, key, point):
        node = node_by_id(self.doc, key)
        menu = QMenu(self)
        rename = menu.addAction("Edit label…")
        lite = menu.addAction("Available in Lite Mode")
        lite.setCheckable(True)
        lite.setChecked(node["lite"])
        view = menu.addAction("Inspect last result…")
        view.setEnabled(key in self.results and node["kind"] not in IMAGE_KINDS)
        menu.addSeparator()
        duplicate = menu.addAction("Duplicate")
        delete = menu.addAction("Delete node")
        item = menu.exec(point)
        if item == rename:
            self.rename_node(key)
        elif item == lite:
            self.patch(key, {"lite": not node["lite"]})
        elif item == duplicate:
            self.duplicate_node(key)
        elif item == view:
            dialogs.show_text(
                self, node["label"], "\n\n".join(f"{p}: {v}" for p, v in self.results[key].items())
            )
        elif item == delete:
            self.delete_node(key)

    def duplicate_node(self, key):
        if len(self.doc["nodes"]) >= 300:
            self.notify("Maximum of 300 nodes reached.", True)
            return
        node = node_by_id(self.doc, key)
        if not node:
            return
        other = {
            **deepcopy(node),
            "id": uid(),
            "label": node["label"][:74] + " copy",
            "x": min(100000, node["x"] + 40),
            "y": min(100000, node["y"] + 50),
        }
        self.view.selected = other["id"]
        self.apply({**self.doc, "nodes": self.doc["nodes"] + [other]})

    def rename_node(self, key):
        name = dialogs.ask(self, "Edit node label", node_by_id(self.doc, key)["label"], "Label")
        if name:
            self.patch(key, {"label": name})

    def delete_node(self, key):
        self.clear_previews(key)
        self.results.pop(key, None)
        self.apply(
            {
                **self.doc,
                "nodes": [n for n in self.doc["nodes"] if n["id"] != key],
                "links": [
                    link for link in self.doc["links"] if key not in (link["from"], link["to"])
                ],
            }
        )

    def wire(self, a, p, b, q):
        doc = deepcopy(self.doc)
        try:
            connect(doc, a, p, b, q)
            if q == "image":
                self.results.pop(b, None)
            self.apply(doc)
            self.notify("Connected")
        except WorkflowError as exc:
            self.notify(str(exc), True)

    def disconnect(self, key, output, port):
        if port == "image":
            if output:
                self.clear_previews(key)
            else:
                self.results.pop(key, None)
        a, b = ("from", "port") if output else ("to", "input")
        self.apply(
            {
                **self.doc,
                "links": [link for link in self.doc["links"] if (link[a], link[b]) != (key, port)],
            }
        )

    def add_row(self, key):
        rows = node_by_id(self.doc, key)["entries"]
        if len(rows) < 500:
            self.patch(key, {"entries": rows + [entry()]})

    def edit_row(self, key, index, source):
        doc = deepcopy(self.doc)
        rows = node_by_id(doc, key)["entries"]
        settings = dialogs.row_settings(self, rows[index], source, index, len(rows))
        if settings:
            position, row, remove = settings
            rows.pop(index)
            if remove:
                doc["links"] = [
                    link for link in doc["links"] if (link["to"], link["input"]) != (key, row["id"])
                ]
            else:
                rows.insert(position, row)
            self.apply(doc)

    def separator(self, key, choice, initial):
        value = SEPARATORS.get(choice)
        if value is None:
            value = dialogs.ask(
                self,
                "Custom separator",
                initial.replace("\n", "\\n"),
                "Text",
                10000,
                "Use \\n for a line break.",
                True,
            )
        if value is not None:
            self.patch(key, {"separator": value.replace("\\n", "\n")})
        else:
            self.refresh_timer.start(0)

    def edit_tags(self, key):
        doc = deepcopy(self.doc)
        node = node_by_id(doc, key)
        value = dialogs.ask(
            self,
            "XML output tags",
            ", ".join(node["tags"]),
            "Tag names",
            20000,
            "Comma-separated labels. Tags found during a run are added automatically. Removing a tag also removes its links.",
            True,
        )
        if value is not None:
            try:
                node["tags"] = clean_tags(value)
                doc["links"] = [
                    link
                    for link in doc["links"]
                    if link["from"] != key or link["port"] in node["tags"]
                ]
                self.apply(doc)
            except WorkflowError as exc:
                self.notify(str(exc), True)

    def request_options(self, key):
        values = dialogs.request_settings(self, node_by_id(self.doc, key))
        if values:
            self.patch(key, values)

    def generation_options(self, key):
        values = dialogs.generation_settings(self, node_by_id(self.doc, key))
        if values:
            self.patch(key, values)

    def post_options(self, key):
        values = dialogs.post_settings(self, node_by_id(self.doc, key))
        if values:
            self.patch(key, values)

    def load_image(self, key, pasted=False):
        try:
            data = dialogs.image_data(self, pasted, node_by_id(self.doc, key))
            if data:
                self.patch(key, {"image": data})
        except WorkflowError as exc:
            self.notify(str(exc), True)

    def image_value(self, key):
        node = node_by_id(self.doc, key)
        if node["kind"] in ST_KINDS:
            return portrait(self, node)
        if node["kind"] == "image":
            return input_value(node)
        if node["kind"] in IMAGE_VIEWS:
            return self.results.get(key, {}).get("image", "")
        return node.get("image", "")

    def preview_image(self, key):
        try:
            pix = dialogs.image_pixmap(self.image_value(key))
            if pix.isNull():
                raise WorkflowError("There is no readable preview yet.")
            dialogs.fullscreen(self, pix)
        except WorkflowError as exc:
            self.notify(str(exc), True)

    def copy_image(self, key):
        try:
            QApplication.clipboard().setImage(decode(self.image_value(key)))
            self.notify("Image copied")
        except WorkflowError as exc:
            self.notify(str(exc), True)

    def save_image(self, key):
        try:
            saved = save_images(self.store.root, {key: self.image_value(key)})
            self.notify("Saved to images/" + saved[key])
        except WorkflowError as exc:
            self.notify(str(exc), True)
        except OSError:
            self.notify("Could not save the image. Check images/ permissions.", True)

    def image_actions(self, key):
        menu = QMenu(self)
        full = menu.addAction("Full screen")
        copy = menu.addAction("Copy image")
        save = menu.addAction("Save to ./images")
        node = node_by_id(self.doc, key)
        output = node["kind"] in IMAGE_VIEWS or (
            node["kind"] in ST_KINDS and incoming(self.doc, node, "image")
        )
        reader = node["kind"] == "read_st_card"
        remove = menu.addAction(
            "Clear preview" if output else "Clear card" if reader else "Clear image"
        )
        selection = menu.exec(QCursor.pos())
        if selection == full:
            self.preview_image(key)
        elif selection == copy:
            self.copy_image(key)
        elif selection == save:
            self.save_image(key)
        elif selection == remove:
            if output:
                self.results.pop(key, None)
                self.refresh_timer.start(0)
            elif reader:
                self.patch(key, {"image": None, "stFields": {}, "stVersion": None})
            else:
                self.patch(key, {"image": None})

    def run(self, chat_only=False, retry=None, user_message=None):
        if self.running:
            return
        if self.mode == 2 and not chat_only:
            self.chat.send()
            return
        if not self.doc["nodes"]:
            self.notify("Add a node before running.")
            return
        try:
            branch = chat_branch(self.doc) if chat_only else self.doc["nodes"]
            services = []
            if any(n["kind"] in LLM_KINDS for n in branch):
                api_base(self.credentials)
                services.append("your custom LLM endpoint")
            if any(n["kind"] in HORDE_MODELS for n in branch):
                services.append("Stable Horde volunteers")
        except WorkflowError as exc:
            self.notify(str(exc), True)
            if (
                QMessageBox.question(self, "Check API settings", str(exc) + "\nOpen API settings?")
                == QMessageBox.StandardButton.Yes
            ):
                self.settings()
            return
        if services and not (chat_only and self.chat.approved):
            text = "Send connected inputs to " + " and ".join(services) + "? API charges may apply."
            candidates = max(n.get("bestOf", 1) for n in branch)
            if candidates > 1:
                text += f"\nBest of can bill up to {candidates} candidates per text completion."
            if any(n["kind"] == "history" for n in branch):
                text += "\nThis includes the active chat history."
            if any(
                n["kind"] in HORDE_MODELS
                and (n.get("shared") or horde_key(self.credentials) == ANONYMOUS)
                for n in branch
            ):
                text += "\nShared or anonymous generations are shared with LAION."
            if chat_only:
                text += "\nThis also authorizes subsequent sends and retries for this chat until you edit the graph or settings."
            if QMessageBox.question(self, "Send to API", text) != QMessageBox.StandardButton.Yes:
                return
            self.chat.approved = chat_only
        if user_message is not None and not self.chat.accept_user(user_message):
            return
        self.running = True
        self.retry = retry
        self.toggle_run_state(True)
        self.start_time = time.monotonic()
        log.info("Run started: %d nodes", len(branch))
        self.worker = Worker(
            self.doc, self.credentials.copy(), self, history(self.chat.turns, retry), chat_only
        )
        self.worker.progress.connect(self.notify)
        self.worker.completed.connect(self.finished_run)
        self.worker.failed.connect(self.run_error)
        self.worker.finished.connect(self.unlock)
        self.worker.finished.connect(self.worker.deleteLater)
        self.worker.start()

    def run_error(self, message):
        if self.worker.stop.is_set():
            self.notify("Run cancelled")
            log.info("Run cancelled")
            return
        self.notify(message, True)
        QMessageBox.warning(self, "Workflow stopped", message)

    def finished_run(self, doc, values):
        if self.worker.chat_only:
            self.results.update(values)
        else:
            self.results = values
        approved = self.chat.approved
        self.apply(doc)
        self.chat.approved = approved
        for node in doc["nodes"]:
            if node["kind"] == "return" and not self.chat.receive(
                values[node["id"]]["text"], self.retry
            ):
                dialogs.show_text(self, "Unsaved chat response", values[node["id"]]["text"])
                return
        self.refresh_timer.start(0)
        duration = (time.monotonic() - self.start_time) * 1000
        saved = sum("filename" in result for result in values.values())
        summary = f"  ·  {saved} saved to images/" if saved else ""
        self.notify(f"Completed in {duration:.0f} ms" + summary)
        log.info("Run completed in %.0f ms", duration)

    def unlock(self):
        self.running = False
        self.toggle_run_state(False)
        if self.mode == 2:
            self.chat.field.setFocus()

    def toggle_run_state(self, running):
        for widget in (
            self.sidebar,
            self.stack,
            self.name_button.parentWidget(),
            self.tabs[0].parentWidget(),
        ):
            widget.setEnabled(not running)
        self.chat.set_busy(running)
        self.stop_button.setVisible(running)
        self.stop_button.setEnabled(running)

    def cancel_run(self):
        if self.running:
            self.worker.stop.set()
            self.stop_button.setEnabled(False)
            self.notify("Cancelling after the active network operation...")

    def closeEvent(self, event):
        if self.running:
            self.notify("Wait for the current request to finish.")
            event.ignore()
        else:
            self.session_timer.stop()
            self.refresh_timer.stop()
            self.write_session()
            log.info("Session closed")
            event.accept()
