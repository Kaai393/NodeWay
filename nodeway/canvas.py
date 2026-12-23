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

    def resize_card(self, width, height, final):
        # The proxy handles its own Qt geometry. Our bounding rect follows the
        # proxy too, so notify the scene before changing the embedded widget.
        self.prepareGeometryChange()
        proxy = self.parentItem()
        card = proxy.widget()
        card.metrics.apply(card, width, height, final=final)
        if proxy.size().toSize() != card.size():
            proxy.resize(card.width(), card.height())
        self.update()

    def paint(self, painter, option, widget=None):
        card = self.parentItem().widget()
        painter.setPen(QPen(QColor("#161721"), 2.4))
        for (output, name), y in card.sockets.items():
            pos = QPointF(card.width() if output else 0, y)
            tint = self.canvas.linked_color(card.key, output, name)
            painter.setBrush(QBrush(QColor(tint)))
            painter.drawEllipse(pos, 6.8, 6.8)
            if tint == "#858585":
                painter.setBrush(QBrush(QColor("#252525")))
                painter.drawEllipse(pos, 3.3, 3.3)
        if not card.metrics.collapsed:
            bright = self.canvas.resizing and self.canvas.resizing[0] == card.key
            pen = QPen(QColor(card.color if bright else "#94949a"), 1.7)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            w, h = card.width(), card.height()
            for length in (10, 15):
                painter.drawLine(w - length, h - 6, w - 6, h - length)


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
        self.layers = {}
        self.resizing = None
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
        self.layers.clear()
        self.resizing = None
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
            self.layers[node["id"]] = SocketLayer(self, proxy)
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

    def reset_zoom(self):
        """Return the canvas to exactly 100%, keeping the current center."""
        center = self.center()
        self.resetTransform()
        self.centerOn(center)
        self.app.zoom_label.setText("100%")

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

    def focus_node(self, key):
        self.moving = self.panning = self.pending = None
        self.viewport().unsetCursor()
        self.scene().clearFocus()
        self.select(key)
        box = self.cards[key].sceneBoundingRect()
        self.resetTransform()
        self.zoom(min(1.18, (self.width() - 36) / box.width(), (self.height() - 36) / box.height()))
        self.centerOn(box.center())
        self.app.notify("Node in focus · F fits the full workflow")

    def center(self):
        return self.mapToScene(self.viewport().rect().center())

    def wheelEvent(self, event):
        if self.resizing:
            event.accept()
            return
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
        painter.fillRect(rect, QColor("#14151d"))
        step = (
            22 if self.transform().m11() > 0.45 else (66 if self.transform().m11() > 0.2 else 132)
        )
        painter.setPen(QPen(QColor("#383947"), 1.8))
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
            painter.setPen(QPen(QColor(ACCENT if active else "#717171"), 1.5, Qt.PenStyle.DashLine))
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

    def nudge(self, key, step):
        """Move the selected nodes with the keyboard, one undo step per run."""
        dx = -step if key == Qt.Key.Key_Left else step if key == Qt.Key.Key_Right else 0
        dy = -step if key == Qt.Key.Key_Up else step if key == Qt.Key.Key_Down else 0
        moved, nodes = {}, []
        for n in self.app.doc["nodes"]:
            if n["id"] in self.marked:
                n = {
                    **n,
                    "x": max(-100000, min(100000, n["x"] + dx)),
                    "y": max(-100000, min(100000, n["y"] + dy)),
                }
                moved[n["id"]] = n
            nodes.append(n)
        if moved:
            # Repeated presses coalesce into one undo entry; the cards move
            # directly so no rebuild is needed between steps.
            self.app.apply({**self.app.doc, "nodes": nodes}, redraw=False, group="nudge")
            for node_id, node in moved.items():
                self.cards[node_id].setPos(QPointF(node["x"], node["y"]))
            self.viewport().update()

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

    def resize_hit(self, pos):
        # A few device pixels on either side of the border remain usable at
        # small zoom factors. An upper card always obstructs lower handles.
        scale = self.transform().m11()
        edge = min(9, max(5, 4 / scale))
        grip = min(24, max(17, 11 / scale))
        nearby = QRectF(pos.x() - edge, pos.y() - edge, edge * 2, edge * 2)
        for item in self.scene().items(nearby, Qt.ItemSelectionMode.IntersectsItemBoundingRect):
            if item.parentItem() is not None:
                continue
            card = item.widget()
            box = item.sceneBoundingRect()
            right, bottom = box.right() - pos.x(), box.bottom() - pos.y()
            if not card.metrics.collapsed and pos.y() > box.top() + 44:
                corner = right <= grip and bottom <= grip
                horizontal = right <= edge or corner
                vertical = bottom <= edge or corner
                if horizontal or vertical:
                    return card.key, horizontal, vertical
            if box.contains(pos):
                break
        return None

    @staticmethod
    def resize_cursor(horizontal, vertical):
        if horizontal and vertical:
            return Qt.CursorShape.SizeFDiagCursor
        return Qt.CursorShape.SizeHorCursor if horizontal else Qt.CursorShape.SizeVerCursor

    def resize_to(self, pos, *, final=False, cancel=False):
        key, origin, width, height, horizontal, vertical = self.resizing
        delta = pos - origin if not cancel else QPointF()
        target_width = width + (delta.x() if horizontal else 0)
        target_height = height + (delta.y() if vertical else 0)
        self.layers[key].resize_card(target_width, target_height, final)
        widget = self.cards[key].widget()
        w, h = widget.width(), widget.height()
        if final:
            self.resizing = None
            self.layers[key].update()
            if not cancel and (w, h) != (width, height):
                changes = {}
                if w != width:
                    changes["nodeWidth"] = w if w != widget.metrics.width else None
                if h != height:
                    changes["nodeHeight"] = h if h != widget.metrics.height else None
                self.app.patch(key, changes, redraw=False)
            self.viewport().unsetCursor()
            self.app.notify("Resize cancelled" if cancel else "Ready")
        else:
            self.app.notify(f"{w} × {h}  ·  Esc cancels  ·  Double-click grip to reset")
        self.viewport().update()

    def mousePressEvent(self, event):
        if self.resizing:
            event.accept()
            return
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
        if left and (hit := self.resize_hit(pos)):
            key, horizontal, vertical = hit
            self.scene().clearFocus()
            self.setFocus(Qt.FocusReason.MouseFocusReason)
            self.select(key)
            widget = self.cards[key].widget()
            self.resizing = (key, pos, widget.width(), widget.height(), horizontal, vertical)
            self.layers[key].update()
            self.viewport().setCursor(self.resize_cursor(horizontal, vertical))
            event.accept()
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
        if event.button() == Qt.MouseButton.LeftButton:
            pos = self.mapToScene(point)
            item = self.itemAt(point)
            if item in self.cards.values():
                local = pos - item.pos()
                if local.y() < 44 and local.x() < item.widget().width() - 72:
                    self.focus_node(item.widget().key)
                    event.accept()
                    return
            hit = self.resize_hit(pos)
            if hit and not self.socket_at(pos):
                if self.resizing:
                    self.resize_to(pos, final=True, cancel=True)
                self.app.patch(hit[0], {"nodeWidth": None, "nodeHeight": None})
                self.app.notify("Restored automatic size")
                event.accept()
                return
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
        if self.resizing:
            self.resize_to(pos)
            return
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
        elif not event.buttons() and (hit := self.resize_hit(pos)):
            self.viewport().setCursor(self.resize_cursor(*hit[1:]))
        else:
            self.viewport().unsetCursor()
            return super().mouseMoveEvent(event)
        self.viewport().update()

    def mouseReleaseEvent(self, event):
        if self.resizing:
            if event.button() == Qt.MouseButton.LeftButton:
                self.resize_to(self.mapToScene(event.position().toPoint()), final=True)
            event.accept()
            return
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
        if self.resizing:
            if event.key() == Qt.Key.Key_Escape:
                self.resize_to(QPointF(), final=True, cancel=True)
            event.accept()
            return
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
        elif event.key() in (
            Qt.Key.Key_Left,
            Qt.Key.Key_Right,
            Qt.Key.Key_Up,
            Qt.Key.Key_Down,
        ) and self.marked:
            modifiers = event.modifiers()
            self.nudge(
                event.key(),
                1
                if modifiers & Qt.KeyboardModifier.ShiftModifier
                else 50
                if modifiers & Qt.KeyboardModifier.ControlModifier
                else 10,
            )
            event.accept()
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
