"""NodeWay desktop application controller and library."""

from __future__ import annotations

import logging
import math
import time
from copy import deepcopy
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import QRectF, QSize, Qt, QTimer
from PyQt6.QtGui import QColor, QCursor, QImage, QKeySequence, QPainter, QShortcut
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
from .conversation import CHAT_SOURCES, send_branch, with_response
from .examples import EXAMPLES, open_example
from .gallery import Gallery
from .gallery_tab import GalleryTab
from .horde import ANONYMOUS, horde_key
from .images import copy_pixels, input_value, save_images
from .library import EXAMPLE_ROLE, FOLDER_ROLE, ID_ROLE, LibraryTree
from .manager import Manager
from .menus import CanvasMenus
from .model import (
    HORDE_MODELS,
    IMAGE_VIEWS,
    LLM_KINDS,
    SEPARATORS,
    SPLIT_SEPARATORS,
    ST_KINDS,
    TITLES,
    WorkflowError,
    blank,
    check_inputs,
    clean_tags,
    connect,
    entry,
    incoming,
    make_node,
    node_by_id,
    uid,
    validate,
)
from .radial import RadialMenu
from .remote import api_base
from .runs import MAX_OUTSTANDING, RunQueue, compatible
from .storage import Store, directory, read_json, save_json
from .tasks import TaskPanel
from .threads import ThreadPanel
from .visuals import ACCENT, COLORS, button, icon, label, pixmap

log = logging.getLogger(__name__)

