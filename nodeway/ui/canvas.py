"""A retained Qt scene. Only the affected cards and their incident cables move on drag."""

from __future__ import annotations

import math
from copy import deepcopy

from PySide6.QtCore import QLineF, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QImage,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QGraphicsItem,
    QGraphicsPathItem,
    QGraphicsScene,
    QGraphicsView,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
)

from ..catalog import CAT, GROUPS, MODELS, TYPES, port_title, ports
from ..graph import by_id, connect, make, plan, uid
from .icons import icon, pix
from .radial import ring
from .theme import BAD, GOOD, Tone, font
from .widgets import (
    Sheet,
    ask,
    btn,
    clip,
    confirm,
    divider,
    explain,
    gradient,
    lbl,
    popup,
    put,
    rounded_image,
    row,
    search,
    thumbnail,
    warn,
)


def curve(start, end):
    line = QPainterPath(start)
    reach = max(45, min(320, abs(end.x() - start.x()) * 0.51))
    line.cubicTo(start + QPointF(reach, 0), end - QPointF(reach, 0), end)
    return line


def tinted(colour, amount):
    c = QColor(colour)
    c.setAlpha(amount)
    return c


def preview_text(n, model):
    k = n['kind']
    if k in ('text', 'read_text'):
        return n['text'] or 'Enter text…'
    if k in ('read_st_card', 'write_st_card'):
        return n['stFields'].get('name') or 'Choose a card'
    if k == 'character':
        return n['pattern']
    if k == 'history':
        return (
            (f'Last {n["turns"]} turns' if n['turns'] else 'Entire conversation')
            + '  ·  '
            + n['postRole']
            + ' post'
        )
    if k in ('llm', 'text_completion'):
        return (n['model'] or model or 'Set model') + f'\n{n["maxTokens"] or "Default"} tokens'
    if k in MODELS:
        return f'{n["width"]} × {n["height"]}  ·  {n["steps"]} steps\n{n["sampler"]}'
    if k == 'return':
        return 'Reply in the active conversation'
    if k == 'size':
        return f'{n["width"]} × {n["height"]}'
    if k in ('image', 'display_image'):
        return 'No preview yet'
    if k in ('display', 'save_text'):
        return 'Run to see text here'
    if k == 'combine':
        return f'{len(n["entries"])} rows  ·  {repr(n["separator"])}'
    if k in ('wildcards_read', 'wildcards_write'):
        return n['bank'] or 'wildcards /'
    if k == 'chat_input':
        return 'Latest user message'
    if 'pattern' in n:
        return n['pattern'] or 'Set a pattern…'
    return (
        ' · '.join(
            str(n[f.key]) for f in CAT[k].fields if f.style in ('line', 'pick', 'number') and str(n[f.key])
        )
        or CAT[k].help
    )


