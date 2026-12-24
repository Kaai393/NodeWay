"""Conversation UI. Every send and retry goes through the active graph's Return path."""

from __future__ import annotations

from PySide6.QtCore import QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetrics, QIcon, QPainter, QPen, QPixmap, QTextCursor
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QPlainTextEdit,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .. import ASSETS, cards, media
from ..catalog import CAT
from ..chat_text import MARKS, readable
from ..conversation import alternative, content, message, selected, transcript
from ..graph import by_id, connect, incoming, make, plan
from ..providers import IMAGE_PORTS, Connection
from ..runtime import Engine, Snapshot
from ..store import atomic, dated, read_bytes
from .context import ContextView
from .icons import icon, pix
from .inspector import clipboard_image
from .theme import Tone, font
from .widgets import (
    Query,
    ask,
    box,
    btn,
    clear,
    clip,
    confirm,
    copy_text,
    divider,
    explain,
    glyph,
    gradient,
    lbl,
    popup,
    put,
    rounded_image,
    row,
    scroll,
    search,
    thumbnail,
    view_text,
    warn,
)


def initial_messages(doc):
    """Only seed a greeting when the static card → character → history path is wired."""
    for history in (n for n in doc['nodes'] if n['kind'] == 'history'):
        source = incoming(doc, history['id']).get('greeting')
        if not source:
            continue
        node = by_id(doc, source[0])
        values = {}
        if node['kind'] == 'text' and not node['dynamicPrompts']:
            return [message('assistant', node['text'])] if node['text'] else []
        if node['kind'] != 'character' or source[1] != 'greeting':
            continue
        for key, (origin, port) in incoming(doc, node['id']).items():
            src = by_id(doc, origin)
            if src['kind'] == 'read_st_card' and 'image' not in incoming(doc, origin):
                values[key] = src['stFields'].get(port, '')
            if src['kind'] == 'text' and not src['dynamicPrompts']:
                values[key] = src['text']
        count = len(cards.values('alternate_greetings', values.get('alternate_greetings', '')))
        options = [
            cards.character({**node, 'greetingIndex': i}, values)['greeting']
            for i in range(min(501, count + 1))
        ]
        choice = options[node['greetingIndex']] if node['greetingIndex'] < len(options) else options[0]
        if choice.strip():
            return [message('assistant', choice, [v for v in options if v.strip() and v != choice])]
    return []


class Stage(QFrame):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.backdrop = QPixmap(str(ASSETS / 'afterhours.jpg'))
        self.background = None
        explain(
            self,
            'Your conversation appears here. Scroll up for older messages. Right-click a message for editing, retry and branch options.',
        )

    def paintEvent(self, event):
        size = self.size()
        if size.isEmpty():
            return
        if not self.win.cfg['wallpaper']:
            p = QPainter(self)
            p.fillRect(self.rect(), QColor('#191919'))
            p.end()
            return
        if self.background is None or self.background.size() != size:
            self.background = QPixmap(size)
            self.background.fill(QColor('#171717'))
            p = QPainter(self.background)
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            ratio = max(self.width() / self.backdrop.width(), self.height() / self.backdrop.height())
            w = self.backdrop.width() * ratio
            h = self.backdrop.height() * ratio
            p.drawPixmap(
                QRectF((self.width() - w) * 0.59, (self.height() - h) / 2, w, h),
                self.backdrop,
                QRectF(self.backdrop.rect()),
            )
            p.fillRect(
                self.rect(),
                gradient(
                    0, self.height(), '#dc171717', (0.35, '#a8121212'), (0.7, '#7d111111'), '#cd121212'
                ),
            )
            p.end()
        p = QPainter(self)
        p.drawPixmap(0, 0, self.background)
        p.end()


class Avatar(QWidget):
    def __init__(self, data='', user=False):
        super().__init__()
        self.setFixedSize(40, 40)
        self.user = user
        self.picture = thumbnail(data, 42, 42, True) if data else None
        explain(
            self,
            'This is your side of the conversation.'
            if user
            else 'The connected character or assistant speaks on this side.',
        )

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(1, 1, 38, 38)
        p.setPen(QPen(QColor('#747474' if not self.user else Tone.mid), 1))
        p.setBrush(
            gradient(0, 40, '#525252', '#242424') if not self.user else gradient(0, 40, Tone.mid, Tone.deep)
        )
        p.drawEllipse(rect)
        if self.picture:
            rounded_image(p, rect.adjusted(1, 1, -1, -1), self.picture, 18)
        else:
            p.drawPixmap(10, 10, pix('person' if self.user else 'spark', '#f3f3f3', 20))
        p.end()


