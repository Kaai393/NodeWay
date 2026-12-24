"""In-memory previews, saved PNGs and a full-resolution viewer."""

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QFrame,
    QListWidget,
    QListWidgetItem,
    QScrollArea,
    QVBoxLayout,
)

from .. import media
from ..graph import make
from ..store import atomic, dated, read_bytes
from .widgets import (
    btn,
    clip,
    combo,
    explain,
    glyph,
    lbl,
    popup,
    put,
    row,
    search,
    thumbnail,
    view_text,
)


def save_png(parent, data):
    path, _ = QFileDialog.getSaveFileName(
        parent,
        'Save full-resolution picture',
        str(parent.win.ws.home / 'images' / dated('Image', 'png')),
        'PNG (*.png)',
    )
    if path:
        atomic(path, media.png_file(data))
        parent.win.toast('Picture saved.')
        parent.win.cues.play('save')


def show_metadata(parent, data):
    info = media.metadata(data)
    text = '\n\n'.join(f'{k.title()}\n{v}' for k, v in info.items() if v)
    view_text(parent, 'Image metadata', text, 'Embedded text may include author notes or prompts.', 'info')


def as_input(win, data):
    x = max((n['x'] + n['cardWidth'] for n in win.doc['nodes']), default=-95) + 95
    node = make('image', x, 0, 'Gallery image', image=data, required=True)
    if win.change(lambda d: d['nodes'].append(node)):
        win.focus_node(node['id'])


def full_image(data):
    pic = QPixmap()
    pic.loadFromData(media.png(media.pixels(data)))
    if pic.isNull():
        raise ValueError('Unsupported image format.')
    return pic


