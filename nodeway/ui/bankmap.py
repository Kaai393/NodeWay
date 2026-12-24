"""Reference graph, with a bounded neighbourhood view for large banks."""

from __future__ import annotations

from collections import defaultdict, deque

from PySide6.QtCore import QLineF, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QGraphicsItem, QGraphicsScene, QGraphicsView

from ..banks import entries
from .canvas import curve, tinted
from .icons import pix
from .theme import BAD, GOLD, GOOD, Tone, font
from .widgets import clip, gradient


class ListTile(QGraphicsItem):
    WIDTH = 221
    HEIGHT = 142

    def __init__(self, view, key, layer, rank):
        super().__init__()
        self.view = view
        self.key = key
        self.rank = rank
        self.layer = layer
        self.setPos(layer * 320, rank * 184)
        manager = view.manager
        index = manager.index
        self.lines = entries(index.files[key])
        self.references = sum(index.edges[key].values())
        self.errors = len(index.issues.get(key, ()))
        self.setToolTip(key + ' · Double-click to edit or right-click for list actions.')
        self.setZValue(2)
        self.setCacheMode(QGraphicsItem.DeviceCoordinateCache)

    def boundingRect(self):
        return QRectF(-10, -6, self.WIDTH + 20, self.HEIGHT + 18)

    def paint(self, p, option, widget=None):
        p.setRenderHint(QPainter.Antialiasing)
        m = self.view.manager
        chosen = m.key == self.key
        w, h = self.WIDTH, self.HEIGHT
        colour = BAD if self.errors else Tone.bright if chosen else GOOD if self.references else '#bd9eff'
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 94))
        p.drawRoundedRect(QRectF(-2, 4, w + 4, h + 2), 9, 9)
        p.setPen(QPen(QColor(colour if chosen or self.errors else '#616161'), 2 if chosen else 1))
        p.setBrush(
            gradient(
                0, h, Tone.deep if chosen else '#494949', (0.22, '#363636'), (0.23, '#292929'), '#242424'
            )
        )
        p.drawRoundedRect(QRectF(0, 0, w, h), 8, 8)
        p.drawPixmap(
            10, 8, pix('warning' if self.errors else 'tree' if self.references else 'file', colour, 17)
        )
        p.setFont(font(13, True))
        p.setPen(QColor('#f8f8f8'))
        p.drawText(QRectF(34, 0, w - 44, 33), Qt.AlignVCenter, clip(self.key, 176, 13, True))
        p.setFont(font(12))
        for i, text in enumerate(self.lines[:3]):
            p.setPen(QColor(GOOD if '__' in text else GOLD if '{' in text else '#d2d2d2'))
            p.drawText(QRectF(14, 41 + i * 22, w - 24, 21), Qt.AlignVCenter, clip(text, 196, 12))
        p.fillRect(10, 110, w - 20, 1, QColor('#404040'))
        p.setPen(QColor(colour))
        p.setFont(font(11, True))
        suffix = f'{self.errors} issues' if self.errors else f'{self.references} links'
        p.drawText(
            QRectF(13, 111, w - 26, 30), Qt.AlignVCenter, f'{len(self.lines)} entries   /   {suffix}'
        )
        if m.files[self.key] != m.original.get(self.key):
            p.setBrush(QColor(GOLD))
            p.setPen(Qt.NoPen)
            p.drawEllipse(QPointF(w - 14, 126), 3.5, 3.5)
        for x in (0, w):
            p.setBrush(QColor(colour))
            p.setPen(QPen(QColor('#101010'), 2))
            p.drawEllipse(QPointF(x, 72), 5, 5)