class Portrait(QWidget):
    def __init__(self):
        super().__init__()
        self.picture = None
        self.name = ''
        self.tags = ''
        self.setMinimumHeight(190)
        explain(
            self,
            'The portrait comes from the loaded character. It stays local unless you connect its image output to a vision request.',
        )

    def load(self, card):
        self.name = card['stFields'].get('name') or 'Untitled character'
        self.tags = card['stFields'].get('tags', '').replace(', ', '   /   ')
        self.picture = thumbnail(card['image'], 380, 450, True) if card['image'] else None
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        w, h = self.width(), self.height()
        if self.picture:
            scale = max(w / self.picture.width(), h / self.picture.height())
            sw = self.picture.width() * scale
            sh = self.picture.height() * scale
            p.drawPixmap(
                QRectF((w - sw) / 2, (h - sh) * 0.27, sw, sh), self.picture, QRectF(self.picture.rect())
            )
        else:
            p.fillRect(self.rect(), gradient(0, h, Tone.deep, '#232323'))
            p.drawPixmap((w - 68) // 2, (h - 90) // 2, pix('cards', Tone.bright, 68))
        p.fillRect(
            self.rect(),
            gradient(
                0,
                h,
                '#42000000',
                (0.21, '#00000000'),
                (0.55, '#00000000'),
                (0.87, '#e0131313'),
                '#ff202020',
            ),
        )
        p.setPen(QColor('white'))
        p.setFont(font(23, True, -0.5))
        p.drawText(
            QRect(18, h - 73, w - 32, 35), Qt.AlignLeft | Qt.AlignVCenter, clip(self.name, w - 33, 23, True)
        )
        p.setFont(font(12, False))
        p.setPen(QColor('#ddd'))
        p.drawText(
            QRect(19, h - 37, w - 34, 21),
            Qt.AlignLeft | Qt.AlignVCenter,
            clip(self.tags or 'Character card', w - 34, 12),
        )
        p.end()


class CardPanel(QFrame):
    def __init__(self, chat):
        super().__init__()
        self.chat = chat
        self.win = chat.win
        self.setObjectName('side')
        self.setFixedWidth(288)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        header = row(
            glyph('cards', Tone.bright, 19),
            lbl('Character', 'bold'),
            None,
            btn('', 'edit', self.edit, 'Edit character definitions'),
            btn('', 'open', self.load, 'Load a SillyTavern card from PNG, JSON or CHARX'),
            name='bar',
            pad=(15, 11, 9, 11),
            gap=7,
        )
        body, stack = box()
        self.portrait = Portrait()
        self.portrait.setFixedHeight(326)
        self.bio, self.bio_layout = box('', (18, 12, 17, 17), 11)
        put(stack, self.portrait, self.bio, None)
        put(layout, header, (scroll(body), 1))
        explain(
            self,
            'These details come from the Read ST Card node. Change one field without rewriting the others.',
        )

    def load(self):
        self.win.load_asset(self.chat.card['id'], True)

    def edit(self):
        self.win.inspect(self.chat.card['id'])

    def sync(self):
        card = self.chat.card
        if not card:
            return
        self.portrait.load(card)
        info = card['stFields']
        clear(self.bio_layout)
        for field, title in [('description', 'PROFILE'), ('scenario', 'SCENE')]:
            text = info.get(field, '')
            if not text:
                continue
            if self.chat.persona:
                text = text.replace('{{user}}', self.chat.persona['userName']).replace(
                    '{{char}}', self.chat.speaker
                )
            snippet = lbl(text[:300] + ('…' if len(text) > 300 else ''), '', True)
            snippet.setStyleSheet(f'color:#d8d8d8;font-size:{Tone.size}px;')
            snippet.setTextInteractionFlags(Qt.TextSelectableByMouse)
            put(self.bio_layout, lbl(title, 'kicker'), snippet, 5)
        put(
            self.bio_layout,
            divider(),
            btn(
                'Load card…',
                'open',
                self.load,
                'Choose a PNG, JSON or CHARX. Starts a new conversation if you already sent a message.',
            ),
            btn('Card definitions', 'cards', self.edit, 'Inspect all seventeen text fields.'),
        )
        if self.chat.persona:
            put(
                self.bio_layout,
                btn(
                    'Voice & greeting',
                    'person',
                    lambda: self.win.inspect(self.chat.persona['id']),
                    'Edit the wired character template, your name and opening.',
                    'flat',
                    Tone.bright,
                ),
            )


class Draft(QPlainTextEdit):
    submit = Signal()
    paste_picture = Signal()

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setTabChangesFocus(True)
        self.setObjectName('clear')
        self.setPlaceholderText('Write a message…')
        self.setMinimumHeight(54)
        self.setMaximumHeight(164)
        self.setStyleSheet(f'font-size:{Tone.size + 2}px;')
        explain(
            self,
            'Write your message here. Shift+Enter adds a new line. Paste an image to connect it to the selected model.',
        )

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter):
            modified = e.modifiers()
            if not modified & Qt.ShiftModifier and (
                self.win.cfg['sendKey'] == 'Enter' or modified & Qt.ControlModifier
            ):
                self.submit.emit()
                e.accept()
                return
        super().keyPressEvent(e)

    def insertFromMimeData(self, source):
        if source.hasImage():
            self.paste_picture.emit()
        else:
            super().insertFromMimeData(source)


