"""The node inspector and Lite UI share the catalog and the same working values."""

from __future__ import annotations

from copy import deepcopy

from PySide6.QtCore import QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QHeaderView,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QSlider,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from .. import banks, cards, media
from ..catalog import CARD, CAT, GRADES, GROUPS, MODELS, defaults, port_title
from ..graph import by_id, incoming, uid
from ..providers import Connection, Service, unescape
from ..store import MIB, atomic, dump, read_bytes
from .theme import Tone
from .widgets import (
    Query,
    Sheet,
    box,
    btn,
    clear,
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
    thumbnail,
    warn,
)


def escaped(s):
    return s.replace('\\', '\\\\').replace('\n', '\\n').replace('\r', '\\r').replace('\t', '\\t')


def choose_image(parent, card=False):
    path, _ = QFileDialog.getOpenFileName(
        parent,
        'Load character card' if card else 'Choose picture',
        '',
        'Character cards (*.png *.json *.charx)'
        if card
        else 'Images (*.png *.jpg *.jpeg *.webp *.bmp *.gif)',
    )
    if not path:
        return
    raw = read_bytes(path, 13_000_000)
    if card:
        return cards.read(raw)
    media.open_image(raw)
    return media.pack(raw)


def clipboard_image():
    image = QApplication.clipboard().image()
    if image.isNull():
        raise ValueError('Copy a picture to the clipboard first.')
    from PySide6.QtCore import QBuffer, QIODevice

    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    if not image.save(buf, 'PNG'):
        raise ValueError('Could not read the clipboard image.')
    return media.pack(bytes(buf.data()))


def text_file(parent):
    path, _ = QFileDialog.getOpenFileName(
        parent,
        'Copy a UTF-8 file into this workflow',
        '',
        'Text (*.txt *.md *.csv *.json *.xml *.yaml *.yml);;All files (*)',
    )
    if path:
        return read_bytes(path, 8 * MIB).decode('utf-8-sig')


def export_card(parent, fields, portrait, as_png):
    suffix = 'png' if as_png else 'json'
    path, _ = QFileDialog.getSaveFileName(
        parent, 'Export character', 'Character.' + suffix, suffix.upper() + ' (*.' + suffix + ')'
    )
    if path:
        if as_png:
            atomic(path, media.unpack(cards.write(portrait, fields)))
        else:
            dump(path, cards.definition(fields))


class OrderTable(QFrame):
    def __init__(self, entries):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(['Input ID', 'Before', 'After'])
        self.table.setMinimumHeight(155)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        for r in entries:
            self.add(r)
        put(
            layout,
            self.table,
            row(
                btn('Row', 'plus', self.add),
                btn('', 'up', lambda: self.move(-1), 'Move row up'),
                btn('', 'down', lambda: self.move(1), 'Move row down'),
                btn('', 'trash', self.remove, 'Remove this input'),
                None,
                lbl(r'\n = line break', 'small'),
            ),
        )

    def add(self, r=None):
        i = self.table.rowCount()
        self.table.insertRow(i)
        if r is None:
            ids = {self.table.item(j, 0).text() for j in range(i)}
            name = next((s for s in 'abcdefghijklmnopqrstuvwxyz' if s not in ids), 'in' + uid()[:5])
            r = {'id': name, 'prefix': '', 'postfix': ''}
        for j, key in enumerate(('id', 'prefix', 'postfix')):
            self.table.setItem(i, j, QTableWidgetItem(escaped(r[key])))
        self.table.setCurrentCell(i, 0)

    def remove(self):
        if self.table.rowCount() > 1 and self.table.currentRow() >= 0:
            self.table.removeRow(self.table.currentRow())

    def move(self, by):
        i = self.table.currentRow()
        dst = i + by
        if min(i, dst) < 0 or dst >= self.table.rowCount():
            return
        for j in range(3):
            a = self.table.takeItem(i, j)
            b = self.table.takeItem(dst, j)
            self.table.setItem(dst, j, a)
            self.table.setItem(i, j, b)
        self.table.setCurrentCell(dst, 0)

    def value(self):
        return [
            {
                key: unescape(self.table.item(i, j).text())
                for j, key in enumerate(('id', 'prefix', 'postfix'))
            }
            for i in range(self.table.rowCount())
        ]


