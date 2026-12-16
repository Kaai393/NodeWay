"""Scene interaction and vector rendering. Text widgets keep native focus and selection."""

from __future__ import annotations

from math import floor

from PyQt6.QtCore import QPoint, QPointF, QRectF, Qt
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QKeySequence,
    QPainter,
    QPainterPath,
    QPen,
)
from PyQt6.QtWidgets import (
    QApplication,
    QGraphicsDropShadowEffect,
    QGraphicsItem,
    QGraphicsScene,
    QGraphicsView,
    QMenu,
    QPlainTextEdit,
)

from .cards import Card
from .model import node_by_id
from .visuals import ACCENT, COLORS, pixmap


def wire(start: QPointF, end: QPointF) -> QPainterPath:
    curve = QPainterPath(start)
    bend = max(56, abs(end.x() - start.x()) * 0.52)
    curve.cubicTo(start + QPointF(bend, 0), end - QPointF(bend, 0), end)
    return curve


class SocketLayer(QGraphicsItem):
    """A proxy's child shares its stacking order, even when only half a dot is covered."""

    def __init__(self, canvas, proxy):
        super().__init__(proxy)
        self.canvas = canvas
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)

    def boundingRect(self):
        return self.parentItem().boundingRect().adjusted(-10, -10, 10, 10)

    def shape(self):
        # Socket hit testing is handled by the view, not by the graphics scene.
        return QPainterPath()

    def paint(self, painter, option, widget=None):
        card = self.parentItem().widget()
        painter.setPen(QPen(QColor("#121212"), 2.4))
        for (output, name), y in card.sockets.items():
            pos = QPointF(card.width() if output else 0, y)
            tint = self.canvas.linked_color(card.key, output, name)
            painter.setBrush(QBrush(QColor(tint)))
            painter.drawEllipse(pos, 6.8, 6.8)
            if tint == "#858585":
                painter.setBrush(QBrush(QColor("#252525")))
                painter.drawEllipse(pos, 3.3, 3.3)