class Bubble(QFrame):
    def __init__(self, chat, m, index, typing=False):
        super().__init__()
        self.chat = chat
        self.m = m
        self.index = index
        self.typing = typing
        self.user = m['role'] == 'user'
        self.setObjectName('bubble')
        border = Tone.deep if self.user else '#4b4b4b'
        c = QColor(Tone.deep)
        bg = f'rgba({c.red()},{c.green()},{c.blue()},225)' if self.user else 'rgba(43,43,43,233)'
        top = Tone.mid if self.user else '#555555'
        self.setStyleSheet(
            'QFrame#bubble{background:'
            + bg
            + '; border:1px solid '
            + border
            + '; border-top:1px solid '
            + top
            + ';border-bottom:1px solid #111; border-radius:11px;}'
        )
        layout = QVBoxLayout(self)
        layout.setSpacing(5)
        layout.setContentsMargins(15, 8, 14, 13)
        author = lbl('You' if self.user else chat.speaker, 'bold')
        author.setStyleSheet('color:' + ('#b1ecff' if self.user else Tone.bright) + ';')
        clock = lbl(m.get('time', '')[-5:], 'small')
        clock.setStyleSheet('color:' + ('#bdd4dd' if self.user else '#ababab') + ';font-size:11px;')
        head = [author, clock, None]
        if not typing:
            if len(m['variants']) > 1:
                head.extend(
                    [
                        btn('', 'prev', lambda: self.shift(-1), 'Previous version', size=13),
                        lbl(f'{m["index"] + 1} / {len(m["variants"])}', 'small'),
                        btn('', 'next', lambda: self.shift(1), 'Next version', size=13),
                    ]
                )
            if chat.win.cfg['actions']:
                head.append(
                    btn('', 'copy', lambda: self.copy(), 'Copy this version', colour='#c8d6dc', size=14)
                )
                if not self.user and index > 0:
                    head.append(
                        btn(
                            '',
                            'reload',
                            lambda: chat.retry(index),
                            'Retry using only the earlier messages. Keeps this version.',
                            colour='#c8d6dc',
                            size=15,
                        )
                    )
            head.append(
                btn(
                    '',
                    'more',
                    self.menu,
                    'Edit, quote, branch, copy or delete this message',
                    colour='#d3d3d3',
                    size=16,
                )
            )
        self.text = lbl('', '', True)
        self.text.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
        self.text.setStyleSheet(f'font-size:{Tone.size + 2}px; color:#f3f3f3;')
        self.text.setMinimumWidth(1)
        self.text.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
        self.natural = 0
        self.set_body(content(m))
        self.text.setContextMenuPolicy(Qt.CustomContextMenu)
        self.text.customContextMenuRequested.connect(self.menu)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self.menu)
        head_widget = row(*head, gap=6)
        self.heading_width = head_widget.sizeHint().width() + 37
        put(layout, head_widget, self.text)
        explain(
            self,
            'This is one message. The arrows switch saved versions; only the displayed version goes into the next request.',
        )

    def set_body(self, text):
        self.natural = 44 + max(
            (
                QFontMetrics(font(Tone.size + 2)).horizontalAdvance(line)
                for line in text[:2000].splitlines()
            ),
            default=190,
        )
        shown = text[:16000] + ('\n… Open the message menu for the full text.' if len(text) > 16000 else '')
        if not self.typing and self.chat.win.cfg['markdown'] and MARKS.search(shown):
            self.text.setTextFormat(Qt.RichText)
            self.text.setText(readable(shown))
        else:
            self.text.setTextFormat(Qt.PlainText)
            self.text.setText(shown)

    def copy(self):
        copy_text(self.text.selectedText().replace('\u200b', '') or content(self.m))
        self.chat.win.toast('Message copied.')

    def shift(self, by):
        if not self.chat.editable():
            return
        self.m['index'] = (self.m['index'] + by) % len(self.m['variants'])
        self.chat.changed(False)

    def menu(self, *_):
        if self.typing:
            return
        i = self.index
        chat = self.chat
        actions = [
            ('copy', 'Copy', self.copy),
            ('quote', 'Quote in draft', lambda: chat.quote(content(self.m))),
            ('eye', 'View full message', lambda: view_text(self, 'Message', content(self.m))),
            None,
            ('edit', 'Edit this version', lambda: chat.edit(i, False)),
            ('layers', 'Edit as new version', lambda: chat.edit(i, True)),
        ]
        if self.user:
            actions.append(('split', 'Revise in new conversation', lambda: chat.fork(i, True)))
        elif i > 0:
            actions.append(('reload', 'Retry as alternative', lambda: chat.retry(i)))
        actions.extend(
            [
                ('split', 'Fork conversation here', lambda: chat.fork(i)),
                ('editor', 'Add as Text Input', lambda: chat.to_node(content(self.m))),
                None,
                ('trash', 'Remove message', lambda: chat.remove(i)),
            ]
        )
        popup(self, actions)