class Tile(QGraphicsItem):
    def __init__(self, view, node):
        super().__init__()
        self.view = view
        self.n = node
        self.key = node['id']
        self.kind = node['kind']
        self.spec = CAT[self.kind]
        self.colour = GROUPS[self.spec.group][1]
        self.setFlag(QGraphicsItem.ItemIsSelectable)
        self.setCacheMode(QGraphicsItem.DeviceCoordinateCache)
        self.setPos(node['x'], node['y'])
        self.setZValue(2)
        self.labels = [ports(node, side, True) for side in (False, True)]
        self.links = []
        self.used = set()
        for e in view.win.doc['links']:
            if e['from'] == self.key:
                self.used.add((True, e['port']))
            if e['to'] == self.key:
                self.used.add((False, e['input']))
        for side, key in self.used:
            self.labels[side][key] = ports(node, side)[key]
        self.compact = node['collapsed']
        self.step = max(24, Tone.size + 11)
        self.content_y = 52 + max(map(len, self.labels)) * self.step
        self.output = view.win.outputs.get(self.key, {})
        picture = (self.output.get('image') or node.get('image')) if self.kind != 'xml' else None
        self.picture = None
        if picture:
            try:
                self.picture = thumbnail(picture, 440, 440)
            except (ValueError, OSError):
                pass
        self.preview = str(
            self.output.get('text', self.output.get('reply', preview_text(node, view.win.cfg['model'])))
        )
        self.minimum = self.content_y + 42 + (112 if self.picture else 62)
        self.w = node['cardWidth']
        self.h = 43 if self.compact else max(self.minimum, node['cardHeight'])
        self.hover = None
        self.setToolTip(self.spec.help)

    def boundingRect(self):
        return QRectF(-14, -5, self.w + 28, self.h + 19)

    def point(self, out, key):
        y = 21 if self.compact else 60 + list(self.labels[out]).index(key) * self.step
        return QPointF(self.w if out else 0, y)

    def socket(self, out, key):
        return self.pos() + self.point(out, key)

    def hit(self, point):
        x, y = point.x(), point.y()
        if not self.compact:
            for side, m in enumerate(self.labels):
                if abs(x - (self.w if side else 0)) < 14:
                    for k in m:
                        if abs(self.point(side, k).y() - y) < 11:
                            return (bool(side), k)
            if x > self.w - 16 and y > self.h - 16:
                return 'resize'
            if x > self.w - 4 and y > 42:
                return 'width'
            if y > self.h - 4:
                return 'height'
            if self.h - 37 < y < self.h and 7 < x < self.w - 14:
                return 'edit'
        if 0 <= y <= 41:
            if x > self.w - 35:
                return 'menu'
            if x < 37:
                return 'collapse'
            return 'header'
        return 'body'

    def resize_card(self, w, h):
        self.prepareGeometryChange()
        self.w = max(220, min(900, w))
        self.h = max(self.minimum, min(1200, h))
        self.update()
        for wire in self.links:
            wire.refresh()

    def paint(self, p, option, widget=None):
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        w, h = self.w, self.h
        active = self.isSelected()
        accent = Tone.bright if active else self.colour
        body = QRectF(0, 0, w, h)
        p.setPen(Qt.NoPen)
        for offset, alpha in [(5, 28), (3, 48), (1, 100)]:
            p.setBrush(QColor(0, 0, 0, alpha))
            p.drawRoundedRect(body.adjusted(-offset, 2, offset, offset + 3), 11, 11)
        p.setBrush(gradient(0, h, '#393939', '#2b2b2b', '#242424'))
        p.setPen(QPen(QColor(accent if active else '#646464'), 2 if active else 1))
        p.drawRoundedRect(body, 10, 10)
        p.save()
        clip_path = QPainterPath()
        clip_path.addRoundedRect(body.adjusted(1, 1, -1, -1), 9, 9)
        p.setClipPath(clip_path)
        p.fillRect(0, 0, w, 42, gradient(0, 42, '#525252', (0.48, '#414141'), (0.5, '#353535'), '#2e2e2e'))
        p.fillRect(0, 0, w, 42, tinted(self.colour, 31))
        p.fillRect(0, 0, w, 3, tinted(accent, 210))
        p.fillRect(0, 3, w, 1, tinted('#ffffff', 45))
        p.fillRect(0, 41, w, 1, QColor('#151515'))
        p.restore()
        p.drawPixmap(12, 12, pix(self.spec.icon, self.colour, 20))
        p.setFont(font(Tone.size + 1, True))
        p.setPen(QColor('white'))
        p.drawText(
            QRectF(41, 2, w - 80, 39), Qt.AlignVCenter, clip(self.n['label'], w - 80, Tone.size + 1, True)
        )
        p.drawPixmap(w - 28, 13, pix('more', '#eeeeee', 18))
        if self.compact:
            return
        p.setFont(font())
        for side, labels in enumerate(self.labels):
            for key, kind in labels.items():
                pos = self.point(side, key)
                y = pos.y()
                colour = TYPES[kind]
                used = (side, key) in self.used
                if self.hover == (side, key):
                    p.setBrush(tinted(colour, 65))
                    p.setPen(Qt.NoPen)
                    p.drawEllipse(pos, 12, 12)
                p.setPen(QPen(QColor('#0c0c0c'), 2))
                orb = QRadialGradient(pos + QPointF(-1.6, -2.6), 9)
                orb.setColorAt(0, QColor('white' if used else '#666666'))
                orb.setColorAt(0.43, QColor(colour if used else '#292929'))
                orb.setColorAt(1, QColor(colour).darker(146))
                p.setBrush(orb)
                p.drawEllipse(pos, 6.6, 6.6)
                p.setPen(QPen(QColor(colour), 1.2))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(pos, 5.2, 5.2)
                p.setPen(QColor('#f0f0f0' if used else '#c6c6c6'))
                maximum = (
                    w - 30
                    if not self.labels[not side] or (y - 60) // self.step >= len(self.labels[not side])
                    else w // 2 - 16
                )
                p.drawText(
                    QRectF(14, y - 11, w - 28, 22),
                    Qt.AlignVCenter | (Qt.AlignRight if side else Qt.AlignLeft),
                    clip(port_title(key), maximum),
                )
        if self.kind in ('read_st_card', 'write_st_card') and not self.n['expanded']:
            p.fillRect(12, self.content_y - 4, w - 24, 1, QColor('#454545'))
        rect = QRectF(11, self.content_y, w - 22, h - self.content_y - 43)
        p.setBrush(QColor('#1b1b1b'))
        p.setPen(QPen(QColor('#464646'), 1))
        p.drawRoundedRect(rect, 5, 5)
        if self.picture:
            rounded_image(p, rect.adjusted(1, 1, -1, -1), self.picture, 5)
            if self.kind in ('read_st_card', 'write_st_card'):
                p.fillRect(
                    rect.adjusted(1, rect.height() - 48, -1, -1),
                    gradient(rect.bottom() - 48, 48, '#00000000', '#d9000000'),
                )
                p.setPen(QColor('white'))
                p.setFont(font(14, True))
                p.drawText(
                    rect.adjusted(10, 0, -8, -8), Qt.AlignLeft | Qt.AlignBottom, clip(self.preview, w - 52)
                )
        else:
            p.setPen(QColor('#e6e6e6' if self.output else '#bebebe'))
            p.setFont(font(Tone.size - 1))
            p.save()
            p.setClipRect(rect.adjusted(6, 6, -6, -6))
            p.drawText(
                rect.adjusted(9, 7, -8, -6),
                Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap,
                self.preview[:600],
            )
            p.restore()
        p.setPen(QColor(GOOD if self.output else '#ababab'))
        p.setFont(font(11, True))
        p.drawPixmap(
            13, h - 28, pix('check' if self.output else 'lite', GOOD if self.output else '#adadad', 14)
        )
        p.drawText(
            QRectF(34, h - 32, w - 115, 23),
            Qt.AlignVCenter,
            'Done' if self.output else ('Lite' if self.n['lite'] else 'Editor only'),
        )
        p.setPen(QPen(QColor('#585858'), 1))
        p.setBrush(gradient(h - 33, 23, '#424242', '#2b2b2b'))
        p.drawRoundedRect(QRectF(w - 86, h - 33, 65, 23), 4, 4)
        p.setPen(QColor('#efefef'))
        p.drawText(
            QRectF(w - 86, h - 33, 65, 23), Qt.AlignCenter, 'Edit' if self.spec.fields else 'Inspect'
        )
        p.setPen(QPen(QColor('#787878'), 1))
        p.drawLine(w - 13, h - 5, w - 5, h - 13)
        p.drawLine(w - 9, h - 5, w - 5, h - 9)