class SizePicker(Sheet):
    def __init__(self, parent):
        super().__init__(parent, 'Image size', 'size', 650, 625)
        self.filter = combo(['All shapes', 'Landscape', 'Portrait', 'Square'])
        self.filter.currentTextChanged.connect(self.fill)
        self.grid = QListWidget()
        self.grid.setViewMode(QListWidget.IconMode)
        self.grid.setResizeMode(QListWidget.Adjust)
        self.grid.setMovement(QListWidget.Static)
        self.grid.setIconSize(QSize(92, 64))
        self.grid.setGridSize(QSize(132, 108))
        self.grid.setMinimumHeight(330)
        self.grid.itemDoubleClicked.connect(self.accept)
        self.note = lbl('', 'small', True)
        self.grid.currentItemChanged.connect(self.describe)
        self.form.setAlignment(Qt.AlignmentFlag(0))
        put(
            self.form,
            row(lbl('1 MP · shape library', 'bold'), None, self.filter),
            (self.grid, 1),
            self.note,
        )
        self.fill()
        self.actions('Use size')

    def fill(self, *_):
        self.grid.clear()
        native = [
            (1024, 1024),
            (1088, 960),
            (1152, 896),
            (1216, 832),
            (1280, 832),
            (1344, 768),
            (1408, 704),
            (1472, 704),
            (1536, 640),
            (1152, 864),
            (1184, 864),
            (1248, 832),
            (1280, 800),
            (1360, 768),
            (1376, 768),
            (1440, 720),
            (1536, 672),
            (1584, 672),
        ]
        for w, h in native + [(y, x) for x, y in native[1:]]:
            if self.filter.currentIndex() not in (0, 1 if w > h else 2 if w < h else 3):
                continue
            canvas = QPixmap(92, 64)
            canvas.fill(Qt.transparent)
            p = QPainter(canvas)
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(QPen(QColor(Tone.bright), 1.25))
            p.setBrush(QColor(Tone.deep))
            scale = min(82 / w, 58 / h)
            p.drawRoundedRect(QRectF(46 - w * scale / 2, 32 - h * scale / 2, w * scale, h * scale), 3, 3)
            p.end()
            item = QListWidgetItem(QIcon(canvas), f'{w} × {h}')
            item.setData(Qt.UserRole, (w, h))
            self.grid.addItem(item)
        self.grid.setCurrentRow(0)

    def describe(self, item):
        if item:
            self.choice = item.data(Qt.UserRole)
            w, h = self.choice
            self.note.setText(
                f'Native {w} × {h}    /    AI Horde {64 * ((w + 32) // 64)} × {64 * ((h + 32) // 64)}  ·  aligned to 64 px'
            )