class Chat(QFrame):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.card = None
        self.persona = None
        self.model_key = None
        self.speaker = 'Assistant'
        self.limit = 48
        self.bubbles = []
        self.waiting = None
        self.context_worker = None
        self.context_title = ''
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.update_stream)
        self.draft_delay = QTimer(self)
        self.draft_delay.setSingleShot(True)
        self.draft_delay.timeout.connect(self.store_draft)
        layout = QVBoxLayout(self)
        layout.setSpacing(0)
        layout.setContentsMargins(0, 0, 0, 0)
        center, self.stack = box('', 0, 0)
        self.aside = CardPanel(self)
        self.title = lbl('Conversation', 'title')
        self.title.setMinimumWidth(20)
        self.title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.dropdown = btn(
            '', 'down', self.thread_menu, 'Rename, export, copy or delete this conversation'
        )
        self.context_btn = btn(
            'Context',
            'layers',
            self.context,
            'Preview the actual request sources, including the unsent draft, without contacting a provider.',
            'flat',
        )
        self.path_btn = btn(
            'Reply path',
            'editor',
            self.path,
            'See which nodes Chat will run. Click a step to jump to it.',
            'flat',
        )
        self.info_btn = btn(
            '',
            'cards',
            self.toggle_aside,
            'Show or hide the character panel. On small displays, edit the card here.',
        )
        self.head = row(
            glyph('chat', Tone.bright, 20),
            (self.title, 1),
            self.dropdown,
            self.context_btn,
            self.path_btn,
            btn('', 'search', self.show_search, 'Search all messages • Ctrl+F'),
            btn('', 'plus', self.new_thread, 'New conversation'),
            self.info_btn,
            name='bar',
            pad=(17, 11, 12, 11),
            gap=6,
        )
        self.find = search('Find in conversation', lambda: self.render(False))
        self.match_count = lbl('', 'dim')
        self.searchbar = row(
            (self.find, 1),
            self.match_count,
            btn('', 'close', self.hide_search, 'Clear search'),
            name='sub',
            pad=(12, 8, 12, 8),
        )
        self.searchbar.hide()
        self.stage = Stage(win)
        stage_layout = QVBoxLayout(self.stage)
        stage_layout.setContentsMargins(0, 0, 0, 0)
        stage_layout.setSpacing(0)
        self.transcript, self.lines = box('', (23, 17, 23, 19), 14)
        self.area = scroll(self.transcript)
        self.area.setObjectName('transparent')
        self.area.verticalScrollBar().setSingleStep(28)
        self.area.setStyleSheet('QScrollArea{background:transparent;}')
        self.attachments, self.attached = box('', (15, 5, 15, 0), 8, True)
        self.editor = Draft(win)
        self.editor.submit.connect(self.send)
        self.editor.paste_picture.connect(lambda: self.attach(True))
        self.editor.textChanged.connect(self.draft_changed)
        self.send_btn = btn(
            'Send', 'send', self.send, 'Send the draft using the connected reply path.', 'primary', size=18
        )
        self.send_btn.setMinimumSize(100, 36)
        self.model = btn(
            'Model',
            'spark',
            self.model_menu,
            'Choose or configure a model on this workflow.',
            'flat',
            Tone.bright,
            16,
        )
        self.system = btn(
            '', 'text', self.edit_system, 'Edit the actual System input or the wired character prompt.'
        )
        self.history = btn(
            '',
            'history',
            self.history_settings,
            'Set how many recent turns reach the model and what follows them.',
        )
        self.attach_btn = btn(
            '', 'paperclip', self.attach, 'Attach pictures as workflow inputs shared across threads.'
        )
        self.key_hint = lbl('', 'small')
        composer, self.controls = box('card', (13, 10, 12, 10), 7)
        put(
            self.controls,
            self.editor,
            row(
                self.attach_btn,
                self.system,
                self.history,
                divider(True),
                self.model,
                None,
                self.key_hint,
                self.send_btn,
                gap=5,
            ),
        )
        self.composer_wrap = row((composer, 1), pad=(17, 9, 17, 16))
        self.problem, self.problem_row = box('sub', (16, 10, 16, 10), 8, True)
        put(stage_layout, (self.area, 1), self.problem, self.attachments, self.composer_wrap)
        put(self.stack, self.head, self.searchbar, (self.stage, 1))
        put(layout, row((center, 1), self.aside, gap=0))
        explain(
            self,
            'Each conversation belongs to this workflow. You can switch threads while a reply is running.',
        )

    @property
    def book(self):
        return self.win.threads

    @property
    def thread(self):
        return self.book.current

    @property
    def pending(self):
        return self.win.queue.pending(self.thread['id'])

    @property
    def request(self):
        return by_id(self.win.doc, self.model_key)

    def refresh_sources(self):
        try:
            self.route = plan(self.win.doc, True)
            self.block = ''
        except ValueError as exc:
            self.route = self.win.doc['nodes']
            self.block = str(exc)
        self.models = [n for n in self.route if n['kind'] in ('llm', 'text_completion')]
        if not any(n['id'] == self.model_key for n in self.models):
            self.model_key = self.models[-1]['id'] if self.models else None
        self.card = next((n for n in self.route if n['kind'] == 'read_st_card'), None)
        self.persona = next((n for n in self.route if n['kind'] == 'character'), None)
        self.hist = next((n for n in self.route if n['kind'] == 'history'), None)
        self.speaker = clip(
            (self.card['stFields'].get('name') if self.card else '')
            or ('Local text' if not self.models else 'Assistant'),
            132,
            Tone.size,
            True,
        )
        self.model.setText(
            clip(
                (self.request['model'] or self.win.cfg['model'] or 'Set model')
                if self.request
                else ('Local text' if not self.block else 'Connect'),
                160,
            )
        )
        self.model.setIcon(icon('spark' if self.request else 'editor', Tone.bright))
        self.model.setToolTip('Select request or provider settings · ' + self.model.text())
        self.attach_btn.setVisible(bool(self.request and self.request['kind'] == 'llm'))
        self.system.setVisible(bool(self.request))
        self.history.setVisible(bool(self.hist))
        self.key_hint.setText(self.win.cfg['sendKey'] + ' to send')
        self.info_btn.setVisible(bool(self.card))
        self.aside.sync()
        self.sync_attachments()

    def sync(self):
        self.refresh_sources()
        self.sync_thread()
        self.adapt()

    def sync_thread(self):
        self.limit = 48
        self.hide_search()
        self.editor.blockSignals(True)
        self.editor.setPlainText(self.thread['draft'])
        self.editor.moveCursor(QTextCursor.End)
        self.editor.blockSignals(False)
        self.editor.setStyleSheet(f'font-size:{Tone.size + 2}px;')
        self.update_draft_size()
        self.render()
        self.win.library.fill_threads()
        self.title.setText(self.thread['name'])
        self.title.setToolTip(self.thread['name'] + ' · ' + self.win.doc['name'])

    def resizeEvent(self, event):
        if hasattr(self, 'aside'):
            self.adapt()

    def adapt(self):
        panel = bool(self.card and self.win.cfg['avatar'] and self.width() >= 935)
        self.aside.setVisible(panel)
        if panel:
            self.aside.setFixedWidth(288 if self.width() >= 1150 else 258)
            self.aside.portrait.setFixedHeight(max(215, min(370, round(self.height() * 0.40))))
        self.adapt_bubbles()
        room = self.width() - (self.aside.width() if panel else 0)
        self.path_btn.setText('Reply path' if room > 760 else '')
        self.context_btn.setText('Context' if room > 650 else '')
        self.model.setMaximumWidth(max(72, min(room - 285, 220)))
        self.key_hint.setVisible(room > 680)
        self.title.setText(
            clip(self.thread['name'], max(105, room - (435 if room > 760 else 335)), Tone.size + 4, True)
        )

    def toggle_aside(self):
        if not self.card:
            return
        if self.width() < 935:
            self.win.inspect(self.card['id'])
            return
        self.win.cfg['avatar'] = not self.win.cfg['avatar']
        self.win.ws.save_settings()
        self.adapt()
        QTimer.singleShot(0, self.adapt_bubbles)

    def adapt_bubbles(self):
        width = self.area.viewport().width()
        for bubble in self.bubbles:
            best = max(bubble.heading_width, bubble.natural)
            available = max(218, width - 115)
            measure = max(300, round(available * (0.69 if bubble.user else 0.81)))
            bubble.setFixedWidth(min(690, available, measure, best))

    def render(self, bottom=True):
        oldpos = self.area.verticalScrollBar().value()
        self.bubbles = []
        self.waiting = None
        clear(self.lines)
        clear(self.problem_row)
        query = self.find.text().strip().casefold()
        messages = self.thread['messages']
        visible = [(i, m) for i, m in enumerate(messages) if not query or query in content(m).casefold()]
        self.match_count.setText(str(len(visible)) + ' found')
        if len(visible) > self.limit:
            put(self.lines, row(None, btn('Load older messages', 'up', self.older), None))
        if not visible:
            put(self.lines, None, glyph_center('search' if query else 'chat'))
            heading = lbl('No matching messages' if query else 'Start a conversation', 'title', True)
            heading.setAlignment(Qt.AlignCenter)
            put(self.lines, heading)
            if not query:
                summary = lbl(
                    'Select a chat workflow or connect a reply path.'
                    if self.block
                    else (
                        'Write below to try this offline text workflow.'
                        if not self.models
                        else 'Choose a model and send your first message.'
                    ),
                    'dim',
                    True,
                )
                summary.setAlignment(Qt.AlignCenter)
                put(self.lines, summary)
                put(
                    self.lines,
                    row(
                        None,
                        btn('Character', 'cards', lambda: self.win.example('chat-with-a-character')),
                        btn('Simple Chat', 'chat', lambda: self.win.example('simple-chat')),
                        btn('Local text', 'text', lambda: self.win.example('local-chat')),
                        None,
                    ),
                )
        else:
            date = visible[-1][1].get('time', '')[:10]
            if date and not query:
                from datetime import date as dt

                marker = lbl('Today' if date == dt.today().isoformat() else date, 'small')
                marker.setStyleSheet(
                    'color:#ccc; background:rgba(20,20,20,146); border:1px solid #444; border-radius:11px; padding:3px 13px; font-size:11px;'
                )
                put(self.lines, row(None, marker, None))
            for i, m in visible[-self.limit :]:
                self.add_bubble(m, i)
        job = self.pending
        if job and not query:
            temp = message('assistant', job.stream or 'Waiting for a reply…')
            self.waiting = self.add_bubble(temp, -1, True)
        put(self.lines, None)
        self.send_btn.setText('Stop' if job else 'Send')
        self.send_btn.setIcon(icon('stop' if job else 'send', '#fff', 18))
        self.send_btn.setToolTip('Stop this task' if job else 'Send via the connected reply path')
        self.send_btn.setWhatsThis(self.send_btn.toolTip())
        if self.block:
            put(
                self.problem_row,
                (lbl(self.block, 'warning', True), 1),
                btn('Connect', 'link', self.connect_menu),
            )
            self.problem.show()
        elif not job and messages and messages[-1]['role'] == 'user':
            put(
                self.problem_row,
                lbl('Last message has no reply.', 'warning', True),
                None,
                btn('Retry', 'reload', lambda: self.retry(len(messages))),
            )
            self.problem.show()
        else:
            self.problem.hide()
        self.adapt_bubbles()

        def position():
            self.adapt_bubbles()
            bar = self.area.verticalScrollBar()
            bar.setValue(bar.maximum() if bottom else oldpos)

        QTimer.singleShot(0, position)

    def add_bubble(self, m, i, typing=False):
        user = m['role'] == 'user'
        photo = self.card.get('image') if self.card and not user else ''
        avatar = Avatar(photo, user)
        bubble = Bubble(self, m, i, typing)
        self.bubbles.append(bubble)
        framed = (avatar, 0, Qt.AlignTop)
        line = row(*([None, bubble, framed] if user else [framed, bubble, None]), gap=11)
        put(self.lines, line)
        return bubble

    def update_stream(self):
        job = self.pending
        if job and self.waiting:
            self.waiting.set_body(job.stream or job.current + '…')
            self.adapt_bubbles()
            bar = self.area.verticalScrollBar()
            if bar.maximum() - bar.value() < 64:
                QTimer.singleShot(0, lambda: bar.setValue(bar.maximum()))

    def show_search(self):
        self.searchbar.show()
        self.find.setFocus()
        self.find.selectAll()

    def hide_search(self):
        self.searchbar.hide()
        self.find.clear()

    def older(self):
        self.limit += 48
        self.render(False)

    def update_draft_size(self):
        lines = int(self.editor.document().size().height())
        self.editor.setFixedHeight(max(58, min(150, lines * (Tone.size + 7) + 16)))

    def draft_changed(self):
        self.thread['draft'] = self.editor.toPlainText()
        self.draft_delay.start(600)
        self.update_draft_size()

    def store_draft(self):
        self.book.save()
        self.win.library.fill_threads()

    def editable(self):
        if self.pending:
            self.win.toast('Stop the pending reply before editing this thread.')
            return False
        return True

    def changed(self, bottom=True):
        self.book.save()
        self.render(bottom)
        self.win.library.fill_threads()

    def switch(self, key):
        if self.book.find(key):
            self.book.active = key
            self.book.save()
            self.sync_thread()
            self.editor.setFocus()

    def new_thread(self):
        self.book.add('New conversation', initial_messages(self.win.doc))
        self.switch(self.book.active)

    def thread_menu(self):
        items = [
            ('plus', 'New conversation', self.new_thread),
            ('edit', 'Rename…', self.rename),
            ('copy', 'Copy conversation', lambda: copy_text(transcript(self.win.doc['name'], self.thread))),
            ('download', 'Export Markdown', self.export),
            None,
            ('trash', 'Delete conversation', self.delete_thread),
        ]
        if len(self.book.items) > 1:
            items.insert(
                1,
                (
                    'history',
                    'Switch to',
                    [('chat', t['name'], lambda k=t['id']: self.switch(k)) for t in self.book.items],
                ),
            )
        popup(self, items)

    def rename(self):
        name = ask(self, 'Rename conversation', 'Conversation name', self.thread['name'])
        if name:
            self.thread['name'] = name
            self.book.save()
            self.sync_thread()

    def export(self):
        path = self.win.ws.home / 'exports' / dated('Chat', 'md')
        atomic(path, transcript(self.win.doc['name'], self.thread).encode())
        self.win.toast('Saved exports/' + path.name)

    def delete_thread(self):
        if not self.editable():
            return
        if confirm(
            self,
            'Delete conversation',
            'Permanently remove this thread, all its versions and its draft?',
            'Delete',
            True,
        ):
            self.book.remove(self.thread['id'])
            if not self.book.current:
                self.new_thread()
            else:
                self.switch(self.book.active)

    def edit(self, index, version):
        if not self.editable():
            return
        m = self.thread['messages'][index]
        text = ask(
            self, 'New version' if version else 'Edit message', 'Edit the selected text', content(m), True
        )
        if text and text.strip():
            if version:
                alternative(m, text)
            else:
                m['variants'][m['index']] = text
            self.changed(False)

    def remove(self, index):
        if self.editable() and confirm(
            self, 'Remove message', 'Delete this message and all of its versions?', 'Delete', True
        ):
            self.thread['messages'].pop(index)
            self.changed(False)

    def fork(self, index, revise=False):
        source = self.thread
        prefix = source['messages'][: index if revise else index + 1]
        copy = self.book.add(source['name'][:155] + (' · revision' if revise else ' · branch'), prefix)
        if revise:
            copy['draft'] = content(source['messages'][index])
        self.switch(copy['id'])

    def quote(self, text):
        self.editor.insertPlainText('\n'.join('> ' + line for line in text.splitlines()) + '\n\n')
        self.editor.setFocus()

    def to_node(self, text):
        node = make(
            'text',
            0,
            min((n['y'] for n in self.win.doc['nodes']), default=300) - 300,
            'From Chat',
            text=text,
        )
        if self.win.change(lambda d: d['nodes'].append(node)):
            self.win.focus_node(node['id'])

    def send(self):
        if self.pending:
            self.win.queue.cancel(self.pending)
            return
        if self.block:
            self.connect_menu()
            return
        text = self.editor.toPlainText()
        if not text.strip():
            self.editor.setFocus()
            self.win.toast('Write a message before sending.')
            return
        if self.win.submit(text=text):
            self.editor.clear()
            self.hide_search()
            self.render()
            self.editor.setFocus()

    def retry(self, index):
        if self.editable() and self.win.submit(retry=index):
            self.render()

    def model_menu(self):
        if not self.request:
            self.connect_menu()
            return
        items = [
            ('sliders', 'Request settings', lambda: self.win.inspect(self.model_key)),
            ('key', 'API settings', lambda: self.win.settings(True)),
            ('link', 'Connect / repair path', self.connect_menu),
        ]
        if len(self.models) > 1:
            items.insert(
                0,
                (
                    'spark',
                    'Active request',
                    [
                        (
                            'check' if n == self.request else 'spark',
                            n['label'],
                            lambda k=n['id']: self.choose_model(k),
                        )
                        for n in self.models
                    ],
                ),
            )
        popup(self, items)

    def choose_model(self, key):
        self.model_key = key
        self.refresh_sources()

    def connect_menu(self):
        choices = [
            ('chat', 'Simple Chat', lambda: self.win.example('simple-chat')),
            ('cards', 'Chat with a Character', lambda: self.win.example('chat-with-a-character')),
            ('text', 'Local text • offline', lambda: self.win.example('local-chat')),
            None,
        ]
        for n in self.win.doc['nodes']:
            if n['kind'] == 'llm':
                choices.append(('link', 'Connect ' + n['label'], lambda key=n['id']: self.repair(key)))
        choices += [
            ('plus', 'Add chat path to this workflow', lambda: self.repair(None)),
            ('editor', 'Open Editor', lambda: self.win.go(2)),
            ('key', 'API settings', lambda: self.win.settings(True)),
        ]
        popup(self, choices)

    def repair(self, key):
        if not confirm(
            self,
            'Connect reply path',
            'Connect Chat History to this model and its reply to Return? This replaces wires on those two inputs only.',
        ):
            return

        def build(d):
            bottom = max((n['y'] + max(650, n['cardHeight']) for n in d['nodes']), default=0)
            request = by_id(d, key)
            if not request:
                request = make('llm', 360, bottom)
                d['nodes'].append(request)

            def find(kind, x):
                node = next((n for n in d['nodes'] if n['kind'] == kind), None)
                if not node:
                    node = make(kind, x, bottom)
                    d['nodes'].append(node)
                return node['id']

            history = find('history', 0)
            answer = find('return', 720)
            connect(d, history, 'history', request['id'], 'history')
            connect(d, request['id'], 'reply', answer, 'text')
            plan(d, True)

        self.win.change(build)

    def edit_system(self):
        if not self.request:
            return
        src = incoming(self.win.doc, self.model_key).get('system')
        self.win.inspect(src[0] if src else self.model_key)

    def history_settings(self):
        if self.hist:
            self.win.inspect(self.hist['id'])

    def path(self):
        if self.block:
            self.connect_menu()
            return
        popup(
            self,
            [
                (
                    CAT[n['kind']].icon,
                    f'{i + 1:02d}    {n["label"]}',
                    lambda k=n['id']: self.win.focus_node(k),
                )
                for i, n in enumerate(self.route)
            ],
        )

    def context(self):
        if self.context_worker:
            return
        if self.block:
            warn(self, self.block)
            return
        turns = selected(self.thread['messages'])
        draft = self.thread['draft']
        if draft.strip():
            turns.append({'role': 'user', 'content': draft})
        snapshot = Snapshot(self.win.doc, turns, Connection.current(self.win.ws), True)
        ws = self.win.ws
        self.context_title = self.thread['name']
        self.context_btn.setEnabled(False)
        self.context_path = '   →   '.join(n['label'] for n in self.route)
        self.context_count = len(turns)
        self.context_worker = Query(lambda: Engine(ws, snapshot).run(preview=True))
        self.context_worker.ready.connect(self.got_context)
        self.context_worker.start()

    def got_context(self, result, error):
        self.context_worker = None
        self.context_btn.setEnabled(True)
        if error:
            warn(self, error)
            return
        dialog = ContextView(self, self.context_title, self.context_path, self.context_count, result)
        dialog.exec()

    def sync_attachments(self):
        clear(self.attached)
        self.attachments.hide()
        if not self.request or self.request['kind'] != 'llm':
            return
        sources = incoming(self.win.doc, self.model_key)
        for slot in IMAGE_PORTS:
            if slot not in sources:
                continue
            key, port = sources[slot]
            node = by_id(self.win.doc, key)
            b = btn(
                clip(node['label'], 90),
                'image',
                lambda k=key: self.win.focus_node(k),
                'Shared with all conversations. Show its source.',
                'flat',
            )
            data = self.win.outputs.get(key, {}).get(port) or node.get('image')
            if self.width() < 1024:
                b.setText('')
            if data:
                b.setIcon(QIcon(thumbnail(data, 24, 24, True)))
                b.setIconSize(QSize(24, 24))
            put(
                self.attached,
                b,
                btn(
                    '',
                    'close',
                    lambda s=slot: self.detach(s),
                    'Disconnect for all conversations. Keeps the source node.',
                    size=13,
                ),
            )
            self.attachments.show()
        put(self.attached, None)

    def attach(self, paste=False):
        if not self.request or self.request['kind'] != 'llm':
            self.win.toast('Choose a vision-capable Chat model to attach images.')
            return
        if paste:
            images = [clipboard_image()]
        else:
            paths, _ = QFileDialog.getOpenFileNames(
                self, 'Attach shared images', '', 'Images (*.png *.jpg *.jpeg *.webp *.bmp)'
            )
            if not paths:
                return
            if len(paths) > 5:
                raise ValueError('Choose at most five images.')
            images = [media.pack(read_bytes(path, 13_000_000)) for path in paths]

        def add(d):
            req = by_id(d, self.model_key)
            for data in images:
                media.open_image(media.unpack(data))
                slot = next((s for s in IMAGE_PORTS if s not in incoming(d, req['id'])), None)
                if not slot:
                    raise ValueError('All five sockets are in use. Disconnect an image first.')
                i = IMAGE_PORTS.index(slot)
                req['imageCount'] = max(req['imageCount'], i + 1)
                src = make(
                    'image',
                    req['x'] - 350,
                    req['y'] + 540 + 315 * i,
                    'Attachment ' + str(i + 1),
                    image=data,
                )
                d['nodes'].append(src)
                connect(d, src['id'], 'image', req['id'], slot)

        if self.win.change(add):
            self.win.toast('Image wires are shared across threads until disconnected.')

    def detach(self, slot):
        self.win.change(
            lambda d: d.update(
                links=[e for e in d['links'] if not (e['to'] == self.model_key and e['input'] == slot)]
            )
        )


def glyph_center(symbol):
    return row(None, glyph(symbol, Tone.bright, 36), None)