class Wire(QGraphicsPathItem):
    def __init__(self, a, b, edge):
        super().__init__()
        self.a = a
        self.b = b
        self.edge = edge
        self.colour = TYPES[a.labels[1][edge['port']]]
        a.links.append(self)
        b.links.append(self)
        self.setZValue(0)
        self.setPen(QPen(QColor(self.colour), 9))
        self.refresh()
        self.setToolTip('Right-click to disconnect this wire.')

    def refresh(self):
        self.setPath(
            curve(self.a.socket(True, self.edge['port']), self.b.socket(False, self.edge['input']))
        )

    def paint(self, p, option, widget=None):
        p.setRenderHint(QPainter.Antialiasing)
        lit = self.a.isSelected() or self.b.isSelected()
        for width, colour in [
            (6, QColor(0, 0, 0, 155)),
            (4, tinted(self.colour, 85)),
            (2.2, QColor(self.colour).lighter(125) if lit else tinted(self.colour, 205)),
        ]:
            p.setPen(QPen(colour, width))
            p.drawPath(self.path())


class GraphView(QGraphicsView):
    def __init__(self, editor):
        super().__init__()
        self.editor = editor
        self.win = editor.win
        self.board = QGraphicsScene(self)
        self.board.setSceneRect(-210000, -210000, 420000, 420000)
        self.setScene(self.board)
        self.setObjectName('canvas')
        self.setRenderHints(
            QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform
        )
        self.setViewportUpdateMode(QGraphicsView.BoundingRectViewportUpdate)
        self.setTransformationAnchor(QGraphicsView.NoAnchor)
        self.setResizeAnchor(QGraphicsView.AnchorViewCenter)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.tiles = {}
        self.drag = None
        self.anchor = None
        self.temp = None
        self.hovered = None
        self.groups = {}
        self.board.selectionChanged.connect(self.viewport().update)
        self.setMinimumSize(250, 160)

    def drawBackground(self, p, rect):
        p.fillRect(rect, QColor('#191919'))
        if self.win.cfg['grid']:
            step = 24
            while step * self.transform().m11() < 12:
                step *= 2
            x0 = math.floor(rect.left() / step) * step
            y0 = math.floor(rect.top() / step) * step
            p.save()
            p.setRenderHint(QPainter.Antialiasing, False)
            for x in range(x0, math.ceil(rect.right()), step):
                p.setPen(QPen(QColor('#292929' if x % (step * 5) == 0 else '#202020'), 0))
                p.drawLine(QLineF(x, rect.top(), x, rect.bottom()))
            for y in range(y0, math.ceil(rect.bottom()), step):
                p.setPen(QPen(QColor('#292929' if y % (step * 5) == 0 else '#202020'), 0))
                p.drawLine(QLineF(rect.left(), y, rect.right(), y))
            p.restore()
        for name, items in self.groups.items():
            frame = self.bounds(items).adjusted(-16, -42, 16, 16)
            if not rect.intersects(frame):
                continue
            p.setBrush(tinted(Tone.bright, 11))
            p.setPen(QPen(tinted(Tone.bright, 105), 1.5))
            p.drawRoundedRect(frame, 14, 14)
            p.setPen(QColor(Tone.bright))
            p.setFont(font(14, True))
            p.drawText(frame.adjusted(16, 9, -10, -10), Qt.AlignLeft | Qt.AlignTop, name)
        if not self.tiles:
            p.setPen(QColor('#bbbbbb'))
            p.setFont(font(21, True))
            p.drawText(
                self.mapToScene(self.viewport().rect()).boundingRect().translated(0, -20),
                Qt.AlignCenter,
                'Double-click to begin',
            )
            p.setFont(font(14))
            p.setPen(QColor(Tone.bright))
            p.drawText(
                self.mapToScene(self.viewport().rect()).boundingRect().translated(0, 18),
                Qt.AlignCenter,
                'Right-click for the wheel   ·   Ctrl+K for all nodes',
            )

    def sync(self):
        keep = self.selection()
        self.cancel_wire()
        self.hovered = None
        self.drag = None
        self.groups = {}
        for tile in self.tiles.values():
            tile.links.clear()
        self.tiles = {}
        self.board.clear()
        for n in self.win.doc['nodes']:
            tile = Tile(self, n)
            self.board.addItem(tile)
            self.tiles[n['id']] = tile
            if n['id'] in keep:
                tile.setSelected(True)
            if n['group']:
                self.groups.setdefault(n['group'], []).append(tile)
        for e in self.win.doc['links']:
            self.board.addItem(Wire(self.tiles[e['from']], self.tiles[e['to']], e))
        self.viewport().update()

    def selection(self):
        return [item.key for item in self.board.selectedItems() if isinstance(item, Tile)]

    def bounds(self, items=None):
        rect = QRectF()
        for tile in self.tiles.values() if items is None else items:
            rect = rect.united(tile.sceneBoundingRect())
        return rect

    def fit(self):
        if not self.tiles:
            self.zoom_to(1.0)
            self.centerOn(0, 0)
            return
        bounds = self.bounds().adjusted(-30, -48, 30, 36)
        self.zoom_to(
            min(1.23, self.viewport().width() / bounds.width(), self.viewport().height() / bounds.height())
        )
        self.centerOn(bounds.center())

    def zoom_to(self, z):
        center = self.mapToScene(self.viewport().rect().center())
        z = max(0.08, min(3.0, z))
        self.resetTransform()
        self.scale(z, z)
        self.centerOn(center)
        self.editor.zoom.setText(f'{z:.0%}')

    def focus_key(self, key):
        tile = self.tiles.get(key)
        if tile:
            self.board.clearSelection()
            tile.setSelected(True)
            self.zoom_to(min(1.32, max(0.6, (self.viewport().height() - 60) / tile.h)))
            self.centerOn(tile)
            self.setFocus()

    def wheelEvent(self, e):
        before = self.mapToScene(e.position().toPoint())
        self.zoom_to(self.transform().m11() * 1.15 ** (e.angleDelta().y() / 120))
        after = self.mapToScene(e.position().toPoint())
        self.centerOn(self.mapToScene(self.viewport().rect().center()) + before - after)
        e.accept()

    def under(self, pos):
        pt = self.mapToScene(pos)
        for item in self.items(pos):
            if isinstance(item, Tile):
                return item, item.hit(pt - item.pos())
            if isinstance(item, Wire):
                return item, None
        return None, None

    def explain_at(self, pos):
        item, region = self.under(self.viewport().mapFromGlobal(pos))
        if isinstance(item, Tile):
            if isinstance(region, tuple):
                side, key = region
                kind = item.labels[side][key]
                return f'{port_title(key)} is a {kind} ' + (
                    'output. Connect this to a matching dot on the left of another node.'
                    if side
                    else 'input. Connect a matching dot from another node here. Right-click to disconnect it.'
                )
            return item.spec.title + ' — ' + item.spec.help + ' Double-click the body to open it.'
        if item:
            return 'A wire carries one result to another step. Right-click to disconnect it.'
        return 'Drag empty space to move around. Double-click to write text or right-click for a wheel of nodes. Press F to fit everything.'

    def begin_wire(self, tile, where):
        self.anchor = (tile, *where)
        pt = tile.socket(*where)
        self.temp = self.board.addPath(
            curve(pt, pt), QPen(QColor(TYPES[tile.labels[where[0]][where[1]]]), 2.6, Qt.DashLine)
        )
        self.temp.setZValue(1)

    def cancel_wire(self):
        if self.temp:
            self.board.removeItem(self.temp)
        self.temp = None
        self.anchor = None

    def finish_wire(self, tile, where):
        a, direction, port = self.anchor
        side, key = where
        self.cancel_wire()
        if side == direction:
            self.win.toast('Connect a right output to a left input.')
            return
        source, p, target, q = (a.key, port, tile.key, key) if direction else (tile.key, key, a.key, port)
        self.win.change(lambda doc: connect(doc, source, p, target, q))

    def cut_wire(self, item, where):
        def keep(e):
            if isinstance(item, Wire):
                return e != item.edge
            side, name = where
            return not (e['from' if side else 'to'] == item.key and e['port' if side else 'input'] == name)

        self.win.change(lambda d: d.update(links=[e for e in d['links'] if keep(e)]))

    def mousePressEvent(self, e):
        self.setFocus()
        pos = e.position().toPoint()
        pt = self.mapToScene(pos)
        tile, where = self.under(pos)
        if e.button() == Qt.RightButton:
            if self.anchor:
                self.cancel_wire()
                return
            if isinstance(tile, Wire) or isinstance(where, tuple):
                self.cut_wire(tile, where)
                return
            if tile:
                if not tile.isSelected():
                    self.select(tile)
                self.editor.node_ring(tile, e.globalPosition().toPoint())
            else:
                self.editor.add_ring(e.globalPosition().toPoint(), pt)
            return
        if e.button() == Qt.MiddleButton or not isinstance(tile, Tile):
            self.cancel_wire()
            if not e.modifiers() & Qt.ControlModifier:
                self.board.clearSelection()
            self.drag = ('pan', pos, self.horizontalScrollBar().value(), self.verticalScrollBar().value())
            self.setCursor(Qt.ClosedHandCursor)
            return
        if isinstance(where, tuple):
            if self.anchor:
                self.finish_wire(tile, where)
            else:
                self.begin_wire(tile, where)
            return
        self.cancel_wire()
        if e.modifiers() & Qt.ControlModifier:
            tile.setSelected(not tile.isSelected())
            return
        if not tile.isSelected():
            self.select(tile)
        if where == 'menu':
            self.editor.node_ring(tile, e.globalPosition().toPoint())
        elif where == 'collapse':
            self.win.set_node(tile.key, {'collapsed': not tile.compact})
        elif where == 'edit':
            self.win.inspect(tile.key)
        elif where in ('resize', 'width', 'height'):
            self.drag = (where, pt, tile, tile.w, tile.h)
        else:
            self.drag = ('move', pt, {self.tiles[k]: self.tiles[k].pos() for k in self.selection()})
            self.setCursor(Qt.ClosedHandCursor)

    def select(self, tile):
        self.board.clearSelection()
        for t in self.groups.get(tile.n['group'], [tile]):
            t.setSelected(True)

    def mouseMoveEvent(self, e):
        pos = e.position().toPoint()
        pt = self.mapToScene(pos)
        if self.drag:
            mode, start, *args = self.drag
            if mode == 'pan':
                delta = pos - start
                self.horizontalScrollBar().setValue(args[0] - delta.x())
                self.verticalScrollBar().setValue(args[1] - delta.y())
                return
            delta = pt - start
            if mode == 'move':
                for tile, origin in args[0].items():
                    tile.setPos(origin + delta)
                    for wire in tile.links:
                        wire.refresh()
                if self.groups:
                    self.viewport().update()
            else:
                tile, w, h = args
                tile.resize_card(
                    w + round(delta.x()) if mode != 'height' else w,
                    h + round(delta.y()) if mode != 'width' else h,
                )
            return
        if self.anchor:
            tile, out, key = self.anchor
            origin = tile.socket(out, key)
            self.temp.setPath(curve(origin, pt) if out else curve(pt, origin))
        tile, where = self.under(pos)
        if self.hovered and self.hovered != tile:
            self.hovered.hover = None
            self.hovered.update()
            self.hovered = None
        if isinstance(tile, Tile):
            if tile.hover != where:
                tile.hover = where
                tile.update()
            self.hovered = tile
        cursor = {
            'width': Qt.SizeHorCursor,
            'height': Qt.SizeVerCursor,
            'resize': Qt.SizeFDiagCursor,
            'header': Qt.OpenHandCursor,
            'body': Qt.OpenHandCursor,
        }.get(where, Qt.PointingHandCursor if tile else Qt.ArrowCursor)
        self.setCursor(Qt.CrossCursor if isinstance(where, tuple) or self.anchor else cursor)

    def mouseReleaseEvent(self, e):
        if self.anchor:
            tile, where = self.under(e.position().toPoint())
            if isinstance(where, tuple) and (tile, *where) != self.anchor:
                self.finish_wire(tile, where)
        if not self.drag:
            return
        mode, _, *args = self.drag
        self.drag = None
        self.unsetCursor()
        if mode == 'move':
            changes = {
                tile.key: dict(x=round(tile.x()), y=round(tile.y()))
                for tile in args[0]
                if tile.pos() != args[0][tile]
            }
            if changes:
                self.win.change(
                    lambda d: [by_id(d, k).update(props) for k, props in changes.items()], geometry=True
                )
        elif mode != 'pan':
            tile = args[0]
            self.win.set_node(tile.key, {'cardWidth': tile.w, 'cardHeight': tile.h}, geometry=True)

    def mouseDoubleClickEvent(self, e):
        self.drag = None
        self.cancel_wire()
        self.unsetCursor()
        pos = e.position().toPoint()
        tile, where = self.under(pos)
        if isinstance(tile, Tile):
            if where == 'header':
                self.focus_key(tile.key)
            elif where in ('resize', 'width', 'height'):
                self.win.set_node(tile.key, {'cardWidth': 252, 'cardHeight': 0}, geometry=True)
            elif where == 'body':
                self.win.inspect(tile.key)
        elif tile is None:
            self.editor.add('text', self.mapToScene(pos), True)

    def keyPressEvent(self, e):
        key = e.key()
        mods = e.modifiers()
        selected = self.selection()
        if key == Qt.Key_Escape:
            if self.drag:
                self.sync()
            self.cancel_wire()
            self.board.clearSelection()
        elif key == Qt.Key_F and not mods:
            self.fit()
        elif key == Qt.Key_A and mods & Qt.ControlModifier:
            for tile in self.tiles.values():
                tile.setSelected(True)
        elif key in (Qt.Key_Delete, Qt.Key_Backspace) and selected:
            self.editor.delete(selected)
        elif key in (Qt.Key_Return, Qt.Key_Enter) and selected:
            self.win.inspect(selected[0])
        elif key == Qt.Key_D and mods & Qt.ControlModifier:
            self.editor.duplicate(selected)
        elif key == Qt.Key_G and mods & Qt.ControlModifier:
            self.editor.group(selected)
        elif key in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down) and selected:
            step = 40 if mods & Qt.ShiftModifier else 1 if mods & Qt.AltModifier else 8
            dx, dy = {
                Qt.Key_Left: (-step, 0),
                Qt.Key_Right: (step, 0),
                Qt.Key_Up: (0, -step),
                Qt.Key_Down: (0, step),
            }[key]

            def nudge(d):
                for n in d['nodes']:
                    if n['id'] in selected:
                        n['x'] += dx
                        n['y'] += dy

            self.win.change(nudge, geometry=True)
        else:
            super().keyPressEvent(e)

    def export(self):
        rect = self.bounds().adjusted(-40, -54, 40, 40)
        if not self.tiles:
            return
        path, _ = QFileDialog.getSaveFileName(self, 'Export graph', 'Workflow.png', 'PNG (*.png)')
        if not path:
            return
        ratio = min(
            1.5, 8192 / max(rect.width(), rect.height()), math.sqrt(24e6 / (rect.width() * rect.height()))
        )
        image = QImage(
            max(1, round(rect.width() * ratio)), max(1, round(rect.height() * ratio)), QImage.Format_RGB32
        )
        image.fill(QColor('#191919'))
        p = QPainter(image)
        p.setRenderHint(QPainter.Antialiasing)
        self.cancel_wire()
        self.board.clearSelection()
        self.board.render(p, QRectF(image.rect()), rect)
        p.end()
        if not image.save(path, 'PNG'):
            warn(self, 'Could not save the graph.')
        else:
            self.win.toast('Graph exported to PNG.')