class Inspector(Sheet):
    def __init__(self, win, key):
        self.win = win
        self.node = by_id(win.doc, key)
        self.kind = self.node['kind']
        self.spec = CAT[self.kind]
        super().__init__(win, self.spec.title, self.spec.icon, 635, 815)
        self.inputs = incoming(win.doc, key)
        self.controls = {}
        self.readers = {}
        self.bank_target = None
        self.worker = None
        self.picture = self.node.get('image', '')
        self.fields = deepcopy(self.node.get('stFields', {}))
        self.preview_timer = QTimer(self)
        self.preview_timer.setSingleShot(True)
        self.preview_timer.timeout.connect(self.update_grade)
        self.build(self.node)
        self.actions(
            'Apply',
            'Cancel',
            [
                btn(
                    'Defaults',
                    'reload',
                    self.defaults,
                    'Reset the settings in this dialog. Inputs stay intact.',
                    'flat',
                )
            ],
            self.apply,
        )

    def defaults(self):
        if not confirm(
            self,
            'Restore settings',
            'Use the factory settings for this node? Loaded pictures, card definitions and source text stay intact.',
        ):
            return
        self.flush_field()
        kept = {
            k: self.readers[k]()
            for k in ('image', 'stFields', 'text', 'entries', 'tags', 'imageCount')
            if k in self.readers
        }
        self.build({**self.node, **defaults(self.kind), **kept})

    def build(self, n):
        self.preview_timer.stop()
        clear(self.form)
        self.controls = {}
        self.readers = {}
        self.name = QLineEdit(n['label'])
        self.name.setMaxLength(180)
        self.lite = QCheckBox('Show in Lite')
        self.lite.setChecked(n['lite'])
        put(self.form, lbl(self.spec.help, 'dim', True), row((self.name, 1), self.lite), divider())
        if self.inputs:
            sources = ', '.join(port_title(s) for s in self.inputs)
            put(self.form, lbl('Wired inputs take priority: ' + sources, 'hint', True))
        if self.kind == 'read_text':
            put(self.form, row(btn('Choose file', 'open', self.load_text), None))
        if self.kind in ('llm', 'text_completion'):
            put(
                self.form,
                row(
                    btn('Get model IDs', 'reload', lambda: self.query('models')),
                    lbl('Uses the API base from Settings.', 'small', True),
                    None,
                ),
            )
        if self.kind in MODELS:
            self.status_label = lbl(MODELS[self.kind], 'hint', True)
            put(
                self.form,
                row(
                    btn('Check workers', 'pulse', lambda: self.query('workers')),
                    btn('Fetch samplers', 'reload', lambda: self.query('samplers')),
                    None,
                ),
                self.status_label,
            )
        if self.kind == 'size' or self.kind in MODELS:
            put(
                self.form,
                row(
                    btn('Size library', 'size', self.choose_size),
                    btn('Swap dimensions', 'swap', self.swap),
                    None,
                ),
            )
        if self.kind == 'postprocessing':
            self.grade_header()
        if self.kind == 'character':
            put(
                self.form,
                lbl(
                    'Insert a field and connect its matching input. Use {{char}} and {{user}} for display names. Only include private notes if you intend to share them. Greeting and post have separate wires.',
                    'small',
                    True,
                ),
            )
        for f in self.spec.fields:
            self.add_field(f, n[f.key])
            if self.kind == 'character' and f.key == 'pattern':
                put(
                    self.form,
                    row(
                        btn('Insert field', 'braces', self.insert_slot),
                        None,
                        lbl('A check means the field is wired.', 'small', True),
                    ),
                )
        if self.kind == 'postprocessing':
            self.update_grade()
        if self.kind == 'lora':
            put(
                self.form,
                lbl(
                    'Only the name, strengths and version flag go to AI Horde. Trigger words are appended to your positive prompt.',
                    'dim',
                    True,
                ),
            )
        if self.win.outputs.get(n['id']):
            put(
                self.form,
                divider(),
                btn('Inspect last result', 'eye', lambda: self.win.show_result(n['id'])),
            )
        elif not self.spec.fields:
            put(self.form, lbl('No result yet. Connect a source and run the workflow.', 'dim', True))
        self.area.verticalScrollBar().setValue(0)

    def add_field(self, f, v):
        key = f.key
        style = f.style
        if style == 'check':
            w = QCheckBox(f.title)
            w.setChecked(v)
            read = w.isChecked
            part = w
        elif style == 'area':
            w = QPlainTextEdit()
            w.setPlainText(v)
            read = w.toPlainText
            w.setMinimumHeight(178 if key in ('text', 'pattern', 'system') else 84)
            w.setTabChangesFocus(True)
            part = box('', 0, 6)
            put(part[1], lbl(f.title, 'bold'), w)
            part = part[0]
        elif style == 'rows':
            w = OrderTable(v)
            read = w.value
            part = w
            put(self.form, lbl(f.title, 'bold'))
        elif style == 'card':
            self.card_index = None
            self.card_choice = combo(CARD.values())
            self.definition = QPlainTextEdit()
            self.definition.setMinimumHeight(155)
            self.card_choice.currentIndexChanged.connect(self.show_field)
            self.show_field(0)
            part, layout = box('section', 12, 8)
            put(
                layout,
                row(lbl('Definitions', 'bold'), (self.card_choice, 1)),
                self.definition,
                lbl(
                    'One greeting per line or a JSON string array. Separate tags with commas. Book and extensions are JSON objects.',
                    'small',
                    True,
                ),
                row(
                    btn('Export JSON', 'download', lambda: self.export(False)),
                    btn('Export PNG', 'cards', lambda: self.export(True)),
                    None,
                ),
            )
            w = self.definition
            read = self.flush_field
        elif style == 'picture':
            self.photo = lbl()
            self.photo.setAlignment(Qt.AlignCenter)
            self.photo.setFixedHeight(126)
            self.dimensions = lbl('', 'small')
            self.update_image()
            part, layout = box('section', 10, 8)
            actions = [
                btn('Picture', 'image', self.load_picture),
                btn('Paste', 'paperclip', self.paste_picture),
                btn('', 'trash', self.remove_picture, 'Clear the local picture'),
            ]
            if self.kind in ('read_st_card', 'write_st_card'):
                actions.insert(0, btn('Load card', 'cards', self.load_card, style='primary'))
            put(layout, self.photo, row(*actions, None, self.dimensions))
            w = self.photo

            def read():
                return self.picture
        elif style == 'slider':
            w = QSlider(Qt.Horizontal)
            w.setRange(int(f.low), int(f.high))
            w.setValue(v)
            read = w.value
            number = lbl(str(v), 'small')
            number.setFixedWidth(37)
            title = lbl(f.title)
            title.setFixedWidth(125)
            w.valueChanged.connect(
                lambda value: (number.setText(str(value)), self.preview_timer.start(120))
            )
            part = row(title, (w, 1), number)
        else:
            tail = []
            if style == 'pick':
                w = combo(f.choices, v)

                def read():
                    return f.choices[w.currentIndex()]
            elif style == 'bank':
                w = combo(banks.banks(self.win.ws.wild), v, editable=True)
                read = w.currentText
                tail = [btn('', 'tree', self.manager, 'Apply and open this bank in Wildcards')]
            elif style == 'number':
                w = QDoubleSpinBox() if isinstance(f.default, float) else QSpinBox()
                w.setRange(f.low, f.high)
                w.setValue(v)
                read = w.value
                if isinstance(f.default, float):
                    w.setSingleStep(0.1)
                    w.setDecimals(2)
            else:
                val = escaped(v) if style == 'escaped' else ', '.join(v) if style == 'tags' else v
                w = QLineEdit(str(val))
                w.setMaxLength(100000)
                if key == 'model':
                    w.setPlaceholderText(self.win.cfg['model'])
                if key == 'sampler':
                    w.setPlaceholderText('er_sde')
                if style == 'escaped':

                    def read():
                        return unescape(w.text())
                elif style == 'tags':

                    def read():
                        return [s.strip() for s in w.text().split(',') if s.strip()]
                else:
                    read = w.text
            caption = lbl(f.title, '', True)
            caption.setFixedWidth(210)
            part = row(caption, (w, 1), *tail)
        self.controls[key] = w
        self.readers[key] = read
        explain(w, f.hint or f.title)
        put(self.form, part)
        if f.hint:
            put(self.form, lbl(f.hint, 'small', True))

    def insert_slot(self):
        target = self.controls['pattern']

        def add(key):
            target.insertPlainText('{' + key + '}')
            target.setFocus()

        popup(
            self,
            [
                ('check' if key in self.inputs else 'plus', name + '   {' + key + '}', lambda k=key: add(k))
                for key, name in CARD.items()
            ],
        )

    def load_text(self):
        value = text_file(self)
        if value is not None:
            self.controls['text'].setPlainText(value)

    def query(self, action):
        if self.worker:
            return
        from threading import Event

        config = Connection.current(self.win.ws)
        self.action = action
        kind = self.kind

        def task():
            with Service(config, Event()) as client:
                return client.workers(MODELS[kind]) if action == 'workers' else getattr(client, action)()

        self.worker = Query(task)
        self.worker.ready.connect(self.got_query)
        self.worker.start()
        self.setWindowTitle('Checking service…')

    def got_query(self, data, error):
        self.worker = None
        if not self.isVisible():
            return
        self.setWindowTitle(self.spec.title)
        if error:
            warn(self, error)
            return
        if self.action == 'workers':
            self.status_label.setText(f'{data} workers reported for {MODELS[self.kind]}')
            return
        if not data:
            warn(self, 'No choices were returned. You can still enter an ID by hand.')
            return
        target = self.controls['model' if self.action == 'models' else 'sampler']
        popup(
            self,
            [('', name, lambda name=name: target.setText(name)) for name in data[:500]],
            target.mapToGlobal(target.rect().bottomLeft()),
        )

    def manager(self):
        self.bank_target = self.readers['bank']()
        self.apply()

    def update_image(self):
        if self.picture:
            pic = media.open_image(media.unpack(self.picture))
            self.photo.setPixmap(thumbnail(self.picture, 390, 124))
            self.dimensions.setText(f'{pic.width} × {pic.height}')
        else:
            self.photo.setText('No picture selected')
            self.dimensions.clear()

    def paste_picture(self):
        self.picture = clipboard_image()
        self.update_image()

    def remove_picture(self):
        self.picture = ''
        self.update_image()

    def load_picture(self):
        value = choose_image(self)
        if value:
            self.picture = value
            self.update_image()

    def load_card(self):
        data = choose_image(self, True)
        if data:
            self.fields = data['stFields']
            self.picture = data['image']
            self.update_image()
            self.card_index = None
            self.card_choice.setCurrentIndex(0)
            self.show_field(0)
            self.name.setFocus()

    def flush_field(self):
        if 'stFields' in self.node and self.card_index is not None:
            self.fields[list(CARD)[self.card_index]] = self.definition.toPlainText()
        return self.fields

    def show_field(self, index):
        self.flush_field()
        self.card_index = index
        self.definition.setPlainText(self.fields.get(list(CARD)[index], ''))

    def export(self, png):
        export_card(self, self.flush_field(), self.picture, png)

    def choose_size(self):
        picker = SizePicker(self)
        if picker.exec():
            for key, value in zip(('width', 'height'), picker.choice):
                self.controls[key].setValue(value)

    def swap(self):
        a, b = self.controls['width'], self.controls['height']
        w = a.value()
        a.setValue(b.value())
        b.setValue(w)

    def grade_header(self):
        self.source = ''
        if 'image' in self.inputs:
            key, port = self.inputs['image']
            self.source = self.win.outputs.get(key, {}).get(port) or by_id(self.win.doc, key).get(
                'image', ''
            )
        self.grade_photo = lbl('Run upstream steps or connect an Image Input for a preview.', 'dim', True)
        self.grade_photo.setAlignment(Qt.AlignCenter)
        self.grade_photo.setFixedHeight(180)
        self.original = QCheckBox('Show original')
        self.original.toggled.connect(lambda: self.preview_timer.start(0))
        self.preset = combo(['Custom', 'Neutral', 'Silver screen', 'After hours', 'Porcelain'])
        self.preset.currentIndexChanged.connect(self.set_grade)
        put(self.form, self.grade_photo, row(self.original, None, self.preset))

    def set_grade(self, index):
        if not index:
            return
        presets = [
            {},
            {},
            dict(contrast=28, saturation=-100, hdr=18),
            dict(vibrance=32, bloom=44, temperature=-22, shadows=14),
            dict(brightness=12, bloom=18, sharpness=-20, temperature=15, saturation=-15),
        ]
        for key in GRADES:
            self.controls[key].setValue(presets[index].get(key, 0))

    def update_grade(self):
        if not self.source:
            return
        values = {} if self.original.isChecked() else {k: fn() for k, fn in self.readers.items()}
        data = media.grade(self.source, values, preview=460)
        self.grade_photo.setPixmap(thumbnail(data, 440, 180))

    def apply(self):
        try:
            changes = {k: fn() for k, fn in self.readers.items()}
            changes.update(label=self.name.text().strip() or self.spec.title, lite=self.lite.isChecked())
            if 'stFields' in changes:
                cards.definition(changes['stFields'])
            if 'bank' in changes and changes['bank']:
                banks.relative(changes['bank'])
            if not self.win.set_node(self.node['id'], changes) and changes != {
                k: self.node[k] for k in changes
            }:
                return
        except (ValueError, TypeError) as exc:
            warn(self, str(exc))
            return
        self.accept()


