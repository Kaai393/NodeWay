"""A bank is an isolated draft. Changes are reviewed together, saved atomically per file and backed up."""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from PySide6.QtCore import QSignalBlocker, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QSyntaxHighlighter, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QLineEdit,
    QPlainTextEdit,
    QSpinBox,
    QSplitter,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
)

from .. import banks
from ..graph import make
from ..store import MIB, atomic, read_bytes, read_json, safe
from .bankmap import BankMap
from .icons import icon
from .radial import ring
from .theme import BAD, GOLD, GOOD, Tone
from .widgets import (
    Sheet,
    ask,
    box,
    btn,
    clip,
    combo,
    confirm,
    copy_text,
    divider,
    explain,
    glyph,
    lbl,
    popup,
    put,
    row,
    scroll,
    search,
    view_text,
)


class Syntax(QSyntaxHighlighter):
    def __init__(self, manager):
        super().__init__(manager.editor.document())
        self.manager = manager

    def highlightBlock(self, text):
        if text.lstrip().startswith('#'):
            self.setFormat(0, len(text), QColor('#888888'))
            return

        def mark(start, end, style):
            # Qt cursors count UTF-16 code units; Python indices count code points.
            base = len(text[:start].encode('utf-16-le')) // 2
            length = len(text[start:end].encode('utf-16-le')) // 2
            self.setFormat(base, length, style)

        for match in re.finditer(r'[{}|]|\d+(?:\.\d+)?::|\d+\$\$', text):
            mark(*match.span(), QColor(GOLD))
        for match in banks.REFERENCE.finditer(text):
            valid = self.manager.index.resolve(match[1], self.manager.key)
            style = QTextCharFormat()
            style.setForeground(QColor(GOOD if valid else BAD))
            if not valid:
                style.setUnderlineStyle(QTextCharFormat.WaveUnderline)
                style.setUnderlineColor(QColor(BAD))
            mark(*match.span(), style)


def approve(parent, workspace, revision):
    if not revision.changed and not revision.deleted:
        return False
    issues = banks.Index(revision.after).issues
    subtitle = revision.summary() + '. A backup of the previous bank will be kept.'
    if issues:
        subtitle += (
            f' Check {len(issues)} lists with unresolved, circular or empty references before using.'
        )
    if view_text(
        parent,
        'Review bank changes',
        revision.diff(),
        subtitle,
        'tree',
        'Save changes',
        bool(revision.deleted),
    ):
        revision.commit(workspace)
        return True
    return False


