"""Application shell and state transitions. Four views share one workflow; banks are independent."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from urllib.parse import urlsplit

from PySide6.QtCore import QSize, QTimer
from PySide6.QtGui import QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QSplitter,
    QStackedWidget,
)

from .. import ASSETS, EXAMPLES, VERSION
from ..catalog import CAT, MODELS, NETWORK
from ..conversation import Threads, alternative, message, selected
from ..graph import Document, by_id, checked_string, plan
from ..jobs import Queue
from ..providers import Connection
from ..runtime import Snapshot
from . import theme
from .canvas import Editor
from .chat import Chat, initial_messages
from .gallery import Gallery, Viewer
from .icons import icon
from .inspector import Inspector, Lite, choose_image
from .library import Library
from .manager import Manager, approve
from .settings import Settings
from .tasks import Monitor, as_text
from .theme import GOLD, GOOD, Tone
from .widgets import (
    Brand,
    Cues,
    HelpLens,
    Nav,
    Notice,
    Query,
    Sheet,
    box,
    btn,
    clip,
    confirm,
    divider,
    lbl,
    popup,
    put,
    row,
    view_text,
)

TABS = [
    ('Chat', 'chat', 'Talk through the workflow, with or without a character.'),
    ('Lite', 'lite', 'Use an editable form instead of opening the graph.'),
    ('Editor', 'editor', 'Build and connect steps. Right-click the canvas for the node wheel.'),
    ('Wildcards', 'tree', 'Manage banks of reusable prompt fragments and test combinations.'),
    ('Gallery', 'gallery', 'Inspect temporary previews and saved images.'),
]


class Pages(QStackedWidget):
    def minimumSizeHint(self):
        return QSize(316, 245)


class Window(QMainWindow):
    def __init__(self, ws, filename=None):
        super().__init__()
        self.ws = ws
        self.cfg = ws.settings
        self.setWindowIcon(QIcon(str(ASSETS / 'way.svg')))
        self.log = logging.getLogger('nodeway.' + str(id(self)))
        self.log.setLevel(logging.INFO)
        handler = RotatingFileHandler(
            ws.home / 'logs/nodeway.log', maxBytes=350000, backupCount=2, encoding='utf-8'
        )
        handler.setFormatter(logging.Formatter('%(asctime)s %(message)s'))
        self.log.addHandler(handler)
        if filename:
            doc, dirty, tab = ws.open(filename, True), True, 2
        else:
            doc, dirty, tab = ws.restore()
        self.document = Document(doc)
        self.dirty = dirty
        self.tab = tab
        self.source_path = (
            EXAMPLES / 'chat-with-a-character.json' if doc['name'] == 'Chat with a Character' else None
        )
        self.chats = {}
        self.load_threads(doc)
        self.outputs = {}
        self.latest = {}
        self.consents = set()
        self.queue = Queue(ws)
        self.cues = Cues(self)
        self.autosave = QTimer(self)
        self.autosave.setSingleShot(True)
        self.autosave.timeout.connect(self.persist)
        self.want_library = True
        self.want_tasks = False
        self.ready = False
        self.closing = False
        self.need_fit = True
        self.lens = HelpLens(self)
        self.shortcuts = []
        root, layout = box('base')
        self.setCentralWidget(root)
        self.make_header()
        self.split = QSplitter()
        self.split.setHandleWidth(2)
        self.split.setChildrenCollapsible(False)
        self.library = Library(self)
        self.pages = Pages()
        self.chat = Chat(self)
        self.lite = Lite(self)
        self.editor = Editor(self)
        self.manager = Manager(self)
        self.gallery = Gallery(self)
        for page in (self.chat, self.lite, self.editor, self.manager, self.gallery):
            self.pages.addWidget(page)
        self.tasks = Monitor(self)
        self.split.addWidget(self.library)
        self.split.addWidget(self.pages)
        self.split.addWidget(self.tasks)
        self.split.setStretchFactor(0, 0)
        self.split.setStretchFactor(1, 1)
        self.split.setStretchFactor(2, 0)
        self.split.setSizes([256, 1000, 308])
        self.tasks.hide()
        self.make_footer()
        put(layout, self.header, (self.split, 1), self.footer)
        self.notice = Notice(self)
        self.queue.changed.connect(self.queue_changed)
        self.queue.finished.connect(self.finished)
        self.queue.picture.connect(self.gallery.add)
        self.queue.stream.connect(self.partial)
        self.install_shortcuts()
        self.ready = True
        area = self.screen().availableGeometry()
        self.setMinimumSize(740, 485)
        self.resize(max(740, min(1550, area.width() - 44)), max(485, min(965, area.height() - 78)))
        self.want_library = self.width() >= 990
        self.go(self.tab)
        if self.source_path:
            self.library.visits.append((self.source_path, 'examples'))
            self.library.position = 0
        if ws.warning:
            QTimer.singleShot(350, lambda: self.toast(ws.warning))

    @property
    def doc(self):
        return self.document.doc

    @property
    def threads(self):
        return self.chats[self.doc['id']]

    def load_threads(self, doc):
        key = doc['id']
        if key not in self.chats:
            book = Threads(self.ws, key)
            if not book.current:
                book.add('New conversation', initial_messages(doc))
            self.chats[key] = book
        return self.chats[key]

    def make_header(self):
        self.brand = Brand()
        self.brand.setFixedWidth(202)
        self.sidebar_btn = btn(
            '', 'panel', self.toggle_library, 'Show or hide the Workflow Library', size=19
        )
        self.nav = [
            Nav(name, symbol, f'{tip}  Ctrl+{i + 1}', lambda i=i: self.go(i))
            for i, (name, symbol, tip) in enumerate(TABS)
        ]
        self.task_btn = btn(
            'Tasks', 'tasks', self.toggle_tasks, 'See queued and finished runs • Ctrl+J', 'flat', size=18
        )
        self.task_btn.setCheckable(True)
        self.sound_btn = btn(
            '',
            'speaker' if self.cfg['sounds'] else 'mute',
            self.toggle_sound,
            'Toggle notification chimes',
            size=19,
        )
        self.help_btn = btn(
            '',
            'help',
            self.lens.toggle,
            'What’s this? Click, then point to any control or node • F1',
            size=20,
        )
        self.help_btn.setCheckable(True)
        self.settings_btn = btn(
            '', 'settings', self.settings, 'Settings • appearance, sound and API keys', size=20
        )
        self.header = row(
            self.brand,
            self.sidebar_btn,
            13,
            *self.nav,
            None,
            self.task_btn,
            6,
            self.sound_btn,
            6,
            self.help_btn,
            6,
            self.settings_btn,
            15,
            name='header',
            gap=0,
        )
        self.header.setFixedHeight(61)

    def make_footer(self):
        self.workflow = btn(
            'Workflow',
            'editor',
            lambda: self.library.menu(),
            'Active workflow • save, rename, import or export.',
            'flat',
            GOLD,
            15,
        )
        self.stats = lbl('', 'small')
        self.status = lbl('Ready', 'small')
        self.api_btn = btn(
            'API settings',
            'key',
            lambda: self.settings(True),
            'Set your HTTPS API base and session-only keys.',
            'flat',
            Tone.bright,
            15,
        )
        self.status_led = lbl('●', 'good')
        self.footer = row(
            self.workflow,
            divider(True),
            self.stats,
            None,
            self.status_led,
            self.status,
            10,
            divider(True),
            self.api_btn,
            name='foot',
            pad=(7, 2, 9, 2),
            gap=8,
        )
        self.footer.setFixedHeight(37 if not Tone.compact else 34)

    def toast(self, text):
        self.notice.show_message(text)

    def adapt(self):
        if not self.ready:
            return
        width = self.width()
        self.brand.setFixedWidth(202 if width >= 1140 else 64)
        self.task_btn.setText(
            ('Tasks' + (f'  {len(self.queue.active)}' if self.queue.active else ''))
            if width >= 1000
            else ''
        )
        self.sound_btn.setVisible(width >= 900)
        for button in self.nav:
            button.setFixedWidth(
                button.normal_width
                if width >= 1000
                else max(77, button.normal_width - 20)
                if width > 878
                else 55
            )
        self.stats.setVisible(width > 960)
        self.sidebar_btn.setVisible(self.tab != 3)
        self.library.setVisible(
            self.want_library and self.tab != 3 and (width >= 1220 or not self.want_tasks)
        )
        self.tasks.setVisible(self.want_tasks)
        self.task_btn.setChecked(self.want_tasks)
        if self.tab == 0:
            self.chat.adapt()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if getattr(self, 'ready', False):
            self.adapt()

    def toggle_library(self):
        self.want_library = not self.want_library
        self.adapt()
        if self.tab == 2:
            QTimer.singleShot(0, self.editor.view.fit)

    def toggle_tasks(self):
        self.want_tasks = not self.want_tasks
        self.adapt()
        self.tasks.sync()

    def toggle_sound(self):
        self.cfg['sounds'] = not self.cfg['sounds']
        self.ws.save_settings()
        self.sound_btn.setIcon(icon('speaker' if self.cfg['sounds'] else 'mute', size=19))
        self.cues.play('save')
        self.toast('Notification sounds ' + ('on' if self.cfg['sounds'] else 'off'))

    def settings(self, providers=False):
        d = Settings(self, providers)
        if d.exec():
            self.consents.clear()
            theme.apply(self.cfg)
            self.sound_btn.setIcon(icon('speaker' if self.cfg['sounds'] else 'mute', size=19))
            self.api_btn.setIcon(icon('key', Tone.bright, 15))
            for b in self.nav:
                b.update()
            self.library.reload()
            self.adapt()
            self.refresh()
            self.persist()
            self.toast('Settings saved. API keys stay in this session.')
            return True
        return False

    def go(self, tab):
        if not 0 <= tab < 5:
            return
        self.tab = tab
        self.pages.setCurrentIndex(tab)
        for i, button in enumerate(self.nav):
            button.setChecked(i == tab)
        self.library.lower.setVisible(tab == 0)
        self.adapt()
        self.refresh()
        self.autosave.start(900)
        if tab == 2:
            self.editor.view.setFocus()
            if self.need_fit:
                QTimer.singleShot(0, self.editor.view.fit)
                self.need_fit = False
        elif tab == 0:
            self.chat.editor.setFocus()
        elif tab == 3:
            self.manager.map.setFocus()

    def refresh(self, geometry=False):
        if self.tab == 0:
            self.chat.sync()
        elif self.tab == 1:
            self.lite.sync()
        elif self.tab == 2:
            self.editor.sync()
        elif self.tab == 3:
            self.manager.show_bank() if not self.manager.initialized else self.manager.analyse()
        else:
            self.gallery.sync()
        self.update_status()

    def update_status(self):
        if not self.ready:
            return
        doc = self.doc
        label = doc['name'] + ('  •' if self.dirty else '')
        self.setWindowTitle(label + ' — NodeWay ' + VERSION)
        self.workflow.setText(clip(label, max(130, min(370, self.width() - 586))))
        self.stats.setText(f'{len(doc["nodes"])} nodes    /    {len(doc["links"])} wires')
        busy = self.queue.active
        text = 'Ready'
        if busy:
            text = f'{len(busy)} active  ·  ' + busy[0].current
        elif self.tab == 3 and self.manager.dirty:
            text = 'Bank edits not saved'
        elif self.dirty:
            text = 'Unsaved changes'
        self.status_led.setStyleSheet(
            'color:' + (GOLD if busy or self.dirty or (self.tab == 3 and self.manager.dirty) else GOOD)
        )
        self.status.setText(clip(text, 220, Tone.size - 1))

    def persist(self):
        if not self.ready:
            return
        self.autosave.stop()
        self.ws.session(self.doc, self.dirty, self.tab)

    def change(self, mutation, geometry=False, inline=False):
        try:
            changed = self.document.apply(mutation)
        except (ValueError, KeyError, TypeError) as exc:
            self.toast(str(exc))
            if self.tab == 2:
                self.editor.sync()
            return False
        if not changed:
            return False
        self.dirty = True
        self.autosave.start(680)
        had_outputs = bool(self.outputs)
        if not geometry:
            self.outputs = {}
            self.consents.clear()
        if inline:
            if had_outputs and self.tab == 1:
                self.lite.sync(results_only=True)
            self.update_status()
        else:
            self.refresh(geometry)
        return True

    def set_node(self, key, values, geometry=False, inline=False):
        old = by_id(self.doc, key)
        if not old:
            return False
        card_change = (
            old['kind'] == 'read_st_card'
            and 'stFields' in values
            and old.get('stFields') != values['stFields']
        )
        new_identity = card_change and old['stFields'].get('name') != values['stFields'].get('name')
        changed = self.change(lambda d: by_id(d, key).update(values), geometry, inline)
        if changed and (card_change or old['kind'] == 'character'):
            t = self.threads.current
            if not any(m['role'] == 'user' for m in t['messages']):
                t['messages'] = initial_messages(self.doc)
            elif new_identity:
                self.threads.add('New conversation', initial_messages(self.doc))
                self.toast('New card, new thread. Older conversations stay in the library.')
            self.threads.save()
            if self.tab == 0:
                self.chat.sync_thread()
        return changed

    def travel(self, back):
        if self.tab == 3:
            self.manager.travel(back)
            return
        if self.document.travel(back):
            self.dirty = True
            self.outputs = {}
            self.autosave.start(680)
            self.refresh()

    def inspect(self, key):
        if not by_id(self.doc, key):
            return
        dialog = Inspector(self, key)
        if dialog.exec() and dialog.bank_target is not None:
            self.show_bank(dialog.bank_target)

    def load_asset(self, key, card):
        data = choose_image(self, card)
        if data:
            self.set_node(key, data if card else {'image': data})

    def show_bank(self, bank):
        self.go(3)
        self.manager.show_bank(bank)

    def focus_node(self, key):
        self.go(2)
        QTimer.singleShot(1, lambda: self.editor.view.focus_key(key))

    def image(self, data):
        Viewer(self, data).exec()

    def show_values(self, n, values):
        if values.get('image') and n['kind'] != 'xml':
            if len(values) == 1:
                self.image(values['image'])
                return
            popup(
                self,
                [
                    ('image', 'View picture', lambda: self.image(values['image'])),
                    ('text', 'Inspect text fields', lambda: view_text(self, n['label'], as_text(values))),
                ],
            )
        else:
            view_text(self, n['label'], as_text(values), symbol=CAT[n['kind']].icon)

    def show_result(self, key):
        if key not in self.outputs:
            self.toast('No result here yet. Run the workflow first.')
            return
        self.show_values(by_id(self.doc, key), self.outputs[key])

    def ask_leave(self, closing=False):
        unsaved_chat = self.doc['id'] not in self.library.file_map and any(
            any(m['role'] == 'user' for m in t['messages']) or t['draft'] for t in self.threads.items
        )
        if not self.dirty and not unsaved_chat:
            return True
        if closing and self.cfg['autosave']:
            return True
        d = Sheet(self, 'Save your workflow?', 'save', 475, 250)
        put(
            d.form,
            lbl('Save ' + self.doc['name'] + ' in your library before leaving?', 'bold', True),
            lbl('Save to return to these conversations. This working copy has its own ID.', 'dim', True),
        )
        d.actions('Save', extras=[btn('Discard', fn=lambda: d.done(2), style='danger')])
        answer = d.exec()
        return answer == 2 or (answer == 1 and self.library.save())

    def load_document(self, doc, source, tab, dirty=False, force=False):
        new_doc = Document(doc)
        if not force and not self.ask_leave():
            return False
        self.chat.draft_delay.stop()
        self.threads.save()
        self.load_threads(new_doc.doc)
        self.document = new_doc
        self.source_path = source
        self.dirty = dirty
        self.outputs = {}
        self.need_fit = True
        self.library.mark()
        self.go(tab)
        self.persist()
        return True

    def example(self, name):
        self.library.open_path(EXAMPLES / (name + '.json'), 'examples')

    def request_consent(self, nodes):
        remote = [n for n in nodes if n['kind'] in NETWORK]
        if not remote:
            return True
        config = Connection.current(self.ws)
        if any(n['kind'] not in MODELS for n in remote):
            if urlsplit(config.url).hostname == 'api.openai.com' and not config.api:
                if not self.settings(True):
                    return False
                config = Connection.current(self.ws)
                if urlsplit(config.url).hostname == 'api.openai.com' and not config.api:
                    self.toast('Enter an API key or choose another provider. Draft kept.')
                    return False
            config.endpoint('/models')
        endpoints = []
        for n in remote:
            if n['kind'] in MODELS:
                endpoints.append(
                    'AI Horde  /  '
                    + MODELS[n['kind']]
                    + ('  ·  anonymous, shared' if n['anonymous'] or not config.horde else '')
                )
            else:
                text = (urlsplit(config.url).hostname or '') + '  /  ' + (n['model'] or config.model)
                if n.get('bestOf', 1) > 1:
                    text += f'  ·  best of {n["bestOf"]}'
                endpoints.append(text)
        key = (self.doc['id'], config.url, tuple(endpoints), tuple(n['id'] for n in remote))
        if self.cfg['rememberConsent'] and key in self.consents:
            return True
        text = '\n'.join(f'{i + 1}.  {label}' for i, label in enumerate(endpoints))
        detail = 'Connected prompts, messages and pictures leave this device. Requests may incur charges. No automatic retries.'
        if len(text) > 1600:
            return view_text(self, 'Confirm external requests', text, detail, 'key', 'Send requests')
        if not confirm(
            self,
            'Confirm external requests',
            text + '\n\n' + detail,
            'Send request' if len(remote) == 1 else 'Run requests',
        ):
            return False
        if self.cfg['rememberConsent']:
            self.consents.add(key)
        return True

    def run(self):
        self.submit()

    def submit(self, text=None, retry=None):
        chat = text is not None or retry is not None
        try:
            nodes = plan(self.doc, chat)
        except ValueError as exc:
            self.toast(str(exc))
            return False
        if not nodes:
            self.toast('Add a node before running.')
            return False
        thread = self.threads.current
        messages = thread['messages']
        thread_id = thread['id'] if any(n['kind'] == 'return' for n in nodes) else ''
        if self.queue.pending(thread_id):
            self.toast('A reply is already in progress.')
            return False
        if len(self.queue.active) >= 12:
            self.toast('Queue full. Wait for one task to finish.')
            return False
        if not self.request_consent(nodes):
            return False
        retry_id = messages[retry]['id'] if retry is not None and retry < len(messages) else ''
        if text is not None:
            checked_string(text)
            previous_draft, previous_name = thread['draft'], thread['name']
            messages.append(message('user', text))
            thread['draft'] = ''
            if thread['name'] == 'New conversation':
                thread['name'] = ' '.join(text.split())[:46] or 'Conversation'
            try:
                self.threads.save()
            except (OSError, ValueError):
                messages.pop()
                thread['draft'], thread['name'] = previous_draft, previous_name
                raise
            self.chat.title.setText(thread['name'])
            self.chat.adapt()
        snap = Snapshot(
            self.doc, selected(messages, retry), Connection.current(self.ws), chat, thread_id, retry_id
        )
        job = self.queue.submit(snap)
        self.latest[self.doc['id']] = job.number
        self.log.info(
            'Task %d enqueued: %d steps, %d network nodes',
            job.number,
            len(nodes),
            sum(n['kind'] in NETWORK for n in nodes),
        )
        if not chat:
            self.toast(f'Task #{job.number} queued')
        return True

    def partial(self, j):
        if self.tab == 0 and self.chat.pending is j and not self.chat.timer.isActive():
            self.chat.timer.start(65)

    def queue_changed(self):
        self.update_status()
        if self.width() >= 1000:
            self.task_btn.setText('Tasks' + (f'  {len(self.queue.active)}' if self.queue.active else ''))
        if self.want_tasks:
            self.tasks.sync()
        if self.tab == 0:
            self.library.fill_threads()
            if self.chat.pending and not self.chat.timer.isActive():
                self.chat.timer.start(100)

    def review(self, change):
        if self.manager.dirty:
            self.toast('Save your bank draft before reviewing this proposal in Tasks.')
            return
        if approve(self, self.ws, change):
            change.before = change.after.copy()
            self.toast('Bank changes saved.')
            if self.manager.initialized:
                self.manager.reload()

    def finished(self, j):
        snap = j.snap
        result = j.result
        key = snap.graph['id']
        self.log.info('Task %d: %s (%.2fs)', j.number, j.state, j.elapsed)
        if result and self.doc == snap.graph and self.latest.get(key) == j.number:
            self.outputs = result.outputs
        if result and result.reply and snap.thread_id:
            book = self.chats[key]
            thread = book.find(snap.thread_id)
            if thread:
                target = next((m for m in thread['messages'] if m['id'] == snap.retry_id), None)
                if target:
                    alternative(target, result.reply)
                else:
                    thread['messages'].append(message('assistant', result.reply))
                book.save()
        if self.closing:
            return
        if self.tab == 0 and key == self.doc['id'] and snap.thread_id == self.threads.active:
            self.chat.render()
            self.library.fill_threads()
        if key == self.doc['id']:
            if self.tab == 1:
                self.lite.sync(True)
            if self.tab == 2 and not self.editor.view.drag:
                self.editor.sync()
            if self.tab == 4:
                self.gallery.sync()
        if j.error:
            self.cues.play('error')
            self.toast(f'Task #{j.number} · {j.error[:145]}')
            if not self.want_tasks:
                self.toggle_tasks()
        elif result:
            self.cues.play('reply' if snap.chat else 'complete')
            if not snap.chat or self.tab != 0 or snap.thread_id != self.threads.active:
                suffix = f' · {len(result.saved)} saved' if result.saved else ''
                self.toast(f'Task #{j.number} complete · {j.elapsed:.2f} s{suffix}')
            for change in result.proposals:
                if change.changed or change.deleted:
                    QTimer.singleShot(0, lambda c=change: self.review(c))
        else:
            self.toast(f'Task #{j.number} stopped')

    def global_save(self):
        if self.tab == 3:
            self.manager.save()
        else:
            self.library.save()

    def search(self):
        if self.tab == 0:
            self.chat.show_search()
        elif self.tab == 3:
            if not self.manager.browser.isVisible():
                self.manager.toggle_browser()
            self.manager.query.setFocus()
        elif self.tab == 4:
            self.gallery.filter.setFocus()
        else:
            self.want_library = True
            self.adapt()
            self.library.find.setFocus()
            self.library.find.selectAll()

    def find_node(self, existing):
        self.go(2)
        self.editor.find(existing)

    def install_shortcuts(self):
        def bind(key, fn):
            hot = QShortcut(QKeySequence(key), self)
            hot.activated.connect(fn)
            self.shortcuts.append(hot)

        for i in range(5):
            bind('Ctrl+' + str(i + 1), lambda i=i: self.go(i))
        for key, fn in [
            ('Ctrl+J', self.toggle_tasks),
            ('Ctrl+S', self.global_save),
            ('Ctrl+Shift+S', lambda: self.library.save(True)),
            ('Ctrl+N', self.library.new),
            ('Ctrl+O', self.library.import_file),
            ('Ctrl+Shift+N', self.library.new_folder),
            ('Ctrl+F', self.search),
            ('Ctrl+K', lambda: self.find_node(False)),
            ('Ctrl+Shift+F', lambda: self.find_node(True)),
            (
                'Ctrl+0',
                lambda: self.editor.view.zoom_to(1)
                if self.tab == 2
                else self.manager.map.zoom(1)
                if self.tab == 3
                else None,
            ),
            ('Ctrl+Z', lambda: self.travel(True)),
            ('Ctrl+Y', lambda: self.travel(False)),
            (
                'Ctrl+Return',
                lambda: self.chat.send()
                if self.tab == 0
                else self.manager.sample()
                if self.tab == 3
                else self.run()
                if self.tab in (1, 2)
                else None,
            ),
            ('Alt+Left', lambda: self.library.navigate(-1)),
            ('Alt+Right', lambda: self.library.navigate(1)),
            ('F1', self.lens.toggle),
            ('F5', lambda: self.manager.reload() if self.tab == 3 else self.library.reload()),
            ('Ctrl+,', self.settings),
        ]:
            bind(key, fn)

    def closeEvent(self, event):
        self.lens.cancel()
        if not self.closing:
            if not self.manager.guard() or not self.ask_leave(True):
                event.ignore()
                return
            if self.queue.active:
                if not confirm(
                    self,
                    'Stop running tasks?',
                    'Wait for current network operations to stop, then exit? Already submitted work may still incur costs.',
                    'Stop and exit',
                    True,
                ):
                    event.ignore()
                    return
                self.closing = True
                self.queue.paused = True
                for j in self.queue.active:
                    self.queue.cancel(j)
        if self.queue.active or any(w.isRunning() for w in QApplication.instance().findChildren(Query)):
            self.closing = True
            self.setEnabled(False)
            self.toast('Finishing background operations…')
            event.ignore()
            QTimer.singleShot(250, self.close)
            return
        self.autosave.stop()
        self.chat.draft_delay.stop()
        try:
            self.threads.save()
            self.persist()
        except (OSError, ValueError) as exc:
            if not confirm(self, 'Could not save session', str(exc), 'Exit anyway', True):
                event.ignore()
                return
        for h in list(self.log.handlers):
            h.close()
            self.log.removeHandler(h)
        event.accept()