class Lite(QFrame):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.outer = QVBoxLayout(self)
        self.outer.setContentsMargins(0, 0, 0, 0)
        self.outer.setSpacing(0)
        self.title = lbl('', 'title')
        self.counter = lbl('', 'small')
        self.split = QSplitter()
        self.split.setHandleWidth(4)
        self.groups = []
        for name in ['INPUTS & SETTINGS', 'RESULTS']:
            pane, layout = box('', (14, 15, 14, 16), 12)
            area = scroll(pane)
            self.split.addWidget(area)
            self.groups.append(layout)
        self.split.setSizes([520, 480])
        bar = row(
            glyph('lite'),
            (self.title, 1),
            self.counter,
            btn('Editor', 'editor', lambda: self.win.go(2), 'Edit which nodes appear here.'),
            btn('Run', 'play', self.win.run, 'Run this workflow • Ctrl+Enter', 'primary'),
            name='bar',
            pad=(16, 12, 16, 12),
            gap=10,
        )
        put(self.outer, bar, (self.split, 1))
        explain(
            self, 'Lite shows just the controls you chose. Every change edits the same nodes as the Editor.'
        )

    def resizeEvent(self, event):
        self.split.setOrientation(Qt.Vertical if self.width() < 740 else Qt.Horizontal)
        self.counter.setVisible(self.width() >= 720)
        self.title.setText(clip(self.win.doc['name'], max(self.width() - 420, 135), Tone.size + 4, True))

    def sync(self, results_only=False):
        inputs, outputs = self.groups
        if not results_only:
            clear(inputs)
            put(inputs, lbl('INPUTS & SETTINGS', 'kicker'))
        clear(outputs)
        put(outputs, lbl('RESULTS', 'kicker'))
        nodes = [n for n in self.win.doc['nodes'] if n['lite']]
        self.title.setText(clip(self.win.doc['name'], max(self.width() - 420, 135), Tone.size + 4, True))
        self.counter.setText(f'{len(nodes)} visible nodes')
        for n in nodes:
            k = n['kind']
            key = n['id']
            spec = CAT[k]
            if spec.fields and not results_only:
                self.input_card(n, inputs)
            if (
                not spec.fields
                or k
                in (
                    'read_st_card',
                    'write_st_card',
                    'llm',
                    'text_completion',
                    'postprocessing',
                    *MODELS,
                    'wildcards_read',
                    'wildcards_write',
                    'xml',
                )
                or key in self.win.outputs
            ):
                self.output_card(n, outputs)
        if not results_only:
            if inputs.count() == 1:
                put(
                    inputs, lbl('Use Editor to add inputs or enable “Show in Lite” on a node.', 'dim', True)
                )
            put(inputs, None)
        if outputs.count() == 1:
            put(outputs, lbl('Run the workflow to see results here.', 'dim', True))
        put(outputs, None)

    def shell(self, n, layout, action=True):
        spec = CAT[n['kind']]
        key = n['id']
        card, inside = box('card', 13, 10)
        name = lbl(clip(n['label'], 234, Tone.size, True), 'bold')
        name.setToolTip(spec.help)
        put(
            inside,
            row(
                glyph(spec.icon, GROUPS[spec.group][1], 18),
                (name, 1),
                btn(
                    '',
                    'sliders' if action else 'eye',
                    lambda: self.win.inspect(key) if action else self.win.show_result(key),
                    'Edit this node' if action else 'Inspect the full output',
                ),
            ),
        )
        put(layout, card)
        explain(card, spec.help)
        return inside

    def input_card(self, n, layout):
        inside = self.shell(n, layout)
        k = n['kind']
        key = n['id']

        def edit():
            self.win.inspect(key)

        if k in ('text', 'read_text'):
            field = QPlainTextEdit()
            field.setPlainText(n['text'])
            field.setMinimumHeight(108)
            field.setMaximumHeight(200)
            field.textChanged.connect(
                lambda: self.win.set_node(key, {'text': field.toPlainText()}, inline=True)
            )

            def load():
                value = text_file(self)
                if value is not None:
                    field.setPlainText(value)

            put(
                inside,
                field,
                row(
                    lbl(
                        'Dynamic · ' + (n['bank'] or 'root') if n['dynamicPrompts'] else 'Literal text',
                        'small',
                    ),
                    None,
                    btn('Choose file', 'open', load, style='flat')
                    if k == 'read_text'
                    else btn('Options', 'sliders', edit, style='flat'),
                ),
            )
        elif k in ('read_st_card', 'write_st_card', 'image'):
            mini = lbl('No picture', 'small')
            if n['image']:
                mini.setPixmap(thumbnail(n['image'], 114, 112))
            part, actions = box('', 0, 6)
            if k == 'image':
                put(
                    actions,
                    btn('Choose picture', 'open', lambda: self.win.load_asset(key, False)),
                    btn('Paste', 'paperclip', lambda: self.win.set_node(key, {'image': clipboard_image()})),
                )
            else:
                put(
                    actions,
                    lbl(clip(n['stFields'].get('name', '') or 'No name', 158), 'accent'),
                    btn('Load card', 'cards', lambda: self.win.load_asset(key, True)),
                    btn('Definitions', 'edit', edit),
                )
            put(inside, row(mini, None, part))
        elif k in ('llm', 'text_completion'):
            put(
                inside,
                row(
                    (lbl(n['model'] or self.win.cfg['model'] or 'Choose a model', 'accent', True), 1),
                    btn('Settings', 'sliders', edit),
                ),
                lbl(
                    f'{n["maxTokens"] or "Default"} output tokens  •  '
                    + ('Streaming' if n.get('stream') else 'Single response'),
                    'small',
                ),
            )
        elif k.startswith('wildcards_'):
            put(
                inside,
                row(
                    lbl(n['bank'] or 'wildcards', 'dim'),
                    None,
                    btn('Open manager', 'tree', lambda: self.win.show_bank(n['bank'])),
                ),
            )
        else:
            from .canvas import preview_text

            put(
                inside,
                lbl(clip(preview_text(n, self.win.cfg['model']), 330), 'dim', True),
                row(None, btn('Adjust' if k == 'postprocessing' else 'Edit settings', 'sliders', edit)),
            )

    def output_card(self, n, layout):
        inside = self.shell(n, layout, False)
        key = n['id']
        out = self.win.outputs.get(key, {})
        if out.get('image') and n['kind'] != 'xml':
            data = out['image']
            mini = lbl()
            mini.setAlignment(Qt.AlignCenter)
            mini.setPixmap(thumbnail(data, 320, 206))
            put(inside, mini, btn('Open picture', 'image', lambda: self.win.image(data)))
        text = next(
            (str(out[k]) for k in ('text', 'reply', 'report', 'system', 'prompt') if k in out), None
        )
        if text is not None:
            field = QPlainTextEdit()
            field.setReadOnly(True)
            field.setPlainText(text[:75000])
            field.setMinimumHeight(125)
            field.setMaximumHeight(310)
            put(
                inside,
                field,
                row(
                    lbl(f'{len(text):,} characters', 'small'),
                    None,
                    btn('Copy', 'copy', lambda: copy_text(text), style='flat'),
                ),
            )
        elif not out:
            put(inside, lbl('Waiting for a run.', 'small'))
        elif not out.get('image') or n['kind'] == 'xml':
            put(inside, lbl('  ·  '.join(port_title(k) for k in out), 'hint', True))