class BankMap(QGraphicsView):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self.board = QGraphicsScene(self)
        self.setScene(self.board)
        self.board.setSceneRect(-10000, -40000, 200000, 80000)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.AnchorViewCenter)
        self.tiles = {}
        self.wires = []
        self.drag = None
        self.zoom_label = None
        self.positions = {}
        self.setMinimumWidth(210)
        self.setMinimumHeight(140)

    def drawBackground(self, p, rect):
        p.fillRect(rect, QColor('#181818'))
        step = 32
        while step * self.transform().m11() < 14:
            step *= 2
        p.setRenderHint(QPainter.Antialiasing, False)
        p.setPen(QPen(QColor('#222222'), 0))
        for x in range(int(rect.left() // step) * step, int(rect.right()) + 1, step):
            p.drawLine(QLineF(x, rect.top(), x, rect.bottom()))
        for y in range(int(rect.top() // step) * step, int(rect.bottom()) + 1, step):
            p.drawLine(QLineF(rect.left(), y, rect.right(), y))

    def rebuild(self, fit=False):
        self.drag = None
        self.tiles = {}
        self.wires = []
        self.board.clear()
        m = self.manager
        index = m.index
        visible = set(index.files)
        if len(visible) > 180:
            wanted = m.key if m.key in visible else next(iter(index.files))
            visible = set()
            queue = deque([wanted])
            while queue and len(visible) < 180:
                k = queue.popleft()
                if k in visible:
                    continue
                visible.add(k)
                queue.extend(index.edges[k])
                queue.extend(sorted(index.back[k]))
            for k in index.files:
                if len(visible) >= 180:
                    break
                visible.add(k)
        levels = defaultdict(list)
        for key in visible:
            levels[index.layers[key]].append(key)
        for col, layer in enumerate(sorted(levels)):
            for i, key in enumerate(sorted(levels[layer])):
                tile = ListTile(self, key, col, i - (len(levels[layer]) - 1) * 0.5)
                if key in self.positions:
                    tile.setPos(self.positions[key])
                self.board.addItem(tile)
                self.tiles[key] = tile
        for key, tile in self.tiles.items():
            for dest, count in index.edges[key].items():
                if dest in self.tiles and len(self.wires) < 2500:
                    self.wires.append(
                        (tile, self.tiles[dest], self.board.addPath(curve(QPointF(), QPointF())), count)
                    )
        self.paint_links()
        self.highlight()
        if fit:
            self.fit()

    def paint_links(self):
        for src, dst, line, count in self.wires:
            a = src.pos() + QPointF(src.WIDTH, 72)
            b = dst.pos() + QPointF(0, 72)
            path = curve(a, b)
            if b.x() < a.x():
                path.clear()
                path.moveTo(a)
                path.cubicTo(a + QPointF(155, -176), b + QPointF(-155, -176), b)
            line.setPath(path)

    def highlight(self):
        m = self.manager
        query = m.query.text().casefold()
        key = m.key
        for k, tile in self.tiles.items():
            shown = not query or query in k.casefold() or query in m.files.get(k, '').casefold()
            tile.setOpacity(1 if shown else 0.25)
            tile.update()
        for src, dst, line, count in self.wires:
            direct = key in (src.key, dst.key)
            colour = BAD if src.errors and dst.errors else (Tone.bright if direct else GOOD)
            line.setPen(
                QPen(
                    tinted(colour, min(242, (185 if direct else 84) + 19 * count)),
                    min(6, 1.35 + count * 0.6 + direct),
                )
            )

    def explain_at(self, pos):
        tile = self.itemAt(self.viewport().mapFromGlobal(pos))
        if isinstance(tile, ListTile):
            return (
                'Each card is a text file. '
                + tile.key
                + ' has '
                + str(len(tile.lines))
                + ' possible choices. Select it to edit the lines, or right-click for more.'
            )
        return 'Wires point from the list that asks for a value to a list that supplies it. A heavier line means more references. Drag the background to pan.'

    def zoom(self, z):
        z = min(2.2, max(0.035, z))
        self.resetTransform()
        self.scale(z, z)
        if self.zoom_label:
            self.zoom_label.setText(f'{z:.0%}')

    def fit(self):
        if not self.tiles:
            self.zoom(1)
            return
        rect = self.board.itemsBoundingRect().adjusted(-26, -34, 26, 34)
        self.zoom(
            min(1.16, self.viewport().width() / rect.width(), self.viewport().height() / rect.height())
        )
        self.centerOn(rect.center())

    def focus(self, key):
        if key not in self.tiles:
            self.rebuild()
        if key in self.tiles:
            self.zoom(1.08)
            self.centerOn(self.tiles[key])

    def wheelEvent(self, e):
        self.zoom(self.transform().m11() * 1.15 ** (e.angleDelta().y() / 120))
        e.accept()

    def mousePressEvent(self, e):
        pos = e.position().toPoint()
        item = self.itemAt(pos)
        tile = item if isinstance(item, ListTile) else None
        if tile:
            self.manager.select(tile.key, from_map=True)
        if e.button() == Qt.RightButton:
            self.manager.wheel(e.globalPosition().toPoint(), bool(tile))
            return
        self.drag = (
            tile,
            pos,
            tile.pos()
            if tile
            else QPointF(self.horizontalScrollBar().value(), self.verticalScrollBar().value()),
        )
        self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, e):
        if not self.drag:
            return
        tile, pos, start = self.drag
        delta = e.position() - QPointF(pos)
        if tile:
            tile.setPos(start + delta / self.transform().m11())
            self.positions[tile.key] = tile.pos()
            self.paint_links()
        else:
            self.horizontalScrollBar().setValue(round(start.x() - delta.x()))
            self.verticalScrollBar().setValue(round(start.y() - delta.y()))

    def mouseReleaseEvent(self, e):
        self.drag = None
        self.unsetCursor()

    def mouseDoubleClickEvent(self, e):
        item = self.itemAt(e.position().toPoint())
        self.drag = None
        self.unsetCursor()
        if isinstance(item, ListTile):
            self.focus(item.key)
            self.manager.editor.setFocus()
        else:
            self.manager.add()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_F:
            self.fit()
        elif e.key() == Qt.Key_Delete:
            self.manager.delete(self.manager.key)
        else:
            super().keyPressEvent(e)