class Viewer(QDialog):
    def __init__(self, win, data):
        super().__init__(win)
        self.win = win
        self.data = data
        self.source = full_image(data)
        self.setWindowTitle('Image • NodeWay')
        self.resize(self.screen().availableSize() * 0.85)
        layout = QVBoxLayout(self)
        layout.setSpacing(0)
        layout.setContentsMargins(0, 0, 0, 0)
        self.area = QScrollArea()
        self.view = lbl()
        self.area.setWidget(self.view)
        self.area.setAlignment(Qt.AlignCenter)
        self.view.setAlignment(Qt.AlignCenter)
        self.fit_mode = True
        self.scale = 1
        self.size = lbl(f'{self.source.width()} × {self.source.height()}', 'dim')
        self.zoom = btn(
            '100%', fn=lambda: self.show_scale(1), tip='View pixels at actual size', style='flat'
        )
        bar = row(
            btn('', 'size', self.fit, 'Fit picture to window'),
            btn('', 'minus', lambda: self.show_scale(self.scale * 0.8), 'Zoom out'),
            self.zoom,
            btn('', 'plus', lambda: self.show_scale(self.scale * 1.25), 'Zoom in'),
            self.size,
            None,
            btn('', 'info', lambda: show_metadata(self, self.data), 'Read metadata'),
            btn(
                'Copy',
                'copy',
                lambda: QApplication.clipboard().setPixmap(self.source),
                'Copy full-size pixels without hidden definitions.',
            ),
            btn('Save PNG', 'save', lambda: save_png(self, data), style='primary'),
            btn('', 'close', self.accept, 'Close'),
            name='bar',
            pad=10,
        )
        put(layout, bar, (self.area, 1))
        QTimer.singleShot(0, self.fit)

    def resizeEvent(self, event):
        if hasattr(self, 'area') and self.fit_mode:
            QTimer.singleShot(0, self.fit)

    def fit(self):
        self.show_scale(
            min(
                (self.area.viewport().width() - 8) / self.source.width(),
                (self.area.viewport().height() - 8) / self.source.height(),
                1.0,
            )
        )
        self.fit_mode = True

    def show_scale(self, value):
        self.fit_mode = False
        self.scale = max(
            0.01,
            min(
                value,
                6,
                8192 / max(self.source.width(), self.source.height()),
                (25000000 / (self.source.width() * self.source.height())) ** 0.5,
            ),
        )
        size = self.source.size() * self.scale
        self.view.setPixmap(self.source.scaled(size, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.view.resize(size)
        self.zoom.setText(f'{self.scale:.0%}')


class Gallery(QFrame):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.recent = []
        self.pending = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.filter = search('Filter name or #task', self.sync)
        self.scope = combo(['Recent', 'Saved'], fn=self.sync)
        self.grid = QListWidget()
        self.grid.setIconSize(QSize(218, 164))
        self.grid.setGridSize(QSize(246, 215))
        self.grid.setViewMode(QListWidget.IconMode)
        self.grid.setMovement(QListWidget.Static)
        self.grid.setResizeMode(QListWidget.Adjust)
        self.grid.setWordWrap(False)
        self.grid.itemDoubleClicked.connect(lambda item: self.open())
        self.grid.setContextMenuPolicy(Qt.CustomContextMenu)
        self.grid.customContextMenuRequested.connect(self.menu)
        self.empty = lbl('Run an image workflow or open a picture to start your gallery.', 'dim', True)
        self.empty.setAlignment(Qt.AlignCenter)
        bar = row(
            glyph('gallery'),
            lbl('Gallery', 'title'),
            self.scope,
            (self.filter, 1),
            btn('', 'reload', self.sync, 'Rescan saved pictures'),
            btn('Open', 'open', self.load),
            name='bar',
            pad=11,
        )
        actions = row(
            btn('View', 'eye', self.open),
            btn('', 'info', lambda: self.action('meta'), 'Read metadata'),
            btn('', 'copy', lambda: self.action('copy'), 'Copy full resolution'),
            btn('Use as input', 'editor', lambda: self.action('input')),
            None,
            btn('', 'trash', lambda: self.action('remove'), 'Remove the selected temporary preview'),
            btn('Save PNG', 'save', lambda: self.action('save'), style='primary'),
            name='foot',
            pad=10,
        )
        put(layout, bar, (self.empty, 1), (self.grid, 1), actions)
        self.loader = QTimer(self)
        self.loader.timeout.connect(self.load_next)
        explain(
            self,
            'Recent holds temporary pictures until you quit. Save a PNG to keep it. Double-click to zoom, or use it in a new node.',
        )

    def add(self, num, label, data):
        if any(item[2] == data and item[0] == num for item in self.recent):
            return
        self.recent.insert(0, (num, label, data))
        while len(self.recent) > 60 or sum(len(t[2]) for t in self.recent) > 110_000_000:
            self.recent.pop()
        if self.isVisible():
            self.sync()

    def load(self):
        from .inspector import choose_image

        data = choose_image(self)
        if data:
            self.scope.setCurrentIndex(0)
            self.filter.clear()
            self.add(0, 'Imported', data)
            self.win.image(data)

    def sync(self, *_):
        self.loader.stop()
        self.grid.clear()
        self.pending = []
        q = self.filter.text().lower()
        if self.scope.currentIndex() == 0:
            items = [
                (f'#{n}  ·  {name}' if n else name, i) for i, (n, name, data) in enumerate(self.recent)
            ]
        else:
            files = [
                p for p in (self.win.ws.home / 'images').glob('*.png') if p.is_file() and not p.is_symlink()
            ]
            items = [(path.stem, path) for path in sorted(files, key=lambda p: -p.stat().st_mtime)[:1000]]
        for name, key in items:
            if q not in name.lower():
                continue
            item = QListWidgetItem(clip(name, 210))
            item.setData(Qt.UserRole, key)
            item.setToolTip(name)
            self.grid.addItem(item)
            self.pending.append(item)
        self.grid.setVisible(bool(self.pending))
        self.empty.setVisible(not self.pending)
        if self.pending:
            self.loader.start(10)
            self.grid.setCurrentRow(0)

    def data_of(self, item):
        if item is None:
            raise ValueError('Choose a picture first.')
        key = item.data(Qt.UserRole)
        if isinstance(key, int):
            return self.recent[key][2]
        return media.pack(read_bytes(key, 13_000_000))

    def load_next(self):
        if not self.pending or not self.isVisible():
            self.loader.stop()
            return
        item = self.pending.pop(0)
        try:
            item.setIcon(QIcon(thumbnail(self.data_of(item), 216, 164)))
        except (OSError, ValueError):
            item.setText('Unavailable · ' + item.text())

    def open(self):
        self.win.image(self.data_of(self.grid.currentItem()))

    def menu(self, point):
        item = self.grid.itemAt(point)
        if not item:
            return
        self.grid.setCurrentItem(item)
        popup(
            self,
            [
                ('eye', 'Open', self.open),
                ('info', 'Metadata', lambda: self.action('meta')),
                ('copy', 'Copy pixels', lambda: self.action('copy')),
                ('editor', 'Use in Editor', lambda: self.action('input')),
                ('save', 'Save PNG', lambda: self.action('save')),
                ('trash', 'Remove preview', lambda: self.action('remove')),
            ],
        )

    def action(self, action):
        item = self.grid.currentItem()
        data = self.data_of(item)
        if action == 'meta':
            show_metadata(self, data)
        elif action == 'copy':
            QApplication.clipboard().setPixmap(full_image(data))
            self.win.toast('Copied full-size pixels.')
        elif action == 'input':
            as_input(self.win, data)
        elif action == 'save':
            save_png(self, data)
            self.sync()
        elif action == 'remove':
            if self.scope.currentIndex():
                self.win.toast('Saved files stay on disk. Only temporary previews can be removed here.')
                return
            self.recent.pop(item.data(Qt.UserRole))
            self.sync()
