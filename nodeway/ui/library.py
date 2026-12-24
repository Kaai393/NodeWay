"""Library and conversation rail. A file's stable workflow ID owns its chat collection."""

from __future__ import annotations

import shutil

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QFrame,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QSplitter,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
)

from .. import EXAMPLES
from ..graph import new_graph, uid
from ..store import component, dated, dump, safe
from .icons import icon
from .theme import GOLD, Tone, font
from .widgets import (
    Sheet,
    ask,
    box,
    btn,
    clip,
    combo,
    confirm,
    explain,
    glyph,
    lbl,
    popup,
    put,
    row,
    search,
)

TREES = {'workflows': 'Workflows', 'presets': 'Presets', 'examples': 'Examples'}
PRIORITY = [
    'chat-with-a-character',
    'simple-chat',
    'local-chat',
    'prompt-builder',
    'illustrate-a-card',
    'anima-variations',
    'image-to-krea',
    'color-studio',
    'wildcards-gardener',
]


def illustration(key):
    if key in PRIORITY[:3]:
        return ('cards' if key == 'chat-with-a-character' else 'chat', Tone.bright)
    if key in (
        'anima-variations',
        'image-to-krea',
        'style-and-content',
        'illustrate-a-card',
        'compare-style',
        'color-studio',
    ):
        return 'image', '#c59aff'
    if key in ('prompt-builder', 'random-prompt', 'wildcards-gardener'):
        return 'tree', '#68dab2'
    return 'editor', '#b1b8c1'


class LibraryTree(QTreeWidget):
    def __init__(self, rail):
        super().__init__()
        self.rail = rail
        self.setHeaderHidden(True)
        self.setIndentation(14)
        self.setAnimated(Tone.motion)
        self.setUniformRowHeights(True)
        self.setIconSize(QSize(16, 16))
        self.setExpandsOnDoubleClick(False)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setTextElideMode(Qt.ElideRight)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(rail.tree_menu)
        self.itemClicked.connect(rail.clicked)
        self.setDragDropMode(QAbstractItemView.InternalMove)
        self.setDefaultDropAction(Qt.MoveAction)
        explain(
            self,
            'Choose an example to open a new copy. Drag your saved workflows to folders or right-click them for more options.',
        )

    def dropEvent(self, event):
        target = self.itemAt(event.position().toPoint())
        source = self.currentItem()
        event.ignore()
        if not source or not target:
            return
        a = source.data(0, Qt.UserRole)
        b = target.data(0, Qt.UserRole)
        if not a or not b or a[0] == 'examples' or a[0] != b[0] or not a[2] or b[2]:
            return
        self.rail.move(a[1], b[1])

    def keyPressEvent(self, event):
        item = self.currentItem()
        if item and event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.rail.clicked(item, 0)
        elif item and event.key() == Qt.Key_F2:
            self.rail.rename(item.data(0, Qt.UserRole))
        else:
            super().keyPressEvent(event)

    def explain_at(self, globalpos):
        item = self.itemAt(self.viewport().mapFromGlobal(globalpos))
        if not item:
            return self.whatsThis()
        tree, path, key = item.data(0, Qt.UserRole)
        if not key:
            return 'Click this folder to show or hide the ' + TREES[tree].lower() + ' inside.'
        return (
            item.text(0)
            + ' • '
            + (
                'This opens a fresh, editable copy. Nothing is sent or charged when you open it.'
                if tree != 'workflows'
                else 'Open this saved workflow and its own conversations.'
            )
        )