class Finder(Sheet):
    def __init__(self, editor, existing):
        super().__init__(editor, 'Find in workflow' if existing else 'Add a node', 'search', 620, 610)
        self.editor = editor
        self.existing = existing
        self.filter = search(
            'Title, kind or field…' if existing else 'Search by name or purpose…', self.fill
        )
        self.list = QListWidget()
        self.list.setMinimumHeight(280)
        self.list.itemDoubleClicked.connect(self.accept)
        self.filter.returnPressed.connect(self.accept)
        self.form.setAlignment(Qt.AlignmentFlag(0))
        put(self.form, self.filter, (self.list, 1))
        self.actions('Jump to node' if existing else 'Add node')
        self.fill('')
        self.filter.setFocus()

    def fill(self, query):
        self.list.clear()
        query = query.strip().casefold()
        for n in self.editor.win.doc['nodes'] if self.existing else [make(k) for k in CAT]:
            spec = CAT[n['kind']]
            symbol, colour = GROUPS[spec.group]
            searchable = [('Type', spec.title + ' ' + n['kind'] + ' ' + spec.group)]
            if self.existing:
                searchable += [('Name', n['label'])] + [
                    (field.title, str(n[field.key])) for field in spec.fields if field.style != 'picture'
                ]
            else:
                searchable += [('Use', spec.help)]
            match = next(((field, value) for field, value in searchable if query in value.casefold()), None)
            if not match:
                continue
            field, value = match
            offset = max(0, value.casefold().index(query) - 20)
            title = n['label'] if self.existing else spec.title
            subtitle = (
                f'{field} · {value[offset : offset + 110]}'
                if self.existing
                else spec.group + '  /  ' + spec.help
            )
            item = QListWidgetItem(icon(spec.icon, colour), title + '\n' + clip(subtitle, 480))
            item.setData(Qt.UserRole, n['id'] if self.existing else n['kind'])
            item.setToolTip(spec.help)
            self.list.addItem(item)
        if self.list.count():
            self.list.setCurrentRow(0)

    def accept(self):
        if self.list.currentItem():
            self.choice = self.list.currentItem().data(Qt.UserRole)
            super().accept()