class Canvas(QGraphicsView):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.setScene(QGraphicsScene(self))
        self.setSceneRect(-150000, -150000, 300000, 300000)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFrameShape(QGraphicsView.Shape.NoFrame)
        self.setRenderHints(
            QPainter.RenderHint.Antialiasing
            | QPainter.RenderHint.TextAntialiasing
            | QPainter.RenderHint.SmoothPixmapTransform
        )
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.FullViewportUpdate)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setMouseTracking(True)
        self.cards = {}
        self.marked = set()
        self.groups = {}
        self.link_colors = {}
        self.selected = self.moving = self.panning = self.pending = None
        self.cursor_pos = QPointF()
        self.z = 1

    def rebuild(self):
        previous = {key: proxy.zValue() for key, proxy in self.cards.items()}
        self.scene().clear()
        self.cards.clear()
        self.groups.clear()
        self.moving = self.panning = self.pending = None
        self.viewport().unsetCursor()
        self.z += 1
        for node in self.app.doc["nodes"]:
            w = Card(self.app, node)
            proxy = self.scene().addWidget(w)
            shadow = QGraphicsDropShadowEffect()
            shadow.setBlurRadius(17)
            shadow.setOffset(0, 5)
            shadow.setColor(QColor(0, 0, 0, 125))
            proxy.setGraphicsEffect(shadow)
            proxy.setPos(node["x"], node["y"])
            proxy.setZValue(self.z if self.selected == node["id"] else previous.get(node["id"], 1))
            self.cards[node["id"]] = proxy
            SocketLayer(self, proxy)
            if group := node.get("group"):
                self.groups.setdefault(group["id"], (group["name"], []))[1].append(node["id"])
        self.link_colors = {
            (edge["to"], edge["input"]): self.cards[edge["from"]].widget().color
            for edge in self.app.doc["links"]
        }
        self.marked.intersection_update(self.cards)
        if self.selected not in self.cards:
            self.selected = None
            self.marked.clear()
        elif self.selected not in self.marked:
            self.marked = {self.selected}
        for _, keys in self.groups.values():
            if self.marked.intersection(keys):
                self.marked.update(keys)
        self.viewport().update()

    def zoom(self, factor):
        z = self.transform().m11()
        target = max(0.08, min(2.5, z * factor))
        self.scale(target / z, target / z)
        self.app.zoom_label.setText(f"{target:.0%}")

    def fit(self):
        box = self.scene().itemsBoundingRect()
        self.resetTransform()
        if not box.isNull():
            if self.groups:
                box = box.adjusted(-10, -30, 10, 10)
            pad = 36 if self.width() < 860 or self.height() < 570 else 80
            self.zoom(
                min(1.0, (self.width() - pad) / box.width(), (self.height() - pad) / box.height())
            )
            self.centerOn(box.center())
        else:
            self.centerOn(0, 0)
            self.zoom(1)

    def center(self):
        return self.mapToScene(self.viewport().rect().center())

    def wheelEvent(self, event):
        hit = self.itemAt(event.position().toPoint())
        if hit and not event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            focus = self.scene().focusItem()
            if (
                focus
                and hasattr(focus, "widget")
                and isinstance(focus.widget().focusWidget(), QPlainTextEdit)
            ):
                return super().wheelEvent(event)
        self.zoom(1.12 if event.angleDelta().y() > 0 else 1 / 1.12)
        event.accept()

    def socket_pos(self, key, output, port):
        item = self.cards[key]
        w = item.widget()
        return item.pos() + QPointF(w.width() if output else 0, w.sockets[output, port])

    def socket_at(self, pos):
        # Skip entire cards before examining individual sockets on large graphs.
        best = None
        distance = 13**2
        nearby = QRectF(pos.x() - 13, pos.y() - 13, 26, 26)
        # Qt returns the topmost proxy first. An opaque card blocks underlying hits.
        for proxy in self.scene().items(nearby, Qt.ItemSelectionMode.IntersectsItemBoundingRect):
            if proxy.parentItem() is not None:
                continue
            key = proxy.widget().key
            box = proxy.sceneBoundingRect()
            for (output, name), y in proxy.widget().sockets.items():
                x = box.right() if output else box.left()
                d = (x - pos.x()) ** 2 + (box.top() + y - pos.y()) ** 2
                if d < distance:
                    best, distance = (key, output, name), d
            if best or box.contains(pos):
                break
        return best

    def linked_color(self, key, output, port):
        if output:
            return self.cards[key].widget().color
        return self.link_colors.get((key, port), "#858585")

    def drawBackground(self, painter, rect):
        painter.fillRect(rect, QColor("#181818"))
        step = (
            22 if self.transform().m11() > 0.45 else (66 if self.transform().m11() > 0.2 else 132)
        )
        painter.setPen(QPen(QColor("#383838"), 1.8))
        start, top = floor(rect.left() / step) * step, floor(rect.top() / step) * step
        painter.drawPoints(
            [
                QPoint(x, y)
                for x in range(start, int(rect.right()) + 1, step)
                for y in range(top, int(rect.bottom()) + 1, step)
            ]
        )
        painter.save()
        group_font = QFont(self.font())
        group_font.setPixelSize(14)
        group_font.setBold(True)
        painter.setFont(group_font)
        for title, keys in self.groups.values():
            box = QRectF()
            for key in keys:
                box = box.united(self.cards[key].sceneBoundingRect())
            box.adjust(-19, -38, 19, 19)
            if not rect.intersects(box):
                continue
            active = bool(self.marked.intersection(keys))
            painter.setPen(
                QPen(QColor(ACCENT if active else "#717171"), 1.5, Qt.PenStyle.DashLine)
            )
            painter.setBrush(QColor(255, 255, 255, 12))
            painter.drawRoundedRect(box, 13, 13)
            painter.setPen(QColor(ACCENT if active else "#ccc"))
            painter.drawPixmap(
                box.topLeft().toPoint() + QPoint(14, 11), pixmap("group", ACCENT, 16)
            )
            name = painter.fontMetrics().elidedText(
                title, Qt.TextElideMode.ElideRight, int(box.width() - 56)
            )
            painter.drawText(box.adjusted(39, 10, -10, 0), Qt.AlignmentFlag.AlignTop, name)
        painter.restore()
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for link in self.app.doc["links"]:
            a, b = link["from"], link["to"]
            try:
                start = self.socket_pos(a, True, link["port"])
                end = self.socket_pos(b, False, link["input"])
            except KeyError:  # a queued scene rebuild is pending
                continue
            line = wire(start, end)
            if not line.controlPointRect().adjusted(-3, -3, 3, 3).intersects(rect):
                continue
            painter.setPen(QPen(QColor("#101010"), 5))
            painter.drawPath(line)
            painter.setPen(QPen(QColor(self.cards[a].widget().color), 2.7))
            painter.drawPath(line)
        if self.pending:
            start = self.socket_pos(*self.pending)
            a, b = (start, self.cursor_pos) if self.pending[1] else (self.cursor_pos, start)
            painter.setPen(QPen(QColor(ACCENT), 2.6, Qt.PenStyle.DashLine))
            painter.drawPath(wire(a, b))

    def empty_guide(self, painter):
        painter.save()
        painter.resetTransform()
        painter.translate(QPointF(self.viewport().rect().center()))
        painter.setPen(QPen(QColor("#707070"), 2, Qt.PenStyle.DotLine))
        painter.drawLine(-80, -58, 80, -58)
        for x, kind in ((-80, "text"), (0, "combine"), (80, "display")):
            painter.setBrush(QColor("#313131"))
            painter.setPen(QPen(QColor("#505050"), 1.4))
            painter.drawRoundedRect(QRectF(x - 23, -81, 46, 46), 7, 7)
            painter.drawPixmap(x - 11, -69, pixmap(kind, COLORS[kind], 22))
        font = QFont(self.font())
        font.setPixelSize(21)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor("#ededed"))
        painter.drawText(
            QRectF(-260, -9, 520, 32), Qt.AlignmentFlag.AlignCenter, "Start a workflow"
        )
        font.setPixelSize(14)
        font.setBold(False)
        painter.setFont(font)
        painter.setPen(QColor("#bdbdbd"))
        for y, line in [
            (36, "Double-click here to add a Text Input."),
            (59, "Right-click for Nodes or use the Node Palette."),
            (82, "Open Examples in the Workflow Library to start from a template."),
        ]:
            painter.drawText(QRectF(-280, y, 560, 24), Qt.AlignmentFlag.AlignCenter, line)
        painter.restore()

    def drawForeground(self, painter, rect):
        if not self.cards:
            self.empty_guide(painter)
        for key in self.marked.intersection(self.cards):
            proxy = self.cards[key]
            painter.setPen(QPen(QColor(proxy.widget().color), 1.6))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(proxy.sceneBoundingRect().adjusted(-2, -2, 2, 2), 10, 10)

    def select(self, key, toggle=False):
        keys = {key} if key else set()
        for _, members in self.groups.values():
            if key in members:
                keys = set(members)
                break
        if toggle:
            self.marked.symmetric_difference_update(keys)
        else:
            self.marked = keys
        self.selected = key if key in self.marked else next(iter(self.marked), None)
        if self.selected in self.cards:
            self.z += 1
            self.cards[self.selected].setZValue(self.z)
        self.viewport().update()

    def select_all(self):
        self.marked = set(self.cards)
        self.selected = next(iter(self.cards), None)
        self.viewport().update()

    def move_selection(self, delta):
        origins = self.moving[1]
        dx = max(
            -100000 - min(p.x() for p in origins.values()),
            min(100000 - max(p.x() for p in origins.values()), delta.x()),
        )
        dy = max(
            -100000 - min(p.y() for p in origins.values()),
            min(100000 - max(p.y() for p in origins.values()), delta.y()),
        )
        for key, origin in origins.items():
            self.cards[key].setPos(origin + QPointF(dx, dy))

    def finish_connection(self, end):
        start = self.pending
        self.pending = None
        self.viewport().update()
        if start == end:
            self.app.notify("Ready")
            return
        if start[1] == end[1]:
            self.app.notify("Connect an output to an input.", True)
            return
        source, target = (start, end) if start[1] else (end, start)
        self.app.wire(source[0], source[2], target[0], target[2])

    def mousePressEvent(self, event):
        point = event.position().toPoint()
        pos = self.mapToScene(point)
        item = self.itemAt(point)
        socket = self.socket_at(pos)
        left = event.button() == Qt.MouseButton.LeftButton
        if left and socket:
            if self.pending:
                self.finish_connection(socket)
            else:
                self.pending = socket
                self.cursor_pos = pos
                self.app.notify("Select the other socket · Esc cancels")
            return
        if left and self.pending:
            self.pending = None
            self.app.notify("Ready")
            self.viewport().update()
            return
        if (left and not item) or event.button() == Qt.MouseButton.MiddleButton:
            self.scene().clearFocus()
            self.select(None)
            self.panning = point
            self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
            return
        if left and item in self.cards.values():
            widget = item.widget()
            local = pos - item.pos()
            header = local.y() < 44 and local.x() < widget.width() - 72
            if header and event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                self.scene().clearFocus()
                self.select(widget.key, toggle=True)
                self.app.notify(f"{len(self.marked)} selected · Right-click a header to group")
                return
            if widget.key not in self.marked or local.y() >= 44:
                self.select(widget.key)
            if header:
                self.scene().clearFocus()
                self.selected = widget.key
                self.moving = (pos, {k: self.cards[k].pos() for k in self.marked})
                self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
                return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        point = event.position().toPoint()
        if event.button() == Qt.MouseButton.LeftButton and not self.itemAt(point):
            self.panning = None
            self.viewport().unsetCursor()
            self.app.add_node("text", self.mapToScene(point) - QPointF(153, 120))
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def mouseMoveEvent(self, event):
        point = event.position().toPoint()
        pos = self.mapToScene(point)
        if self.moving:
            self.move_selection(pos - self.moving[0])
        elif self.panning is not None:
            delta = point - self.panning
            self.panning = point
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - delta.x())
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - delta.y())
        elif self.pending:
            self.cursor_pos = pos
        elif self.socket_at(pos):
            self.viewport().setCursor(Qt.CursorShape.CrossCursor)
        else:
            self.viewport().unsetCursor()
            return super().mouseMoveEvent(event)
        self.viewport().update()

    def mouseReleaseEvent(self, event):
        self.viewport().unsetCursor()
        if self.moving:
            _, origins = self.moving
            self.moving = None
            nodes = []
            for n in self.app.doc["nodes"]:
                if n["id"] in origins:
                    pos = self.cards[n["id"]].pos()
                    n = {**n, "x": round(pos.x()), "y": round(pos.y())}
                nodes.append(n)
            self.app.apply({**self.app.doc, "nodes": nodes}, redraw=False)
        elif self.panning is not None:
            self.panning = None
        elif self.pending:
            socket = self.socket_at(self.mapToScene(event.position().toPoint()))
            if socket and socket != self.pending:
                self.finish_connection(socket)
        else:
            super().mouseReleaseEvent(event)

    def contextMenuEvent(self, event):
        spot = self.mapToScene(event.pos())
        socket = self.socket_at(spot)
        item = self.itemAt(event.pos())
        if socket:
            self.pending = None
            menu = QMenu(self)
            disconnect = menu.addAction("Disconnect " + ("output" if socket[1] else "input"))
            if menu.exec(event.globalPos()) == disconnect:
                self.app.disconnect(*socket)
        elif item in self.cards.values():
            if (spot - item.pos()).y() < 44:
                self.app.node_menu(item.widget().key, event.globalPos())
            else:
                super().contextMenuEvent(event)
        elif not item:
            self.pending = None
            self.scene().clearFocus()
            self.viewport().update()
            self.app.add_menu(event.globalPos(), spot)
            event.accept()
        else:
            super().contextMenuEvent(event)

    def keyPressEvent(self, event):
        if event.matches(QKeySequence.StandardKey.Paste):
            mime = QApplication.clipboard().mimeData()
            node = node_by_id(self.app.doc, self.selected)
            if (
                node
                and node["kind"] in ("image", "write_st_card")
                and mime
                and (mime.hasImage() or mime.hasFormat("image/png") or mime.hasUrls())
            ):
                self.app.load_image(self.selected, True)
                event.accept()
                return
        if event.key() == Qt.Key.Key_Escape:
            self.pending = None
            self.select(None)
            self.app.notify("Ready")
        elif self.scene().focusItem():
            super().keyPressEvent(event)
        elif event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace) and self.selected:
            self.app.delete_node(self.selected)
        elif (
            event.key() == Qt.Key.Key_D
            and self.selected
            and event.modifiers() & Qt.KeyboardModifier.ControlModifier
        ):
            self.app.duplicate_node(self.selected)
        elif event.matches(QKeySequence.StandardKey.SelectAll):
            self.select_all()
        elif event.key() == Qt.Key.Key_F:
            self.fit()
        else:
            super().keyPressEvent(event)