HELP = f"""NodeWay {__version__}   ·   Desktop shortcuts

Open Examples in the Workflow Library for sixteen editable starters.
Right-click one to open directly in Lite. Simple Chat opens in Chat.
Text Input always saves your text. Use blank inputs for templates.
Drag a lower-right grip to resize, or a right or bottom edge to change
one dimension. Esc cancels a drag. Double-click the grip to reset.
Nudge the selected node — or a whole selection — with the arrow keys;
Shift slows the step to one unit and Ctrl widens it to fifty.
Right-click the canvas → Nodes for grouped radial menus. Use arrow
keys and Enter or 1–8 to choose. Center goes back; Esc closes.
Drag out from the center, hover over a submenu, use the mouse
wheel, or type the first letter to move between choices.
Ctrl-click headers, then right-click → Selection → Group nodes.
Drag a member to move the group. Selection → Ungroup releases it.
Double-click the canvas to add a Text Input. Use Ctrl+K to find any
node by name. Ctrl+Shift+F searches the text every node carries —
inputs, patterns, separators, prompts — and Enter centers a match.
Move a node by its header, drag empty space to pan,
and scroll to zoom. Ctrl+0 returns the zoom to exactly 100%. Double-click a
header to focus that node, F to fit.
Click or drag between compatible dots to connect.
Right-click a dot to disconnect it. An output can have several wires.

To compose text, connect a Text Input to a Text Display and press Run.
Dynamic prompts samples choices such as {{red|blue}} once per input.
Use __colors__ for a list in wildcards/colors.txt. Turn the option off
for literal text. Use Combine to join several inputs; click a row to
set its order, prefix and postfix. XML Parser can discover output tags.
Read Text loads a UTF-8 file into the workflow; the file is copied, not
linked. Save Text writes the wired text to a new exports/ file after a
successful run.

Replace Text swaps every occurrence of a search — literal or regex, with
optional case folding and per-line ^ and $ — and counts the substitutions
on its Replaced port. Extract Matches pulls each match out with a separator
and optional capture group; a group that skipped a match joins nothing.
Filter Lines keeps the lines that contain a match — or removes exactly
those with Remove — and counts what it kept on its Kept port. Filter By
List does the same against a second connected list: Shared lines keeps
what the list contains, Not in list drops exactly those. Text
Statistics measures words, distinct words, characters, lines, sentences,
paragraphs and reading time. Sort Lines reorders whole lines, can drop duplicates, can
compare digit runs as numbers, and can rank by line length, shortest or
longest first; Truncate Text keeps a prefix of whole words or exact
characters and marks a cut.
Normalize Text tidies spacing, line endings and blank lines. Change Case
re-letters as upper, lower, title or sentence case. Shuffle Lines reorders
lines at random, with a repeatable seed and an optional pick. Wrap Text
folds longer lines to a width, with optional paragraph reflow and
long-word breaking. Number Lines prefixes each line with a running,
alignable number. Word Frequency counts every word and ranks the most
common ones. Compare Texts reports what changed from A to B as a unified
diff. Fill Template assembles text from a pattern: write {{a}}, {{b}}, {{c}} and
{{d}} where a value belongs, and each placeholder is filled with the text of
the input with the same letter; unwired placeholders become empty, or stay
written when Keep is on. Slice Lines keeps a head, a tail, the rest after
a skip, or every Nth line, and counts the lines it kept on its Kept port.
Indent Lines adds or removes leading spaces on every line; blank lines keep
their place and a line with less indentation loses only what it has. Escape
Text rewrites the characters that break XML, JSON or a URL in one pass, so
nothing is escaped twice, and counts them on its Characters port; URL mode
can also decode every %XX escape back into its character. Hash Text digests
the text into a hexadecimal checksum — SHA-256, SHA-1 or MD5 — so matching
digests prove two texts are identical, and its Characters port reports what
was hashed.
Split Text cuts the connected text into lines wherever a separator appears
— comma, semicolon, new line, blank line, space or any custom text — the
inverse of Join Lines; Trim parts cleans the ends, empty parts are dropped
unless kept, and its Parts port counts the pieces.
Join Lines merges every line into one string with a separator, optionally
skipping blanks and trimming each line's ends. Dedupe Lines keeps the first
copy of each line and drops later repeats, optionally ignoring case.
Reverse Lines flips the line order, newest first for a log. Each counts on
its Parts, Kept, Removed or Lines port. Combine can skip rows that stayed
blank. Format JSON checks the connected JSON first — a broken document
stops the run at the line and column of the first mistake — then prints it
again pretty or compact, with optional A → Z key order; its Keys port
counts the top-level keys or items. JSON Extract reads one value out of that
JSON along a key path — object keys joined by dots, array positions as
numbers, like scenes.0.name — printing strings bare and arrays one item per
line on request, with a missing key either stopping the run or leaving the
text empty. Markdown to Text rewrites the Markdown of a model reply into
plain text — headings lose their hashes, bold, italic, strikethrough and
inline code lose their markers, links and images keep their words, quotes
lose the angle, list markers disappear on request, table rows keep their
cells, and fenced code passes through untouched; its Marks port counts
every rewritten construct, and empty text passes through with a zero
count. Repeat Text prints the connected text
again the chosen number of times, joined by the separator, for quick
batches of scene prompts. Pad Lines widens short lines to a width with one
fill character, from the end, the start or centered around the text, for
aligned lists and tables; blank and long lines pass through, and its Padded
port counts the widened lines. Interleave Lines weaves two connected texts
line by line — first line of Text, first line of With, and so on — then
follows with the rest when one side runs out; its Lines port counts the weave.
All twenty-nine run locally.

Read Wildcards Bank exports the whole wildcards folder — or one subfolder
bank chosen with the Bank selector — as one structured text, one ## FILE
section per wildcard, ready for an LLM review. Write Wildcards Bank parses
that text back and rewrites the bank after a successful run; ## DELETE
FILE and ## DELETE FOLDER markers remove obsolete items while Allow
deleting is on, and every path is checked before the first byte is written.

Image Input can limit the long edge, short edge or total megapixels.
Postprocessing → Adjust previews local edits, including a quarter-turn
rotation and horizontal or vertical flips. Run applies them to pixels.
Compare style needs two different images. Illustrate a card needs a PNG
with definitions and a portrait. Use a model supporting vision for both.
Size Pick supplies dimensions to all three Stable Horde models.
Wire up to five LoRA outputs to a model. Triggers follow the positive
prompt in socket order. Fetch samplers in Generation settings.
Display Image previews in memory. Save Image writes to images/ on Run.
Use the image menu to view full-screen, copy or save manually.
Ctrl+G opens Gallery. Ctrl+J toggles Tasks. Ctrl+1 through Ctrl+4
switch tabs. In Tasks, move a waiting run to the front with ↑ and
open its images with the Gallery button. Compare pins a reference.
Use Ctrl/Shift to save several previews. Unsaved images
are temporary; Save PNG keeps them in images/.
Two workflows can run at once. Load a recent task to recover its
inputs and results without replacing changes in the current document.
Use Ctrl+V to paste into an Image Input. Full-screen Copy preserves
the complete image. Generate with Write prompts and settings enabled
to embed metadata. Read Metadata and Remove Metadata take image wires.

Use a node’s menu to choose Available in Lite Mode. Chat can connect
a model on demand. For manual wiring use Chat History → LLM Request
→ Return Chat Response. Retry adds an alternative, not another turn.
Use Local text to wire Chat Input → Combine → Return Chat Response.
Reply path shows the real nodes used by Send. Choose one to edit it.
Context previews chat sources including your draft. History settings
changes the turn limit on the wired node, not the saved transcript.
The export button saves the whole conversation as Markdown in exports/,
one file per export, older files are kept.

The Wildcards tab (Ctrl+5) maps the wildcards folder — or one subfolder
bank — as editable nodes: composite wildcards that other wildcards
refer to sit in the left columns, inner leaves on the right, and wires
grow more opaque the more often a wildcard refers to its target. Edit
entries on a card; __links__ and {{random|spans}} are highlighted, broken
references wave in red. Save commits every edit through the same strict
checks as Write Wildcards Bank; folders left empty are removed too.
Right-click a card header for its radial menu, empty space for the bank
menu, and use the filter to dim everything that does not match.

Ctrl+Enter   Run workflow               Ctrl+S   Save
Ctrl+O         Import JSON                  Ctrl+N   New workflow
Ctrl+Z         Undo                               Ctrl+Y   Redo
Ctrl+D         Duplicate selection      Ctrl+K   Find a node
F                 Fit graph                         Esc       Cancel connection
Ctrl+0         Zoom to 100%                 Ctrl+Shift+E  Export the graph as PNG
Ctrl+5         Wildcards Manager

LLM Request can end with an assistant Prefill for supported models.
A local System prompt lives in Request settings; a wired System input
overrides it. Add up to five image inputs with +. Click After text to
reverse placement. A Request seed makes an otherwise random reply
reproducible; leave it blank for the default.
Stop sequences — up to four, one per line in Request settings — end the
reply before the matched text, which is never printed. Text Completion
sends a raw Prompt to /completions, with an optional Suffix for insertion.
Wires override typed Prefill and Suffix values.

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


def bar(name, height, padding=14):
    frame = QFrame()
    frame.setFixedHeight(height)
    frame.setObjectName(name)
    row = QHBoxLayout(frame)
    row.setContentsMargins(padding, 0, padding, 0)
    row.setSpacing(7)
    return frame, row


class Window(QMainWindow, CanvasMenus):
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
        self.queue = RunQueue(self)
        self.gallery = Gallery(self)
        self.queue.picture.connect(self.gallery.arrive)
        self.applied_run = 0
        self.close_pending = False
        self.library_wanted = True
        self.reveal_new = None
        self.wheel = RadialMenu(self)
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
        self.thread_panel = ThreadPanel(self.chat)
        self.sidebar.layout().addWidget(self.thread_panel, 5)
        self.gallery_tab = GalleryTab(self)
        self.stack.addWidget(self.gallery_tab)
        self.manager = Manager(self)
        self.stack.addWidget(self.manager)
        workspace.addWidget(self.stack, 1)
        self.tasks = TaskPanel(self)
        body.addWidget(self.tasks)
        self.footer()
        self.queue.changed.connect(self.update_queue)
        self.queue.progress.connect(self.notify)
        self.queue.settled.connect(self.finished_run)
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
            ("Ctrl+G", self.show_gallery),
            ("Ctrl+J", self.toggle_tasks),
            ("Ctrl+1", lambda: self.switch(0)),
            ("Ctrl+2", lambda: self.switch(1)),
            ("Ctrl+3", lambda: self.switch(2)),
            ("Ctrl+4", self.show_gallery),
            ("Ctrl+5", lambda: self.switch(4)),
            ("Ctrl+F", self.find),
            ("Ctrl+Shift+F", self.find_nodes),
            ("Ctrl+0", self.view.reset_zoom),
            ("Ctrl+Shift+E", self.export_graph_image),
            ("Ctrl+Shift+N", self.list.new_folder),
            ("Alt+Left", self.list.travel),
            ("Alt+Right", lambda: self.list.travel(True)),
            ("F5", self.f5),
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
            [
                ("Editor", "graph"),
                ("Lite", "lite"),
                ("Chat", "chat"),
                ("Gallery", "gallery"),
                ("Wildcards", "wildmap"),
            ]
        ):
            b = button(name, symbol, lambda k=i: self.switch(k), flat=True)
            b.setObjectName("tab")
            b.setToolTip(f"{name} (Ctrl+{i + 1})")
            b.setFixedHeight(58)
            b.setCheckable(True)
            b.setChecked(i == 0)
            self.tabs.append(b)
            row.addWidget(b)
        row.addStretch()
        self.tools = {}
        for name, symbol, call, tip in (
            ("Tasks", "tasks", self.toggle_tasks, "Queue and task history (Ctrl+J)"),
            ("API settings", "tune", self.settings, "API settings"),
            ("Help", "help", self.help, "Desktop shortcuts (F1)"),
        ):
            control = button(name, symbol, call, tip=tip, flat=name != "API settings")
            control.setCheckable(name == "Tasks")
            row.addWidget(control)
            self.tools[name] = control
        self.root.addWidget(top)

    @property
    def running(self):
        return bool(self.queue.active)

    @property
    def chat_busy(self):
        return self.queue.chat_busy(self.doc["id"], self.chat.thread_id)

    def show_gallery(self):
        self.switch(3)

    def show_manager(self, bank=""):
        """Open the Wildcards tab on one bank, e.g. from a bank node card."""
        self.switch(4)
        self.manager.select_bank(bank or "")

    def f5(self):
        if self.mode == 3:
            self.gallery_tab.refresh()
        elif self.mode == 4:
            self.manager.reload()
        else:
            self.list.reload()

    def toggle_tasks(self):
        self.show_tasks(self.tasks.isHidden())

    def show_tasks(self, visible=True):
        self.tasks.setVisible(visible)
        self.tools["Tasks"].setChecked(visible)
        self.arrange_chrome()
        if self.mode == 0 and self.compact:
            QTimer.singleShot(0, self.view.fit)

    def set_library(self, visible):
        self.library_wanted = visible
        if visible and self.width() < 1130 and not self.tasks.isHidden():
            self.show_tasks(False)
        self.arrange_chrome()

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
        col.addWidget(self.list, 5)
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
        palette.setStyleSheet("QWidget#paletteWrap {background:#1d1e27;}")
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
        col.addWidget(scroller, 4)
        self.palette_controls = (divider, palette_title, self.node_search, scroller)
        return sidebar

    def filter_nodes(self, text):
        term = text.strip().casefold()
        aliases = {
            "text": "input write literal template",
            "read_text": "load file open import utf txt md csv source document",
            "save_text": "export write file txt output report disk",
            "llm": "chat completion prefill vision",
            "text_completion": "llm prompt",
            "replace": "find swap search regex substitute clean",
            "extract": "collect pull filter regex matches grep",
            "filter": "keep remove lines contain match search exclude grep sieve screen blocklist allowlist",
            "listfilter": "shared except list blocklist allowlist keep remove membership compare lines against intersect",
            "split": "cut break separate comma semicolon csv list lines parts divide chunks tokenize explode",
            "stats": "word count characters words lines sentences paragraphs reading time statistics",
            "sort": "alphabetical order az za unique dedupe duplicate lines arrange natural numbers shortest longest length size",
            "truncate": "shorten cut limit words characters prefix ellipsis budget clamp",
            "normalize": "whitespace cleanup tidy spaces tabs blank lines crlf lf endings trim strip paragraphs",
            "case": "uppercase lowercase title sentence capitalization caps letters letter",
            "shuffle": "random randomize reorder lines pick sample seed dice draw lottery",
            "wrap": "fold wrap width reflow paragraph columns hard lines break words narrow",
            "number": "index line numbers prefix enumerate label pad align rows",
            "wordfreq": "word frequency count ranking occurrences common top most histogram letters",
            "diff": "compare texts changes unified differences versions draft contrast diff",
            "template": "fill template pattern placeholder slots merge assemble form fill prompt builder",
            "slice": "head tail first last top bottom skip stride every nth take sample subset lines",
            "indent": "indentation spaces inset margin nesting block quote code shift outdent dedent lines",
            "escape": "xml entities json encode markup sanitize characters amp lt gt quotes string url percent encode decode link query escape",
            "jsonfmt": "json format pretty minify validate check indent sort keys parse object api reply linter",
            "jsonget": "json extract get value key path parse pick query api reply nested object array index pull select read field",
            "mdtext": "markdown md plain formatting strip bold italic links headings code fence clean llm reply unformat rubout html emphasis",
            "repeat": "duplicate multiply copies batch loop again times clone tile variations same text again",
            "pad": "align columns width fill characters table padding right left justify lines space dash center middle",
            "interleave": "weave merge zip alternate two texts blend zigzag braid pair combine drafts lists weave together merge rows",
            "hash": "checksum digest sha sha256 sha1 md5 fingerprint verify identical signature compare marker hash",
            "join": "merge combine single line comma tags separator glue flatten flow one row list",
            "dedupe": "unique duplicates remove repeats distinct deduplicate doubles copy lines",
            "reverse": "flip order backwards last first bottom top invert mirror newest lines",
            "lora": "stable horde adapter",
            "anima": "stable horde image request",
            "krea": "stable horde image request",
            "moss": "stable horde image request moss-image-sft moss sft",
            "read_metadata": "png info prompt automatic1111 comfyui exif",
            "strip_metadata": "clear clean strip purge exif",
            "postprocessing": "adjust color brightness contrast hue saturation vibrance shadows highlights bloom hdr post processing image filter",
            "combine": "join merge append glue chain parts rows prefix postfix",
            "xml": "parse tags extract markup fragments scene prompt",
            "display": "show result output view read copy",
            "image": "picture photo reference png jpeg paste resize upload",
            "display_image": "preview picture show result",
            "save_image": "write png export picture disk keep",
            "read_st_card": "sillytavern character png card import",
            "write_st_card": "sillytavern character png card export",
            "size": "dimensions width height pixels resolution pick",
            "chat_input": "latest user message send prompt",
            "history": "conversation turns transcript context window",
            "return": "assistant reply send chat response",
            "wildcards_read": "wildcards bank dump export folder hierarchy structured text review llm manager",
            "wildcards_write": "wildcards bank rewrite update save folder apply deletions import manager",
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
        self.switch(0)
        self.set_library(True)
        self.node_search.setFocus()
        self.node_search.selectAll()

    def find(self):
        if self.mode == 3:
            self.gallery_tab.find()
            return
        if self.mode == 2:
            self.chat.find()
            return
        if self.mode == 4:
            self.manager.focus_search()
            return
        self.set_library(True)
        self.search.setFocus()
        self.search.selectAll()

    def find_nodes(self):
        """Search every node's content and center the chosen match."""
        if self.mode != 0:
            self.switch(0)
        key = dialogs.search_nodes(self, self.doc)
        if key:
            self.view.focus_node(key)

    def toolbar(self):
        panel, row = bar("strip", 57)
        self.strip = panel
        row.addWidget(
            button(
                symbol="panel",
                callback=lambda: self.set_library(self.sidebar.isHidden()),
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
        self.add_button.setToolTip("Add Node · open node groups")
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
        self.zoom_label.setToolTip("Ctrl+0 returns to 100%")
        row.addWidget(self.zoom_controls)
        self.search_button = button(
            "Search",
            "search",
            self.find_nodes,
            "Search node contents (Ctrl+Shift+F)",
            flat=True,
        )
        row.addWidget(self.search_button)
        self.graph_button = button(
            "Graph image",
            "export",
            self.export_graph_image,
            "Export the whole graph as a PNG in exports/ (Ctrl+Shift+E)",
            flat=True,
        )
        row.addWidget(self.graph_button)
        row.addWidget(button("Logs", "log", self.show_logs, flat=True))
        self.root.addWidget(panel)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "tasks"):
            self.arrange_chrome()

    def arrange_chrome(self):
        visible = not self.tasks.isHidden()
        side = self.library_wanted and (not visible or self.width() >= 1130)
        self.sidebar.setVisible(side)
        self.tasks.setFixedWidth(294 if self.width() < 1000 else 338)
        compact = self.width() < (1450 if visible else 1110) or self.height() < 690
        if self.compact != compact:
            self.compact = compact
            self.top.setFixedHeight(45 if compact else 59)
            self.brand.setMinimumWidth(110 if compact else 180)
            self.top.layout().setSpacing(3 if compact else 7)
            m = 10 if compact else 20
            self.top.layout().setContentsMargins(m, 0, m, 0)
            for name, control in self.tools.items():
                control.setText("" if compact else "  " + name)
                control.setStyleSheet("padding:6px;" if compact else "")
            self.update_queue()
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
            self.list.setStyleSheet(
                "QTreeWidget#library::item { padding:2px 3px; }" if compact else ""
            )
            self.add_button.setText("" if compact else "  Add Node")
            self.add_button.setFixedWidth(36 if compact else 119)
            self.run_button.setStyleSheet("padding:6px 13px;" if compact else "")
            self.name_button.setMaximumWidth(126 if compact else 265)
        available = (
            self.width()
            - (self.sidebar.width() if side else 0)
            - (self.tasks.width() if visible else 0)
        )
        for b in (self.back_btn, self.next_btn):
            b.setVisible(available >= 540)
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
        if mode == 4:
            self.manager.open()
        self.stack.setCurrentIndex(mode)
        self.thread_panel.setVisible(mode == 2)
        for widget in self.palette_controls:
            widget.setVisible(mode == 0)
        self.add_button.setVisible(mode == 0)
        self.zoom_controls.setVisible(mode == 0)
        self.graph_button.setVisible(mode == 0)
        self.run_button.setVisible(mode in (0, 1))
        self.undo_btn.setVisible(mode in (0, 1))
        self.redo_btn.setVisible(mode in (0, 1))
        if mode == 2:
            self.chat.field.setFocus()
        elif mode == 3:
            self.gallery_tab.grid.setFocus()
        elif mode == 4:
            self.manager.map.setFocus()
        elif mode == 0:
            self.view.setFocus()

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
        self.name_button.setText("  " + short.replace("&", "&&") + (" *" if self.dirty else ""))
        self.name_button.setToolTip(title + "  ·  Workflow options")
        self.setWindowTitle(title + " — NodeWay")
        self.undo_btn.setEnabled(bool(self.undo_stack))
        self.redo_btn.setEnabled(bool(self.redo_stack))
        self.counts.setText(
            f"{len(self.doc['nodes'])} nodes   ·   {len(self.doc['links'])} connections"
        )

    def redraw(self):
        if self.view.moving or self.view.resizing or QApplication.activePopupWidget():
            self.refresh_timer.start(50)
            return
        if self.mode == 1:
            self.lite.rebuild()
            return
        self.view.rebuild()
        if self.fit_on_redraw:
            self.view.fit()
            self.fit_on_redraw = False
        elif self.reveal_new in self.view.cards:
            self.view.ensureVisible(self.view.cards[self.reveal_new], 16, 16)
        self.reveal_new = None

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
        if self.mode in (2, 3):
            return
        src, dst = (
            (self.redo_stack, self.undo_stack) if reverse else (self.undo_stack, self.redo_stack)
        )
        if src:
            dst.append(self.doc)
            self.doc = src.pop()
            previous = {node["id"]: node for node in dst[-1]["nodes"]}
            for node in self.doc["nodes"]:
                if node["kind"] != "postprocessing":
                    continue
                key = node["id"]
                old = previous.get(key, {})
                if old.get("adjustments") != node.get("adjustments") or (
                    incoming(dst[-1], node, "image") != incoming(self.doc, node, "image")
                ):
                    self.results.pop(key, None)
                    self.clear_previews(key)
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
        if {
            "image",
            "stFields",
            "adjustments",
            "rotate",
            "flipH",
            "flipV",
            "resize",
            "resizePixels",
            "resizeMP",
            "resizeMode",
        }.intersection(values):
            self.results.pop(key, None)
            self.clear_previews(key)
        self.apply(doc, redraw, group)

    def clear_previews(self, key):
        # Do not leave an old downstream image available for copy/save after
        # changing the input to a chain of image-processing nodes.
        todo, seen = [key], {key}
        while todo:
            source = todo.pop()
            for link in self.doc["links"]:
                target = link["to"]
                if link["from"] == source and link["port"] == "image" and target not in seen:
                    self.results.pop(target, None)
                    seen.add(target)
                    todo.append(target)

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
        self.applied_run = 0
        self.chat.load()
        self.results = {}
        self.last_change = (None, 0)
        self.undo_stack.clear()
        self.redo_stack.clear()
        self.view.select(None)
        self.node_search.clear()
        self.refresh_library()
        self.switch(0)
        self.redraw()
        self.view.fit()
        self.update_chrome()
        self.notify("Ready")
        self.session_timer.start(250)

    def open_template(self, key, lite=False):
        try:
            doc = open_example(key)
        except (OSError, ValueError, RecursionError):
            log.exception("Cannot open bundled example")
            self.notify("Could not load example. Check examples/ and Logs.", True)
            return
        if not self.can_leave():
            self.refresh_library()
            return
        self.search.clear()
        self.open_doc(doc)
        if lite:
            self.switch(1)
            self.lite.verticalScrollBar().setValue(0)
        elif key == "simple-chat":
            self.switch(2)
        self.notify(EXAMPLES[key][2])

    def select_library(self, item):
        template = item.data(0, EXAMPLE_ROLE)
        if template:
            if template == "examples":
                item.setExpanded(not item.isExpanded())
            else:
                self.open_template(template)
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
        if not self.can_leave():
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

    def export_graph_image(self):
        """Render the whole graph into one PNG in exports/, like the other exports."""
        if not self.view.cards:
            self.notify("Nothing to export yet. Add a node first.", True)
            return
        rect = self.view.scene().itemsBoundingRect().adjusted(-46, -46, 46, 46)
        width, height = rect.width(), rect.height()
        # Two times the scene resolution keeps card text crisp; the caps keep
        # even a sprawling graph inside one allocatable image.
        scale = min(2.0, 8192 / width, 8192 / height, math.sqrt(33_000_000 / (width * height)))
        image = QImage(
            round(width * scale),
            round(height * scale),
            QImage.Format.Format_ARGB32,
        )
        if image.isNull():
            self.notify("The graph is too large to export as one image.", True)
            return
        image.fill(QColor("#14151d"))
        painter = QPainter(image)
        painter.setRenderHints(
            QPainter.RenderHint.Antialiasing
            | QPainter.RenderHint.TextAntialiasing
            | QPainter.RenderHint.SmoothPixmapTransform
        )
        # Rendering through the view, not the scene, keeps the grid dots and
        # the group frames that the view paints behind the cards.
        self.view.render(painter, QRectF(image.rect()), rect.toRect())
        painter.end()
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        try:
            folder = directory(self.store.root, "exports")
            path = folder / f"Graph-{stamp}-{uid()[:6]}.png"
            if not image.save(str(path), "PNG"):
                raise OSError(path.name)
        except OSError:
            self.notify("Cannot write to exports/. Check permissions and free space.", True)
            return
        self.notify("Graph image saved to exports/" + path.name)

    def add_picture(self, value):
        self.switch(0)
        previous = len(self.doc["nodes"])
        self.add_node("image", picture=value)
        return previous < len(self.doc["nodes"])

    def add_node(self, kind, position=None, *, picture=None, text=None):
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
        if picture:
            node["image"] = picture
        if text is not None:
            node["text"] = text
        number = 2
        while any(n["label"] == node["label"] for n in self.doc["nodes"]):
            node["label"] = f"{TITLES[kind]} {number}"
            number += 1
        self.view.selected = node["id"]
        self.reveal_new = node["id"]
        self.apply({**self.doc, "nodes": self.doc["nodes"] + [node]})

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
        other.pop("group", None)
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
                self.clear_previews(b)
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
                self.clear_previews(key)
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
        node = node_by_id(self.doc, key)
        table = SPLIT_SEPARATORS if node and node["kind"] == "split" else SEPARATORS
        value = table.get(choice)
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
            "Comma-separated labels. Removing a tag removes its links. Prompt checks require one unique, positive value per label.",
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

    def text_options(self, key):
        """Settings dialog for the offline text tools. The canvas fields stay inline."""
        node = node_by_id(self.doc, key)
        if not node:
            return
        for kind, editor in (
            ("replace", dialogs.replace_settings),
            ("extract", dialogs.extract_settings),
            ("sort", dialogs.sort_settings),
            ("truncate", dialogs.truncate_settings),
            ("normalize", dialogs.normalize_settings),
            ("case", dialogs.case_settings),
            ("shuffle", dialogs.shuffle_settings),
            ("wrap", dialogs.wrap_settings),
            ("number", dialogs.number_settings),
            ("wordfreq", dialogs.wordfreq_settings),
            ("diff", dialogs.diff_settings),
            ("template", dialogs.template_settings),
            ("slice", dialogs.slice_settings),
            ("indent", dialogs.indent_settings),
            ("escape", dialogs.escape_settings),
            ("jsonfmt", dialogs.jsonfmt_settings),
            ("jsonget", dialogs.jsonget_settings),
            ("mdtext", dialogs.mdtext_settings),
            ("repeat", dialogs.repeat_settings),
            ("pad", dialogs.pad_settings),
            ("interleave", dialogs.interleave_settings),
            ("hash", dialogs.hash_settings),
            ("join", dialogs.join_settings),
            ("dedupe", dialogs.dedupe_settings),
            ("reverse", dialogs.reverse_settings),
            ("split", dialogs.split_settings),
            ("filter", dialogs.filter_settings),
            ("listfilter", dialogs.listfilter_settings),
        ):
            if node["kind"] == kind:
                values = editor(self, node)
                break
        else:
            return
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

    def load_text(self, key):
        """Embed a UTF-8 text file into a Read Text node."""
        try:
            text = dialogs.text_data(self)
            if text:
                self.patch(key, {"text": text})
        except WorkflowError as exc:
            self.notify(str(exc), True)

    def inspect_metadata(self, result):
        text = "\n\n".join(
            f"{title}:\n{result.get(port) or '(none)'}"
            for port, title in (
                ("prompt", "Prompt"),
                ("negative", "Negative Prompt"),
                ("metadata", "Metadata"),
            )
        )
        dialogs.show_text(self, "Image metadata", text)

    def image_value(self, key, original=False):
        node = node_by_id(self.doc, key)
        if not node:
            return ""
        if node["kind"] in ST_KINDS:
            return portrait(self, node)
        if node["kind"] == "image":
            return node.get("image", "") if original else input_value(node)
        return self.results.get(key, {}).get("image", node.get("image", ""))

    def preview_image(self, key):
        try:
            data = self.image_value(key, original=True)
            if not data:
                raise WorkflowError("There is no readable preview yet.")
            dialogs.fullscreen(self, data)
        except WorkflowError as exc:
            self.notify(str(exc), True)

    def copy_image(self, key, original=False):
        try:
            copy_pixels(QApplication.clipboard(), self.image_value(key, original))
            self.notify("Full image copied")
        except WorkflowError as exc:
            self.notify(str(exc), True)

    def save_image(self, key):
        try:
            value = self.image_value(key)
            saved = save_images(self.store.root, {key: value})
            self.gallery.saved(value, saved[key])
            self.notify("Saved to images/" + saved[key])
        except WorkflowError as exc:
            self.notify(str(exc), True)
        except OSError:
            self.notify("Could not save the image. Check images/ permissions.", True)

    def image_actions(self, key):
        menu = QMenu(self)
        full = menu.addAction("Full screen")
        node = node_by_id(self.doc, key)
        resized = node["kind"] == "image" and node.get("resize")
        copy = menu.addAction("Copy original image" if resized else "Copy image")
        small = menu.addAction("Copy resized output") if resized else None
        save = menu.addAction("Save output to ./images")
        output = node["kind"] in (*IMAGE_VIEWS, *HORDE_MODELS) or (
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
            self.copy_image(key, original=True)
        elif small and selection == small:
            self.copy_image(key)
        elif selection == save:
            self.save_image(key)
        elif selection == remove:
            if output:
                self.results.pop(key, None)
                if node["kind"] in HORDE_MODELS and node.get("image"):
                    self.patch(key, {"image": None})
                self.refresh_timer.start(0)
            elif reader:
                self.patch(key, {"image": None, "stFields": {}, "stVersion": None})
            else:
                self.patch(key, {"image": None})

    def run(self, chat_only=False, retry=None, user_message=None):
        if self.mode == 3:
            return
        if self.mode == 2 and not chat_only:
            self.chat.send()
            return
        if not self.doc["nodes"]:
            self.notify("Add a node before running.")
            return
        if len(self.queue.active) >= MAX_OUTSTANDING:
            self.notify("Queue full. Check Tasks (Ctrl+J).", True)
            return
        if self.chat_busy and any(n["kind"] == "return" for n in self.doc["nodes"]):
            self.notify("A reply is in progress for this conversation.")
            return
        if self.chat.read_error and any(
            n["kind"] in (*CHAT_SOURCES, "return") for n in self.doc["nodes"]
        ):
            self.notify("Cannot read this workflow's chat. Check chats/ before running.", True)
            return
        if chat_only:
            try:
                branch = send_branch(self.doc)
            except WorkflowError as exc:
                self.notify(str(exc), True)
                return
        else:
            branch = self.doc["nodes"]
        try:
            check_inputs(branch)
        except WorkflowError as exc:
            self.notify(str(exc), True)
            return
        if any(n["kind"] in LLM_KINDS and not n["model"].strip() for n in branch):
            self.notify("Choose a model in Request settings before running.", True)
            return
        try:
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
            texts = sum(n["kind"] in LLM_KINDS for n in branch)
            images = sum(n["kind"] in HORDE_MODELS for n in branch)
            text += f"\nModel calls: {texts}   ·   Image requests: {images}"
            candidates = max(n.get("bestOf", 1) for n in branch)
            if candidates > 1:
                text += f"\nBest of can bill up to {candidates} candidates per text completion."
            if any(n["kind"] == "history" for n in branch):
                text += "\nThis includes the active chat history."
            elif any(n["kind"] == "chat_input" for n in branch):
                text += "\nThis includes the latest user text from Chat."
            if any(
                n["kind"] in HORDE_MODELS
                and (n.get("shared") or horde_key(self.credentials, n) == ANONYMOUS)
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
        try:
            job = self.queue.submit(
                self.doc, self.credentials, self.chat.turns, self.chat.thread_id, chat_only, retry
            )
            self.notify(f"#{job.number}  {job.state}")
        except WorkflowError as exc:
            self.notify(str(exc), True)

    def update_queue(self):
        count = len(self.queue.active)
        self.stop_button.setVisible(bool(count))
        self.stop_button.setEnabled(any(j.state != "Cancelling" for j in self.queue.active))
        self.stop_button.setText("  Cancel run" if count < 2 else f"  Manage {count} tasks")
        self.stop_button.setIcon(icon("close" if count < 2 else "tasks"))
        self.counts.setVisible(not (self.compact and count))
        self.tools["Tasks"].setText(
            ("" if self.compact else "  Tasks") + (f"  {count}" if count else "")
        )
        self.chat.set_busy(self.chat_busy)
        self.thread_panel.refresh()
        if self.close_pending and not count:
            QTimer.singleShot(0, self.close)

    def _commit_reply(self, job):
        node = next(n for n in job.output["nodes"] if n["kind"] == "return")
        value = job.values[node["id"]]["text"]
        key = job.snapshot["id"]
        try:
            saved = self.store.conversations(key)["threads"].get(job.thread_id)
            if not saved or saved["turns"] != job.turns:
                raise WorkflowError("Conversation changed while the task was running.")
            if self.doc["id"] == key and self.chat.thread_id == job.thread_id:
                if not self.chat.receive(value, job.retry):
                    raise WorkflowError("Could not save this reply.")
            else:
                turns = with_response(job.turns, value, job.retry)
                self.store.save_chat(key, turns, job.thread_id)
                if key == self.doc["id"]:
                    self.chat.threads[job.thread_id] = (saved["name"], len(turns))
        except (OSError, ValueError, RecursionError):
            log.exception("Cannot attach task response to its original chat")
            job.note = "Reply not saved. Open Tasks for the result."
            dialogs.show_text(self, "Unsaved chat response", value)

    def finished_run(self, job, rendered):
        self.gallery.record(rendered, job.values, job.number)
        if job.writes_chat:
            self.chat.set_problem(
                (job.snapshot["id"], job.thread_id),
                "" if job.state == "Completed" else job.note + " · Retry in Chat.",
            )
        if job.state != "Completed":
            self.notify(job.note, job.state == "Failed")
            return
        same_chat = job.thread_id == self.chat.thread_id or not any(
            n["kind"] in CHAT_SOURCES for n in job.snapshot["nodes"]
        )
        if same_chat and job.number >= self.applied_run and compatible(self.doc, job.snapshot):
            self.applied_run = job.number
            self.results = (
                {**self.results, **job.values} if job.mode == "Chat" else job.values.copy()
            )
            # Only merge fields written by evaluation; never revert a drag, label or Lite edit.
            nodes = []
            for current, output in zip(self.doc["nodes"], job.output["nodes"]):
                key = {"display": "text", "xml": "tags"}.get(current["kind"])
                if key and current["id"] in job.values:
                    current = {**current, key: output[key]}
                nodes.append(current)
            approved = self.chat.approved
            self.apply({**self.doc, "nodes": nodes})
            self.chat.approved = approved
            self.refresh_timer.start(0)
        else:
            job.note += " / Older snapshot. See Tasks."
        if job.writes_chat:
            self._commit_reply(job)
        self.notify(job.note)

    def restore_run(self, job, run=False):
        if not job.snapshot or not self.can_leave():
            return False
        doc = job.output or job.snapshot
        self.open_doc({**doc, "id": uid(), "name": doc["name"][:68] + " (copy)"})
        self.results = job.values.copy()
        self.redraw()
        if run:
            self.run()
        else:
            self.notify("Opened run snapshot as a new workflow")
        return True

    def cancel_run(self):
        if len(self.queue.active) == 1:
            job = self.queue.active[0]
            self.queue.cancel(job)
            self.notify(job.note)
        elif self.running:
            self.show_tasks()

    def closeEvent(self, event):
        if self.running:
            event.ignore()
            if (
                not self.close_pending
                and QMessageBox.question(
                    self,
                    "Tasks in progress",
                    "Cancel all tasks and close after active network operations finish?",
                )
                == QMessageBox.StandardButton.Yes
            ):
                self.close_pending = True
                self.base.setEnabled(False)
                self.queue.cancel_all()
                self.notify("Closing after cancellation...")
        else:
            self.wheel.close()
            self.gallery_tab.pool.clear()
            self.gallery_tab.pool.waitForDone()
            self.session_timer.stop()
            self.refresh_timer.stop()
            self.write_session()
            log.info("Session closed")
            event.accept()