class Editor(QFrame):
    def __init__(self, win):
        super().__init__()
        self.win = win
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.zoom = btn('100%', fn=lambda: self.view.zoom_to(1.0), tip='Actual size • Ctrl+0', style='flat')
        self.view = GraphView(self)
        self.add_btn = btn(
            'Add node',
            'plus',
            self.palette,
            'Open the node wheel. Right-click empty space to place a node there.',
            '',
            Tone.bright,
        )
        self.find_btn = btn(
            'Find',
            'search',
            lambda: self.find(True),
            'Search labels, values and kinds • Ctrl+Shift+F',
            'flat',
        )
        self.undo = btn('', 'undo', lambda: win.travel(True), 'Undo your last change • Ctrl+Z')
        self.redo = btn('', 'redo', lambda: win.travel(False), 'Redo an undone change • Ctrl+Y')
        self.run_btn = btn(
            'Run workflow',
            'play',
            win.run,
            'Run every connected and unconnected branch • Ctrl+Enter',
            'primary',
        )
        self.tools = row(
            self.add_btn,
            btn('', 'list', lambda: self.find(False), 'Search all available nodes • Ctrl+K'),
            divider(True),
            self.undo,
            self.redo,
            divider(True),
            self.find_btn,
            btn('', 'layers', self.selection_menu, 'Manage selection, auto-arrange and export the graph'),
            None,
            self.run_btn,
            name='bar',
            pad=(14, 10, 15, 10),
            gap=7,
        )
        self.hint = lbl('Right-click for wheel    ·    Drag to pan    ·    Scroll to zoom', 'small')
        strip = row(
            btn('', 'size', self.view.fit, 'Fit all nodes • F'),
            btn('', 'minus', lambda: self.zoom(0.83), 'Zoom out'),
            self.zoom,
            btn('', 'plus', lambda: self.zoom(1.2), 'Zoom in'),
            None,
            self.hint,
            name='sub',
            pad=(10, 3, 15, 3),
        )
        put(layout, self.tools, (self.view, 1), strip)
        explain(
            self,
            'Build your workflow here. Drag between coloured dots to connect steps, then run or switch to Lite.',
        )

    def resizeEvent(self, event):
        small = self.width() < 800
        self.hint.setVisible(not small)
        self.add_btn.setText('' if small else 'Add node')
        self.run_btn.setText('Run' if small else 'Run workflow')
        self.find_btn.setText('' if small else 'Find')

    def sync(self):
        self.view.sync()
        self.undo.setEnabled(bool(self.win.document.undo))
        self.redo.setEnabled(bool(self.win.document.redo))

    def zoom(self, ratio):
        self.view.zoom_to(self.view.transform().m11() * ratio)

    def find(self, existing):
        d = Finder(self, existing)
        if d.exec():
            if existing:
                self.view.focus_key(d.choice)
            else:
                self.add(d.choice)

    def palette(self):
        center = self.view.viewport().rect().center()
        self.add_ring(self.view.viewport().mapToGlobal(center), None)

    def add_ring(self, pos, point):
        items = []
        for group, (symbol, colour) in GROUPS.items():
            actions = [
                (s.icon, s.title, lambda k=k: self.add(k, point), colour)
                for k, s in CAT.items()
                if s.group == group
            ]
            items.append((symbol, group, actions, colour))
        return ring(self.view, pos, items, 'Add node')

    def add(self, kind, point=None, edit=False):
        if point is None:
            point = self.view.mapToScene(self.view.viewport().rect().center()) - QPointF(126, 90)
            for _ in range(301):
                if not any(
                    QRectF(point.x(), point.y(), 252, 190).intersects(t.sceneBoundingRect())
                    for t in self.view.tiles.values()
                ):
                    break
                point += QPointF(62, 68)
        n = make(kind, round(point.x()), round(point.y()))
        if self.win.change(lambda d: d['nodes'].append(n)):
            tile = self.view.tiles[n['id']]
            self.view.select(tile)
            self.view.ensureVisible(tile, 16, 16)
            self.view.setFocus()
            if edit:
                QTimer.singleShot(0, lambda: self.win.inspect(n['id']))

    def node_ring(self, tile, pos):
        k = tile.key
        n = tile.n
        selected = self.view.selection()
        actions = [
            ('edit', 'Edit', lambda: self.win.inspect(k)),
            ('copy', 'Duplicate', lambda: self.duplicate(selected)),
            (
                'lite',
                'Hide in Lite' if n['lite'] else 'Show in Lite',
                lambda: self.win.set_node(k, {'lite': not n['lite']}),
            ),
            ('eye', 'Last result', lambda: self.win.show_result(k)),
            ('trash', 'Delete', lambda: self.delete(selected), BAD),
            (
                'layers',
                'Selection',
                [
                    ('layers', 'Group', lambda: self.group(selected)),
                    ('split', 'Ungroup', lambda: self.group(selected, True)),
                    ('size', 'Focus', lambda: self.view.focus_key(k)),
                    (
                        'reload',
                        'Reset size',
                        lambda: self.win.set_node(k, {'cardWidth': 252, 'cardHeight': 0}, geometry=True),
                    ),
                ],
            ),
            (
                'up' if not n['collapsed'] else 'down',
                'Expand' if n['collapsed'] else 'Collapse',
                lambda: self.win.set_node(k, {'collapsed': not n['collapsed']}, geometry=True),
            ),
            ('text', 'Rename', lambda: self.rename(k)),
        ]
        ring(self.view, pos, actions, 'Node')

    def rename(self, key):
        title = ask(self, 'Rename node', 'Display name', by_id(self.win.doc, key)['label'])
        if title:
            self.win.set_node(key, {'label': title}, geometry=True)

    def selection_menu(self):
        keys = self.view.selection()
        popup(
            self,
            [
                ('layers', 'Group or rename selection', lambda: self.group(keys)),
                ('split', 'Ungroup', lambda: self.group(keys, True)),
                ('copy', 'Duplicate selection', lambda: self.duplicate(keys)),
                ('trash', 'Delete selection', lambda: self.delete(keys)),
                None,
                ('editor', 'Arrange by dependencies', self.arrange),
                ('image', 'Export graph image…', self.view.export),
            ],
        )

    def arrange(self):
        def arrange(doc):
            layers = {}
            tops = {}
            for n in plan(doc):
                col = max((layers[e['from']] + 1 for e in doc['links'] if e['to'] == n['id']), default=0)
                layers[n['id']] = col
                n['x'] = col * 355
                n['y'] = tops.get(col, 0)
                tops[col] = n['y'] + self.view.tiles[n['id']].h + 58
            for n in doc['nodes']:
                n['y'] -= tops[layers[n['id']]] // 2

        self.win.change(arrange, geometry=True)
        self.view.fit()

    def group(self, keys, remove=False):
        if not keys:
            self.win.toast('Ctrl-click headers to select nodes first.')
            return
        name = (
            ''
            if remove
            else ask(
                self,
                'Group nodes',
                'Group name • drag any member to move them together',
                by_id(self.win.doc, keys[0])['group'],
            )
        )
        if name is not None:
            self.win.change(
                lambda d: [n.update(group=name) for n in d['nodes'] if n['id'] in keys], geometry=True
            )

    def duplicate(self, keys):
        if not keys:
            return
        ids = {key: uid() for key in keys}

        def copy(doc):
            items = [
                dict(deepcopy(n), id=ids[n['id']], x=n['x'] + 38, y=n['y'] + 55, group='')
                for n in doc['nodes']
                if n['id'] in keys
            ]
            edges = [
                {**e, 'from': ids[e['from']], 'to': ids[e['to']]}
                for e in doc['links']
                if e['from'] in keys and e['to'] in keys
            ]
            doc['nodes'].extend(items)
            doc['links'].extend(edges)

        if self.win.change(copy):
            self.view.board.clearSelection()
            for key in ids.values():
                self.view.tiles[key].setSelected(True)

    def delete(self, keys):
        if not keys:
            return
        if len(keys) > 1 and not confirm(
            self, 'Remove nodes', f'Delete {len(keys)} nodes and their wires?', 'Delete', True
        ):
            return

        def remove(doc):
            doc['nodes'] = [n for n in doc['nodes'] if n['id'] not in keys]
            doc['links'] = [e for e in doc['links'] if not ({e['from'], e['to']} & set(keys))]

        self.win.change(remove)