class Manager(QFrame):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.root = win.ws.wild
        self.bank = 'Cinematic'
        self.key = ''
        self.original = {}
        self.files = {}
        self.index = banks.Index({})
        self.lookup = {}
        self.snapshots = []
        self.future = []
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.analyse)
        self.initialized = False
        self.trace = ''
        self.backups = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.picker = combo([])
        self.picker.setMinimumWidth(115)
        self.picker.setMaximumWidth(208)
        self.picker.activated.connect(self.pick)
        self.count = lbl('', 'small')
        self.save_btn = btn(
            'Save bank', 'save', self.save, 'Review and apply all changes to the bank • Ctrl+S', 'primary'
        )
        self.bar = row(
            glyph('tree', Tone.bright, 19),
            lbl('Bank', 'bold'),
            self.picker,
            btn('', 'plus', self.new_bank, 'Create a blank wildcard bank'),
            btn('', 'reload', self.reload, 'Discard the draft and rescan files • F5'),
            divider(True),
            self.count,
            None,
            btn('', 'undo', lambda: self.travel(True), 'Undo a structural change, rename or cleanup'),
            btn('', 'redo', lambda: self.travel(False), 'Redo a structural change'),
            btn('', 'more', self.bank_menu, 'Import, export, validate or restore a bank'),
            self.save_btn,
            name='bar',
            pad=(14, 10, 14, 10),
            gap=6,
        )
        self.split = QSplitter()
        self.split.setHandleWidth(4)
        self.split.setChildrenCollapsible(False)
        self.browser, browser = box('side', (10, 13, 9, 11), 9)
        self.browser.setMinimumWidth(170)
        self.browser.setMaximumWidth(390)
        self.query = search('Find lists or entries', self.filter)
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setIndentation(14)
        self.tree.setUniformRowHeights(True)
        self.tree.setIconSize(QSize(15, 15))
        self.tree.itemClicked.connect(self.chosen)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.tree_menu)
        self.tree.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.validation = btn(
            'Validate',
            'check',
            self.validate,
            'Check for missing links, empty lists, cycles and duplicate entries.',
        )
        put(
            browser,
            row(
                lbl('LISTS', 'kicker'),
                None,
                btn('', 'folder', lambda: self.add(folder=True), 'Create a folder and its first list'),
                btn('', 'plus', self.add, 'Create a wildcard list'),
            ),
            self.query,
            (self.tree, 1),
            self.validation,
        )
        self.center, map_layout = box()
        self.map = BankMap(self)
        self.zoom = btn('100%', fn=lambda: self.map.zoom(1), tip='Actual size', style='flat')
        self.map.zoom_label = self.zoom
        self.map_label = lbl('Reference map', 'bold')
        self.layers_button = btn('', 'panel', self.toggle_browser, 'Show or hide the bank tree')
        self.directions = lbl('Thicker wires mean more references.', 'small', True)
        put(
            map_layout,
            row(
                self.layers_button,
                self.map_label,
                None,
                btn('', 'reload', self.reset_map, 'Reset list positions'),
                btn('', 'size', self.map.fit, 'Fit the whole map • F'),
                self.zoom,
                name='sub',
                pad=(8, 6, 8, 6),
                gap=3,
            ),
            (self.map, 1),
            row(
                self.directions,
                None,
                btn('', 'plus', self.add, 'Add a new list'),
                name='sub',
                pad=(12, 6, 8, 6),
            ),
        )
        inspector, edit = box('', (13, 12, 13, 14), 9)
        self.editor = QPlainTextEdit()
        self.editor.setPlaceholderText('One choice per line…')
        self.editor.setMinimumHeight(167)
        self.editor.setTabChangesFocus(True)
        self.editor.textChanged.connect(self.changed)
        self.syntax = Syntax(self)
        self.file_title = lbl('Select a list', 'bold')
        self.stats = lbl('', 'small', True)
        self.problem = lbl('', 'bad', True)
        self.token = btn(
            'Copy token',
            'copy',
            self.copy,
            'Copy the __path__ token for a dynamic Text Input.',
            'flat',
            GOOD,
            15,
        )
        self.issue_btn = btn(
            'Links', 'link', self.references, 'Jump to a referenced list or any of its callers.', 'flat'
        )
        self.editor_tools = row(
            btn('', 'plus', self.new_line, 'Add an entry'),
            btn('', 'minus', self.delete_line, 'Delete the current entry'),
            btn('', 'list', self.clean_menu, 'Sort, trim or remove duplicates'),
            btn('', 'link', self.insert_link, 'Insert a reference at the cursor'),
            None,
            self.token,
            gap=4,
        )
        self.test = QLineEdit()
        self.test.setPlaceholderText('Try a prompt with __lists__')
        self.seed = QLineEdit()
        self.seed.setPlaceholderText('Seed · optional')
        self.seed.setMaximumWidth(124)
        self.draw_count = QSpinBox()
        self.draw_count.setRange(1, 30)
        self.draw_count.setValue(3)
        self.results = QPlainTextEdit()
        self.results.setReadOnly(True)
        self.results.setMinimumHeight(110)
        self.results.setMaximumHeight(190)
        self.results.setPlaceholderText('Draw from the current draft without saving.')
        self.test.returnPressed.connect(self.sample)
        put(
            edit,
            row(
                (self.file_title, 1),
                btn('', 'edit', lambda: self.rename(self.key), 'Rename and rewrite matching links'),
                btn('', 'more', self.file_menu, 'List actions'),
            ),
            row((self.stats, 1), self.issue_btn),
            self.problem,
            self.editor_tools,
            (self.editor, 1),
            divider(),
            row(
                lbl('PROMPT LAB', 'kicker'),
                None,
                btn('Trace', 'tree', self.show_trace, 'Inspect the choices behind the samples.', 'flat'),
            ),
            self.test,
            row(
                (self.seed, 1),
                self.draw_count,
                btn('Draw', 'shuffle', self.sample, 'Draw examples using the unsaved bank.', '', GOLD),
            ),
            self.results,
            btn(
                'Use in workflow',
                'editor',
                self.to_node,
                'Add this prompt as a dynamic Text Input using this bank.',
            ),
        )
        self.detail = scroll(inspector)
        self.detail.setMinimumWidth(285)
        self.detail.setMaximumWidth(580)
        self.split.addWidget(self.browser)
        self.split.addWidget(self.center)
        self.split.addWidget(self.detail)
        self.split.setSizes([224, 720, 347])
        put(layout, self.bar, (self.split, 1))
        explain(
            self.editor,
            'Write one possible choice per line. Green words refer to other lists. Use {rain|sun} to vary part of a line. A # at the start is a comment.',
        )
        explain(
            self.test,
            'This is a test prompt. You can mix ordinary text with __paths__ and {red|blue} choices.',
        )
        explain(
            self.seed,
            'Enter the same seed to repeat the sequence, or leave it blank to draw fresh samples.',
        )
        explain(
            self.tree,
            'These files form the selected bank. Right-click a list or folder to move, rename or remove it.',
        )
        explain(
            self.picker,
            'A bank is a folder of wildcard lists. Select its folder here to treat it as one self-contained system.',
        )

    @property
    def dirty(self):
        return self.files != self.original

    def resizeEvent(self, event):
        small = self.width() < 860
        self.count.setVisible(not small)
        self.map_label.setVisible(self.width() > 815)
        if small and self.browser.isVisible():
            self.browser.hide()
        self.save_btn.setText('Save' if small else 'Save bank')

    def toggle_browser(self):
        if self.width() < 840:
            showing = self.browser.isVisible()
            self.browser.setVisible(not showing)
            self.map.setVisible(showing)
            self.directions.setVisible(showing)
        else:
            self.browser.setVisible(not self.browser.isVisible())
            self.map.show()

    def show_bank(self, bank=None, force=False):
        if bank is None:
            bank = self.bank if self.bank in banks.banks(self.root) else ''
        if self.initialized and self.bank == bank and not force:
            return True
        if self.dirty and not self.guard():
            self.update_picker()
            return False
        self.timer.stop()
        files = banks.load(self.root, bank)
        self.bank = bank
        self.original = files
        self.files = dict(files)
        self.snapshots = []
        self.future = []
        self.key = ''
        self.initialized = True
        self.query.clear()
        self.map.positions.clear()
        self.update_picker()
        self.analyse(True)
        self.select(next((k for k in files if self.index.edges[k]), next(iter(files), '')))
        if self.key:
            try:
                self.sample()
            except ValueError:
                self.results.clear()
        QTimer.singleShot(0, self.map.fit)
        return True

    def guard(self):
        if not self.dirty:
            return True
        d = Sheet(self, 'Unsaved bank', 'tree', 460, 225)
        put(d.form, lbl('Save changes to ' + (self.bank or 'wildcards') + ' before leaving?', '', True))
        d.actions('Save', extras=[btn('Discard', fn=lambda: d.done(2), style='danger')])
        answer = d.exec()
        if answer == 2:
            self.files = self.original.copy()
            self.analyse(True)
            self.select(next(iter(self.files), ''))
            return True
        return self.save() if answer else False

    def update_picker(self):
        self.names = banks.banks(self.root)
        if self.bank not in self.names:
            self.names.append(self.bank)
        self.picker.clear()
        self.picker.addItems([k or 'All wildcards' for k in self.names])
        self.picker.setCurrentIndex(self.names.index(self.bank))

    def pick(self, index):
        if 0 <= index < len(self.names):
            self.show_bank(self.names[index])

    def reload(self):
        self.show_bank(self.bank, True)

    def new_bank(self):
        name = ask(self, 'New wildcard bank', 'Folder relative to wildcards. Example: Landscape/Film')
        if name:
            base = safe(self.root, name)
            if base.exists():
                raise ValueError('That bank already exists.')
            if not self.guard():
                return
            base.mkdir(parents=True)
            self.show_bank(name)
            self.add()

    def analyse(self, fit=False):
        self.timer.stop()
        self.index = banks.Index(dict(self.files))
        self.map.rebuild(fit)
        self.fill_tree()
        self.update_stats()
        self.rehighlight()
        self.map_label.setText('Nearby lists' if len(self.files) > 180 else 'Reference map')
        self.count.setText(
            f'{len(self.files)} lists  ·  {sum(sum(x.values()) for x in self.index.edges.values())} links'
        )
        issues = sum(len(v) for v in self.index.issues.values())
        self.validation.setText(f'{issues} issues' if issues else 'Validate bank')
        self.validation.setIcon(icon('warning' if issues else 'check', BAD if issues else GOOD))
        self.save_btn.setEnabled(self.dirty)
        self.win.update_status()

    def fill_tree(self):
        self.tree.clear()
        self.lookup = {}
        folders = {}
        for key in sorted(self.files, key=str.casefold):
            parent = self.tree
            parts = key.split('/')
            for i, part in enumerate(parts[:-1]):
                path = '/'.join(parts[: i + 1])
                if path not in folders:
                    f = QTreeWidgetItem(parent, [part])
                    f.setData(0, Qt.UserRole, (path, True))
                    f.setIcon(0, icon('folder', GOLD, 16))
                    f.setExpanded(True)
                    folders[path] = f
                parent = folders[path]
            item = QTreeWidgetItem(
                parent, [parts[-1] + ('  •' if self.files[key] != self.original.get(key) else '')]
            )
            item.setData(0, Qt.UserRole, (key, False))
            symbol, colour = (
                ('warning', BAD)
                if self.index.issues.get(key)
                else ('tree', GOOD)
                if self.index.edges[key]
                else ('file', '#c6a7ff')
            )
            item.setIcon(0, icon(symbol, colour, 15))
            item.setToolTip(0, '__' + key + '__')
            self.lookup[key] = item
        if self.key in self.lookup:
            self.tree.setCurrentItem(self.lookup[self.key])
        self.filter()

    def filter(self, *_):
        q = self.query.text().casefold()
        for k, item in self.lookup.items():
            item.setHidden(q not in k.casefold() and q not in self.files.get(k, '').casefold())
        self.map.highlight()

    def chosen(self, item, column):
        key, folder = item.data(0, Qt.UserRole)
        if not folder:
            self.select(key, focus=True)

    def select(self, key, focus=False, from_map=False):
        if self.timer.isActive() and not from_map:
            self.analyse()
        self.key = key if key in self.files else ''
        with QSignalBlocker(self.editor):
            self.editor.setPlainText(self.files.get(self.key, ''))
        self.editor.setEnabled(bool(self.key))
        self.editor_tools.setEnabled(bool(self.key))
        self.file_title.setText(clip(self.key or 'Create a list', 205, Tone.size, True))
        self.file_title.setToolTip(self.key)
        self.test.setText('__' + self.key + '__' if self.key else '')
        self.results.clear()
        self.trace = ''
        if self.key in self.lookup:
            self.tree.setCurrentItem(self.lookup[self.key])
        self.update_stats()
        self.map.highlight()
        self.rehighlight()
        if focus and self.key:
            self.map.focus(self.key)

    def update_stats(self):
        values = banks.entries(self.files.get(self.key, ''))
        dups = len(values) - len(set(s.casefold() for s in values))
        self.stats.setText(f'{len(values)} entries  ·  {dups} duplicates')
        issues = self.index.issues.get(self.key, [])
        self.problem.setVisible(bool(issues))
        self.problem.setText(issues[0] if issues else '')
        self.issue_btn.setText(
            'Links · '
            + str(len(self.index.back.get(self.key, ())) + len(self.index.edges.get(self.key, ())))
        )

    def rehighlight(self):
        # QSyntaxHighlighter can emit textChanged even for format-only document updates.
        with QSignalBlocker(self.editor):
            self.syntax.rehighlight()

    def changed(self):
        if self.key not in self.files:
            return
        value = self.editor.toPlainText().rstrip('\n')
        if self.files[self.key] == value:
            return
        self.files[self.key] = value
        self.timer.start(320)
        self.save_btn.setEnabled(self.dirty)
        self.win.update_status()

    def snapshot(self, files, select_key=None):
        banks.check(files)
        self.snapshots.append((self.files.copy(), self.key))
        del self.snapshots[:-25]
        self.future.clear()
        self.files = files
        self.analyse(True)
        self.select(select_key if select_key in files else next(iter(files), ''))

    def travel(self, back):
        src, dst = (self.snapshots, self.future) if back else (self.future, self.snapshots)
        if src:
            dst.append((self.files.copy(), self.key))
            self.files, key = src.pop()
            self.analyse(True)
            self.select(key)
        else:
            self.win.toast('No structural edits. Use Ctrl+Z in the entry field to undo typing.')

    def add(self, prefix='', folder=False):
        default = (prefix + '/' if prefix else '') + ('folder/list' if folder else '')
        name = ask(self, 'New wildcard list', 'Name without .txt. Use folders like places/river.', default)
        if not name:
            return
        banks.key_name(name)
        if name in self.files:
            raise ValueError('That list already exists.')
        self.snapshot({**self.files, name: ''}, name)
        self.editor.setFocus()

    def rename(self, key, folder=False):
        if not key:
            return
        name = ask(
            self, 'Move or rename', 'Enter the new path. Matching references in this bank are updated.', key
        )
        if name and name != key:
            if name.casefold() == key.casefold():
                raise ValueError('Use an intermediate name for a case-only rename.')
            self.analyse()
            updated = self.index.rename(key, name, folder)
            self.snapshot(updated, self.key.replace(key, name, 1) if folder else name)

    def delete(self, key, folder=False):
        if not key:
            return
        removed = {s for s in self.files if (s.startswith(key + '/') if folder else s == key)}
        callers = {k for s in removed for k in self.index.back.get(s, ()) if k not in removed}
        if confirm(
            self,
            'Remove from draft',
            f'Remove {len(removed)} lists? {len(callers)} other lists refer to them. Nothing is deleted on disk until you approve Save.',
            'Remove',
            True,
        ):
            self.snapshot({k: v for k, v in self.files.items() if k not in removed})

    def new_line(self):
        if not self.key:
            return
        self.editor.moveCursor(QTextCursor.End)
        if self.editor.toPlainText():
            self.editor.insertPlainText('\n')
        self.editor.setFocus()

    def delete_line(self):
        cursor = self.editor.textCursor()
        cursor.select(QTextCursor.BlockUnderCursor)
        cursor.removeSelectedText()
        if cursor.atStart() and self.editor.toPlainText().startswith('\n'):
            cursor.deleteChar()
        self.editor.setTextCursor(cursor)

    def clean_menu(self):
        popup(
            self,
            [
                ('sort', 'Sort A–Z', lambda: self.cleanup('sort')),
                ('layers', 'Remove duplicates', lambda: self.cleanup('unique')),
                ('list', 'Trim blanks', lambda: self.cleanup('trim')),
                ('braces', 'Wrap selected as {a|b}', self.choices),
            ],
        )

    def choices(self):
        cursor = self.editor.textCursor()
        selected = cursor.selectedText().split('\u2029')
        if len(selected) < 2:
            raise ValueError('Select two or more lines first.')
        cursor.insertText('{' + '|'.join(selected) + '}')

    def cleanup(self, mode):
        if not self.key:
            return
        lines = self.files[self.key].splitlines()
        if mode == 'sort':
            lines.sort(key=str.casefold)
        elif mode == 'trim':
            lines = [s.strip() for s in lines if s.strip()]
        else:
            seen = set()
            unique = []
            for line in lines:
                token = line.strip().casefold()
                if token not in seen or not token or token.startswith('#'):
                    unique.append(line)
                seen.add(token)
            lines = unique
        self.snapshot({**self.files, self.key: '\n'.join(lines)}, self.key)

    def copy(self):
        if self.key:
            copy_text('__' + self.key + '__')
            self.win.toast('Wildcard reference copied.')

    def insert_link(self):
        if not self.key:
            return
        options = [
            ('file', k, lambda path=k: self.editor.insertPlainText('__' + path + '__'))
            for k in sorted(self.files)
            if k != self.key
        ]
        if options:
            popup(self, options[:500])

    def references(self):
        self.analyse()
        links = []
        for other in self.index.edges.get(self.key, {}):
            links.append(('right', 'Uses · ' + other, lambda k=other: self.select(k, True)))
        for other in sorted(self.index.back.get(self.key, ())):
            links.append(('back', 'Used by · ' + other, lambda k=other: self.select(k, True)))
        if links:
            popup(self, links)
        else:
            self.win.toast('No links to or from this list.')

    def sample(self):
        if self.timer.isActive():
            self.analyse()
        if not self.test.text():
            return
        rng = banks.Sampler(self.index, self.seed.text())
        draws = []
        for i in range(self.draw_count.value()):
            rng.variables.clear()
            rng.count = 0
            draws.append(rng.expand(self.test.text()))
            if sum(map(len, draws)) > 2_000_000:
                raise ValueError('Samples are too large. Reduce the draw count.')
        self.results.setPlainText('\n\n'.join(draws))
        self.trace = '\n'.join(rng.trace)

    def show_trace(self):
        view_text(
            self,
            'Draw trace',
            self.trace or 'Draw a sample with a wildcard to see its choices.',
            symbol='tree',
        )

    def validate(self):
        self.analyse()
        report = []
        for key, body in sorted(self.files.items()):
            issues = list(self.index.issues.get(key, []))
            values = banks.entries(body)
            dup = [s for s, c in Counter(v.casefold() for v in values).items() if c > 1]
            if dup:
                issues.append('Repeated: ' + ', '.join(dup[:15]))
            if issues:
                report.append(key + '\n' + '\n'.join(issues))
        view_text(
            self,
            'Bank health',
            '\n\n'.join(report)
            or 'No broken references, cycles, empty lists or duplicate entries were found.',
            f'{len(self.files)} lists checked · duplicates can be intentional weights.',
            'check',
        )

    def save(self):
        self.analyse()
        update = banks.Revision(self.bank, self.original, self.files.copy())
        if not self.dirty:
            self.win.toast('Bank is up to date.')
            return True
        if not approve(self, self.win.ws, update):
            return False
        self.original = self.files.copy()
        self.update_picker()
        self.analyse()
        self.win.cues.play('save')
        self.win.toast('Bank saved. A recovery copy is in backups.')
        return True

    def to_node(self):
        if not self.test.text() or not self.save():
            return
        x = max((n['x'] for n in self.win.doc['nodes']), default=-360) + 360
        n = make(
            'text',
            x,
            0,
            self.key or 'Wildcard prompt',
            dynamicPrompts=True,
            bank=self.bank,
            text=self.test.text(),
            seed=self.seed.text(),
        )
        if self.win.change(lambda d: d['nodes'].append(n)):
            self.win.focus_node(n['id'])

    def tree_menu(self, point):
        item = self.tree.itemAt(point)
        if not item:
            self.bank_menu()
            return
        key, folder = item.data(0, Qt.UserRole)
        if folder:
            popup(
                self,
                [
                    ('plus', 'New list inside', lambda: self.add(key)),
                    ('edit', 'Rename folder', lambda: self.rename(key, True)),
                    ('trash', 'Remove folder', lambda: self.delete(key, True)),
                ],
            )
        else:
            self.select(key)
            self.file_menu()

    def actions(self):
        return [
            ('size', 'Focus', lambda: self.map.focus(self.key)),
            ('plus', 'Add entry', self.new_line),
            ('copy', 'Copy token', self.copy),
            ('link', 'References', self.references),
            ('trash', 'Remove list', lambda: self.delete(self.key), BAD),
            ('file', 'New list', self.add),
            ('edit', 'Rename', lambda: self.rename(self.key)),
            ('save', 'Save bank', self.save),
        ]

    def file_menu(self):
        if self.key:
            popup(self, self.actions())
        else:
            self.bank_menu()

    def wheel(self, pos, selected):
        actions = (
            self.actions()
            if selected
            else [
                ('file', 'New list', self.add),
                ('folder', 'New folder', lambda: self.add(folder=True)),
                ('size', 'Fit all', self.map.fit),
                ('check', 'Validate', self.validate),
                ('save', 'Save bank', self.save),
                ('shuffle', 'Draw', self.sample),
            ]
        )
        ring(self.map, pos, actions, 'List' if selected else 'Bank')

    def reset_map(self):
        self.map.positions.clear()
        self.map.rebuild(True)

    def bank_menu(self):
        popup(
            self,
            [
                ('folder', 'New bank', self.new_bank),
                ('plus', 'New list', self.add),
                ('check', 'Check references', self.validate),
                ('open', 'Import text lists…', self.import_lists),
                ('file', 'Import update document…', self.import_update),
                ('copy', 'Copy bank as text', lambda: copy_text(banks.serialize(self.bank, self.files))),
                ('download', 'Export bank ZIP…', self.export),
                ('history', 'Restore a backup into draft…', self.restore),
            ],
        )

    def import_lists(self):
        paths, _ = QFileDialog.getOpenFileNames(self, 'Add text lists', '', 'Wildcard lists (*.txt)')
        if not paths:
            return
        updated = self.files.copy()
        for path in paths:
            key = banks.key_name(Path(path).stem)
            if key in updated:
                raise ValueError('Name already in bank: ' + key)
            updated[key] = read_bytes(path, 2 * MIB).decode('utf-8-sig').replace('\r\n', '\n').rstrip('\n')
        self.snapshot(updated, key)

    def import_update(self):
        path, _ = QFileDialog.getOpenFileName(
            self, 'Open a bank update document', '', 'Bank text (*.txt *.md)'
        )
        if path:
            update = banks.proposal(
                self.bank, self.files.copy(), read_bytes(path, 18 * MIB).decode('utf-8-sig'), True
            )
            if view_text(
                self, 'Import bank update', update.diff(), update.summary(), 'tree', 'Apply to draft'
            ):
                self.snapshot(update.after, self.key)

    def export(self):
        banks.check(self.files)
        path, _ = QFileDialog.getSaveFileName(self, 'Export bank', 'Wildcards.zip', 'ZIP (*.zip)')
        if path:
            from io import BytesIO

            buf = BytesIO()
            with ZipFile(buf, 'w', compression=ZIP_DEFLATED) as z:
                for key, body in self.files.items():
                    z.writestr(key + '.txt', body + '\n')
            atomic(path, buf.getvalue())
            self.win.toast('Bank ZIP saved.')

    def restore(self):
        path, _ = QFileDialog.getOpenFileName(
            self, 'Restore into draft', str(self.win.ws.home / 'backups'), 'Bank backup (bank-*.json)'
        )
        if path:
            data = read_json(path)
            if data.get('bank') != self.bank:
                raise ValueError('Open the matching bank first.')
            banks.check(data['files'])
            self.snapshot(data['files'], self.key)