class Library(QFrame):
    def __init__(self, win):
        super().__init__()
        self.setObjectName('side')
        self.win = win
        self.setMinimumWidth(221)
        self.setMaximumWidth(425)
        self.setObjectName('side')
        self.file_map = {}
        self.by_path = {}
        self.visits = []
        self.position = -1
        layout = QVBoxLayout(self)
        layout.setSpacing(0)
        layout.setContentsMargins(0, 0, 0, 0)
        self.split = QSplitter(Qt.Vertical)
        self.split.setHandleWidth(3)
        self.split.setChildrenCollapsible(False)
        pane, area = box()
        title = row(
            glyph('library', GOLD, 18),
            lbl('Library', 'bold'),
            None,
            btn('', 'plus', self.new, 'New blank workflow • Ctrl+N'),
            btn('', 'open', self.import_file, 'Import a workflow JSON as a new copy • Ctrl+O'),
            btn('', 'save', self.save, 'Save workflow • Ctrl+S'),
            btn('', 'more', self.menu, 'Workflow menu'),
            name='bar',
            pad=(13, 10, 8, 10),
            gap=3,
        )
        self.find = search('Search library', self.filter)
        self.find.returnPressed.connect(self.open_first)
        self.tree = LibraryTree(self)
        put(area, title, row(self.find, pad=(10, 11, 10, 7)), (row((self.tree, 1), pad=(5, 1, 5, 6)), 1))
        self.lower, low = box()
        self.conversations = QListWidget()
        self.conversations.setIconSize(QSize(16, 16))
        self.conversations.itemClicked.connect(lambda item: self.win.chat.switch(item.data(Qt.UserRole)))
        self.conversations.setContextMenuPolicy(Qt.CustomContextMenu)
        self.conversations.customContextMenuRequested.connect(self.thread_menu)
        self.thread_search = search('Filter conversations', self.fill_threads)
        self.thread_search.setVisible(False)
        put(
            low,
            row(
                glyph('chat', Tone.bright, 18),
                lbl('Conversations', 'bold'),
                None,
                btn('', 'search', self.show_filter, 'Filter conversation titles'),
                btn('', 'plus', lambda: win.chat.new_thread(), 'Start another thread in this workflow'),
                name='bar',
                pad=(13, 8, 9, 8),
                gap=5,
            ),
            self.thread_search,
            (row((self.conversations, 1), pad=(7, 8, 7, 8)), 1),
        )
        self.split.addWidget(pane)
        self.split.addWidget(self.lower)
        self.split.setSizes([525, 235])
        put(layout, self.split)
        explain(
            self.conversations,
            'Each thread has its own messages, alternatives and draft. Right-click to rename or export one.',
        )
        self.reload()

    def reload(self):
        opened = {p for p, i in self.by_path.items() if i.isExpanded()}
        self.tree.clear()
        self.by_path = {}
        self.file_map = {}
        self.tree.setAnimated(Tone.motion)
        for tree, name in TREES.items():
            base = EXAMPLES if tree == 'examples' else self.win.ws.home / tree
            root = QTreeWidgetItem(self.tree, [name])
            root.setData(0, Qt.UserRole, (tree, base, ''))
            root.setFont(0, font(Tone.size, True))
            symbol, colour = {
                'workflows': ('folder', GOLD),
                'presets': ('layers', '#bf9cff'),
                'examples': ('star', Tone.bright),
            }[tree]
            root.setIcon(0, icon(symbol, colour, 16))
            root.setExpanded(tree == 'examples' or base in opened)
            self.by_path[base] = root
            self.folders(tree, base, root, opened)
            files = sorted(
                self.win.ws.files(tree),
                key=lambda t: (PRIORITY.index(t[2]) if t[2] in PRIORITY else 99, t[1].casefold()),
            )
            for path, label, key in files:
                if path.parent not in self.by_path:
                    continue
                leaf = QTreeWidgetItem(self.by_path[path.parent], [label])
                leaf.setData(0, Qt.UserRole, (tree, path, key or '!'))
                leaf.setIcon(0, icon(*illustration(key), 16))
                leaf.setToolTip(0, f'{name} / {label}')
                self.by_path[path] = leaf
                if key and tree == 'workflows':
                    self.file_map[key] = path
        self.filter(self.find.text())
        self.mark()

    def folders(self, tree, base, root, opened, depth=0):
        if depth >= 12 or tree == 'examples' or not base.exists():
            return
        for p in sorted(base.iterdir()):
            if p.is_symlink() or not p.is_dir() or p.name.startswith('.'):
                continue
            item = QTreeWidgetItem(root, [p.name])
            item.setIcon(0, icon('folder', GOLD, 16))
            item.setData(0, Qt.UserRole, (tree, p, ''))
            item.setExpanded(p in opened)
            self.by_path[p] = item
            self.folders(tree, p, item, opened, depth + 1)

    def mark(self):
        self.tree.clearSelection()
        path = self.file_map.get(self.win.doc['id']) or self.win.source_path
        if path and path in self.by_path:
            item = self.by_path[path]
            self.tree.setCurrentItem(item)
            p = item.parent()
            while p:
                p.setExpanded(True)
                p = p.parent()
            self.tree.scrollToItem(item)

    def filter(self, q=''):
        q = q.strip().casefold()
        for path, item in self.by_path.items():
            tree, _, key = item.data(0, Qt.UserRole)
            if not key:
                continue
            match = q in (item.text(0) + ' ' + path.parent.name + ' ' + TREES[tree]).casefold()
            item.setHidden(not match)
            if q and match:
                parent = item.parent()
                while parent:
                    parent.setExpanded(True)
                    parent = parent.parent()

    def open_first(self):
        for item in self.by_path.values():
            if item.data(0, Qt.UserRole)[2] and not item.isHidden():
                self.clicked(item, 0)
                return

    def clicked(self, item, _):
        tree, path, key = item.data(0, Qt.UserRole)
        if not key:
            item.setExpanded(not item.isExpanded())
            return
        if path == (self.file_map.get(self.win.doc['id']) or self.win.source_path):
            return
        self.open_path(path, tree)

    def open_path(self, path, tree, tab=None, visit=True):
        try:
            doc = self.win.ws.open(path, tree != 'workflows')
            if tab is None:
                tab = 0 if any(n['kind'] == 'return' for n in doc['nodes']) else 1
            if self.win.load_document(doc, path, tab):
                if visit:
                    self.visits = self.visits[: self.position + 1] + [(path, tree)]
                    self.position = len(self.visits) - 1
                return True
        finally:
            self.mark()
        return False

    def navigate(self, by):
        dst = self.position + by
        if 0 <= dst < len(self.visits) and self.open_path(*self.visits[dst], visit=False):
            self.position = dst

    def new(self):
        self.win.load_document(new_graph(), None, 2)

    def import_file(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Import a workflow', '', 'Workflow (*.json)')
        if path:
            self.win.load_document(self.win.ws.open(path, True), None, 2, dirty=True)

    def export(self):
        path, _ = QFileDialog.getSaveFileName(self, 'Export workflow', 'Workflow.json', 'Workflow (*.json)')
        if path:
            dump(path, self.win.doc)
            self.win.toast('Workflow exported. Keys and chats are not included.')

    def menu(self):
        popup(
            self,
            [
                ('plus', 'New workflow\tCtrl+N', self.new),
                ('save', 'Save\tCtrl+S', self.save),
                ('copy', 'Save as…', lambda: self.save(True)),
                ('layers', 'Save as preset…', lambda: self.save(True, True)),
                ('edit', 'Rename workflow', self.rename_active),
                None,
                ('folder', 'New folder…', self.new_folder),
                ('open', 'Import JSON…', self.import_file),
                ('download', 'Export JSON…', self.export),
                ('reload', 'Rescan library\tF5', self.reload),
                None,
                ('prev', 'Previous\tAlt+Left', lambda: self.navigate(-1)),
                ('next', 'Next\tAlt+Right', lambda: self.navigate(1)),
            ],
        )

    def rename_active(self):
        text = ask(self, 'Rename workflow', 'Name shown in the library', self.win.doc['name'])
        if text:
            self.win.change(lambda doc: doc.update(name=text), geometry=True)

    def save(self, copy=False, preset=False):
        doc = self.win.doc
        tree = 'presets' if preset else 'workflows'
        path = None if copy else self.file_map.get(doc['id'])
        if not path:
            d = Sheet(self, 'Save preset' if preset else 'Save workflow', 'save', 475, 297)
            name = QLineEdit(doc['name'] + (' copy' if copy and not preset else ''))
            name.setMaxLength(180)
            name.selectAll()
            base = self.win.ws.home / tree
            dirs = [
                p.relative_to(base).as_posix()
                for p, item in self.by_path.items()
                if p != base and item.data(0, Qt.UserRole)[0] == tree and not item.data(0, Qt.UserRole)[2]
            ]
            location = combo(['', *dirs], editable=True)
            location.lineEdit().setPlaceholderText(TREES[tree] + ' root')
            put(
                d.form,
                lbl('Display name', 'bold'),
                name,
                lbl('Folder • type a new path to create it', 'dim'),
                location,
            )
            d.actions('Save')
            name.setFocus()
            if not d.exec() or not name.text().strip():
                return False
            key = uid() if copy else doc['id']
            path = self.win.ws.library_path(tree, location.currentText().strip(), key)
            doc = {**doc, 'name': name.text().strip(), 'id': key}
        dump(path, doc)
        if not preset:
            if copy:
                self.win.load_document(doc, path, self.win.tab, force=True)
            else:
                self.win.document.doc = doc
                self.win.source_path = path
                self.win.dirty = False
                self.win.persist()
                self.win.refresh()
        self.reload()
        self.win.cues.play('save')
        self.win.toast(('Preset' if preset else 'Workflow') + ' saved · ' + doc['name'])
        return True

    def new_folder(self, tree='workflows', parent=None):
        value = ask(self, 'New folder', 'Folder name in ' + TREES[tree])
        if value:
            path = safe(parent or self.win.ws.home / tree, component(value))
            path.mkdir()
            self.reload()
            self.tree.setCurrentItem(self.by_path[path])
            self.tree.scrollToItem(self.by_path[path])

    def tree_menu(self, point):
        item = self.tree.itemAt(point)
        if not item:
            self.menu()
            return
        info = item.data(0, Qt.UserRole)
        tree, path, key = info
        options = []
        if key:
            options += [
                ('chat', 'Open in Chat', lambda: self.open_path(path, tree, 0)),
                ('lite', 'Open in Lite', lambda: self.open_path(path, tree, 1)),
                ('editor', 'Open in Editor', lambda: self.open_path(path, tree, 2)),
            ]
        elif tree != 'examples':
            options.append(('folder', 'New folder', lambda: self.new_folder(tree, path)))
        if tree != 'examples' and path != self.win.ws.home / tree:
            if key:
                choices = [
                    (
                        'folder',
                        str(p.relative_to(self.win.ws.home / tree))
                        if p != self.win.ws.home / tree
                        else TREES[tree],
                        lambda target=p: self.move(path, target),
                    )
                    for p, i in self.by_path.items()
                    if i.data(0, Qt.UserRole)[0] == tree and not i.data(0, Qt.UserRole)[2]
                ]
                options.append(('open', 'Move to', choices))
            options += [
                ('edit', 'Rename', lambda: self.rename(info)),
                ('trash', 'Remove', lambda: self.remove(info)),
            ]
        if options:
            popup(self, options)

    def move(self, path, target):
        dst = safe(target, path.name)
        if path == dst:
            return
        if dst.exists():
            raise ValueError('A file with that ID already exists in the destination.')
        path.rename(dst)
        self.reload()

    def rename(self, info):
        tree, path, key = info
        if tree == 'examples' or path == self.win.ws.home / tree:
            return
        if key == self.win.doc['id']:
            self.rename_active()
            return
        name = ask(self, 'Rename', 'New name', self.by_path[path].text(0))
        if not name:
            return
        if key:
            obj = self.win.ws.open(path)
            obj['name'] = name
            dump(path, obj)
        else:
            dst = safe(path.parent, component(name))
            if dst.exists():
                raise ValueError('That folder already exists.')
            path.rename(dst)
        self.reload()

    def remove(self, info):
        tree, path, key = info
        if tree == 'examples' or path == self.win.ws.home / tree:
            return
        if not confirm(
            self,
            'Remove from library',
            'Remove '
            + self.by_path[path].text(0)
            + '? Workflow files are moved to backups. Chats are not erased.',
            'Remove',
            True,
        ):
            return
        if key:
            shutil.move(path, self.win.ws.home / 'backups' / dated('workflow', 'json'))
            if self.win.doc['id'] == key:
                self.win.source_path = None
                self.win.dirty = True
                self.win.update_status()
        else:
            path.rmdir()
        self.reload()

    def thread_menu(self, point):
        item = self.conversations.itemAt(point)
        if item:
            self.win.chat.switch(item.data(Qt.UserRole))
            self.win.chat.thread_menu()

    def show_filter(self):
        show = not self.thread_search.isVisible()
        self.thread_search.setVisible(show)
        if show:
            self.thread_search.setFocus()
        else:
            self.thread_search.clear()

    def fill_threads(self, *_):
        self.conversations.clear()
        threads = self.win.threads
        for t in threads.items:
            if self.thread_search.text().casefold() not in t['name'].casefold():
                continue
            pending = self.win.queue.pending(t['id'])
            name = clip(t['name'], max(115, self.width() - 94))
            item = QListWidgetItem(
                icon(
                    'pulse' if pending else 'edit' if t['draft'] else 'chat',
                    Tone.bright if t['id'] == threads.active else '#b3b3b3',
                    16,
                ),
                name + '   ·   ' + str(len(t['messages'])),
            )
            item.setData(Qt.UserRole, t['id'])
            item.setToolTip(t['name'])
            self.conversations.addItem(item)
            if t['id'] == threads.active:
                self.conversations.setCurrentItem(item)
