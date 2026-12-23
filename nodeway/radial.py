"""A reusable native radial popup. It never enters a nested event loop."""

from __future__ import annotations

from dataclasses import dataclass
from math import atan2, degrees, hypot
from typing import Callable

from PyQt6.QtCore import (
    QEasingCurve,
    QPoint,
    QPointF,
    QRectF,
    Qt,
    QTimer,
    QVariantAnimation,
)
from PyQt6.QtGui import (
    QColor,
    QCursor,
    QFont,
    QGuiApplication,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
)
from PyQt6.QtWidgets import QPushButton, QWidget

from .model import TITLES
from .visuals import ACCENT, COLORS, pixmap

# Clockwise, starting at twelve o'clock. Groups are the same at every zoom.
GROUPS = (
    (
        "Text",
        "text",
        ("text", "read_text", "combine", "xml", "save_text", "display", "template", "escape"),
    ),
    ("Text tools", "replace", ("replace", "extract", "filter", "normalize", "truncate", "case", "wrap", "split")),
    (
        "Lines",
        "sort",
        ("sort", "shuffle", "number", "slice", "indent", "join", "dedupe", "reverse"),
    ),
    (
        "Utilities",
        "stats",
        ("stats", "wordfreq", "diff", "listfilter", "repeat", "pad", "interleave", "hash"),
    ),
    (
        "Chat & models",
        "llm",
        ("llm", "text_completion", "chat_input", "history", "return", "jsonfmt", "jsonget", "mdtext"),
    ),
    (
        "Images & cards",
        "image",
        (
            "image",
            "display_image",
            "save_image",
            "read_metadata",
            "strip_metadata",
            "postprocessing",
            "read_st_card",
            "write_st_card",
        ),
    ),
    ("Stable Horde", "anima", ("anima", "krea", "moss", "size", "lora")),
    ("Wildcards", "wildcards_read", ("wildcards_read", "wildcards_write")),
)


@dataclass(frozen=True)
class Choice:
    title: str
    symbol: str
    target: Callable | tuple[Choice, ...] | None
    tint: str = ACCENT
    tip: str = ""

    @property
    def branch(self):
        return isinstance(self.target, tuple)


def node_groups(add):
    return tuple(
        Choice(
            name,
            symbol,
            tuple(Choice(TITLES[k], k, lambda kind=k: add(kind), COLORS[k]) for k in kinds),
            COLORS[symbol],
        )
        for name, symbol, kinds in GROUPS
    )


# Explicit positions keep long horizontal labels readable without intersections.
RING = ((0, -153), (179, -94), (220, 0), (179, 94), (0, 153), (-179, 94), (-220, 0), (-179, -94))
POSITIONS = {
    1: (0,),
    2: (2, 6),
    3: (0, 3, 5),
    4: (0, 2, 4, 6),
    5: (0, 1, 3, 5, 7),
    6: (0, 1, 3, 4, 5, 7),
    7: (0, 1, 2, 3, 5, 6, 7),
    8: tuple(range(8)),
}


class Petal(QPushButton):
    """A real accessible button with hand-painted double edges and a lens highlight."""

    def __init__(self, wheel, index):
        super().__init__(wheel)
        self.wheel, self.index = wheel, index
        self.setFixedSize(*((208, 52) if index >= 0 else (110, 110)))
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.drag = False
        self.clicked.connect(lambda: wheel.pick(index))
        self.choice = None

    def bind(self, choice, center):
        self.choice = choice
        self.setAccessibleName(choice.title if self.index >= 0 else choice.tip)
        self.setToolTip(
            choice.tip or ("Hover to open · Right-click to go back" if choice.branch else "")
        )
        self.setEnabled(choice.target is not None)
        self.move(center.x() - self.width() // 2, center.y() - self.height() // 2)
        self.show()
        self.update()

    def enterEvent(self, event):
        if self.isEnabled():
            self.wheel.highlight(self.index)
        super().enterEvent(event)

    def mousePressEvent(self, event):
        self.wheel.hover.stop()
        self.drag = False
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.index == -1 and event.buttons() & Qt.MouseButton.LeftButton:
            point = self.mapToParent(event.position().toPoint())
            self.drag = self.drag or not self.rect().contains(event.position().toPoint())
            if self.drag:
                self.wheel.highlight(self.wheel.direction(point))
                event.accept()
                return
        if self.choice and self.choice.branch and not event.buttons():
            # Only real pointer motion arms a submenu. An opening wheel under a
            # stationary cursor (e.g. near a screen edge) never drills down itself.
            self.wheel.highlight(self.index)
            if not self.wheel.hover.isActive():
                self.wheel.hover.start()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self.drag and event.button() == Qt.MouseButton.LeftButton:
            self.setDown(False)
            self.drag = False
            index = self.wheel.direction(self.mapToParent(event.position().toPoint()))
            if index is not None:
                self.wheel.pick(index)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        c = self.choice
        if not c:
            return
        center = self.index == -1
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(4, 3, -4, -5)
        tint = QColor(c.tint)
        hot = self.wheel.current == self.index and self.isEnabled()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 116))
        p.drawRoundedRect(r.adjusted(-2, 0, 2, 4), r.height() / 2, r.height() / 2)
        g = QLinearGradient(r.topLeft(), r.bottomLeft())
        for pos, color in ((0, "#626262"), (0.48, "#424242"), (0.53, "#393939"), (1, "#282828")):
            g.setColorAt(pos, QColor(color))
        p.setBrush(g)
        p.setPen(QPen(QColor("#0c0c0c"), 2.6))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        if hot:
            wash = QColor(tint)
            wash.setAlpha(103 if self.isDown() else 60)
            p.setBrush(wash)
        else:
            p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(tint if hot or center else QColor("#898989"), 2 if hot else 1))
        p.drawRoundedRect(r.adjusted(1, 1, -1, -1), r.height() / 2, r.height() / 2)
        # A lens reflection on the upper bevel keeps the floating buttons legible.
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 82 if hot else 48), 1.25))
        if center:
            p.drawArc(r.adjusted(4, 4, -4, -4), 36 * 16, 108 * 16)
        else:
            p.drawLine(25, 6, self.width() - 25, 6)
        if not self.isEnabled():
            p.setOpacity(0.42)
        if self.isDown():
            p.translate(0, 1)
        font = QFont(self.font())
        font.setPixelSize(13)
        font.setBold(True)
        p.setFont(font)
        p.setPen(QColor("#ffffff"))
        if center:
            active = self.wheel.current
            symbol, color = c.symbol, c.tint
            if active is not None and active >= 0 and self.wheel.petals[active].choice:
                focus = self.wheel.petals[active].choice
                symbol, color = focus.symbol, focus.tint
            p.drawPixmap(40, 21, pixmap(symbol, color, 30))
            text = p.fontMetrics().elidedText(c.title, Qt.TextElideMode.ElideRight, 89)
            p.drawText(8, 54, 94, 22, Qt.AlignmentFlag.AlignCenter, text)
            font.setPixelSize(10)
            font.setBold(False)
            p.setFont(font)
            p.setPen(QColor("#cbcbcb"))
            p.drawText(
                8,
                74,
                94,
                16,
                Qt.AlignmentFlag.AlignCenter,
                "Back" if len(self.wheel.stack) > 1 else "Close",
            )
        else:
            p.drawPixmap(18, 15, pixmap(c.symbol, c.tint, 20))
            if p.fontMetrics().horizontalAdvance(c.title) > 130:
                font.setPixelSize(12)
                font.setBold(False)
                p.setFont(font)
            title = p.fontMetrics().elidedText(c.title, Qt.TextElideMode.ElideRight, 132)
            p.drawText(44, 3, 134, 44, Qt.AlignmentFlag.AlignVCenter, title)
            if c.branch:
                p.drawPixmap(186, 19, pixmap("next", c.tint, 12))
            font.setPixelSize(11)
            font.setBold(False)
            p.setFont(font)
            p.setPen(tint if hot else QColor("#d0d0d0"))
            p.drawText(
                172 if c.branch else 178,
                3,
                16,
                44,
                Qt.AlignmentFlag.AlignCenter,
                str(self.index + 1),
            )
        p.end()


class RadialMenu(QWidget):
    def __init__(self, owner):
        super().__init__(
            owner,
            Qt.WindowType.Popup
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.NoDropShadowWindowHint,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_NoMouseReplay)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setFixedSize(660, 370)
        self.stack = []
        self.current = None
        self.hub = Petal(self, -1)
        self.petals = [Petal(self, i) for i in range(8)]
        self.hover = QTimer(self)
        self.hover.setInterval(410)
        self.hover.setSingleShot(True)
        self.hover.timeout.connect(self.hover_open)
        self.motion = QVariantAnimation(self)
        self.motion.setStartValue(0.91)
        self.motion.setEndValue(1.0)
        self.motion.setDuration(125)
        self.motion.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.motion.valueChanged.connect(self.deploy)

    def deploy(self, factor):
        if not self.stack:
            return
        slots = POSITIONS[len(self.stack[-1][1])]
        for button, slot in zip(self.petals, slots):
            if button.choice:
                center = self.rect().center() + QPoint(*RING[slot]) * factor
                button.move(center - QPoint(button.width() // 2, button.height() // 2))
        self.update()

    def hover_open(self):
        index = self.current
        if index is not None and index >= 0 and self.stack:
            petal = self.petals[index]
            if (
                petal.choice
                and petal.choice.branch
                and petal.rect().contains(petal.mapFromGlobal(QCursor.pos()))
            ):
                self.pick(index)

    def direction(self, point):
        """Nearest spoke of the elliptical ring, with a safe dead zone in the hub."""
        if not self.stack or not self.rect().contains(point):
            return None
        center = self.rect().center()
        delta = point - center
        if hypot(delta.x(), delta.y()) < 64:
            return None
        if (petal := self.childAt(point)) in self.petals:
            return petal.index if petal.isEnabled() else None

        def score(petal):
            vector = petal.geometry().center() - center
            x, y = vector.x() / 220, vector.y() / 153
            return (delta.x() * x / 220 + delta.y() * y / 153) / max(hypot(x, y), 0.1)

        closest = max((p for p in self.petals if p.choice), key=score)
        return closest.index if closest.isEnabled() else None

    def open_at(self, point, title, choices):
        self.stack = [(title, tuple(choices))]
        rect = (QGuiApplication.screenAt(point) or self.parentWidget().screen()).availableGeometry()
        x = max(rect.left(), min(point.x() - self.width() // 2, rect.right() - self.width() + 1))
        y = max(rect.top(), min(point.y() - self.height() // 2, rect.bottom() - self.height() + 1))
        self.move(x, y)
        self.arrange()
        self.show()
        self.raise_()
        self.setFocus(Qt.FocusReason.PopupFocusReason)

    def arrange(self):
        self.motion.stop()
        self.hover.stop()
        title, choices = self.stack[-1]
        self.current = None
        self.setAccessibleName(title)
        mid = self.rect().center()
        nested = len(self.stack) > 1
        self.hub.bind(
            Choice(
                title, "prev" if nested else "brand", self.back, tip="Back" if nested else "Close"
            ),
            mid,
        )
        for i, button in enumerate(self.petals):
            if i < len(choices):
                slot = POSITIONS[len(choices)][i]
                button.bind(choices[i], mid + QPoint(*RING[slot]))
            else:
                button.hide()
                button.choice = None
        self.deploy(0.91)
        self.motion.start()
        self.hub.setToolTip(
            "Drag from here toward a command, or click to " + ("go back" if nested else "close")
        )
        self.update()

    def highlight(self, index):
        if self.current != index:
            self.hover.stop()
            self.current = index
            self.update()
            self.hub.update()
            for petal in self.petals:
                petal.update()

    def pick(self, index):
        if not self.stack:
            return
        if index < 0:
            self.back()
            return
        choices = self.stack[-1][1]
        if index >= len(choices):
            return
        c = choices[index]
        if c.branch:
            self.stack.append((c.title, c.target))
            self.arrange()
        elif c.target:
            self.close()
            c.target()

    def back(self):
        if len(self.stack) > 1:
            _, previous = self.stack.pop()
            self.arrange()
            self.highlight(
                next((i for i, c in enumerate(self.stack[-1][1]) if c.target is previous), None)
            )
        else:
            self.close()

    def hideEvent(self, event):
        self.hover.stop()
        self.motion.stop()
        self.stack.clear()
        for petal in self.petals:
            petal.choice = None
        super().hideEvent(event)

    def keyPressEvent(self, event):
        key = event.key()
        if key == Qt.Key.Key_Escape:
            self.close()
        elif key == Qt.Key.Key_Backspace:
            self.back()
        elif Qt.Key.Key_1 <= key <= Qt.Key.Key_8:
            self.pick(key - Qt.Key.Key_1)
        elif key in (Qt.Key.Key_Enter, Qt.Key.Key_Return, Qt.Key.Key_Space):
            if self.current is not None:
                self.pick(self.current)
        elif self.stack and key in (
            Qt.Key.Key_Left,
            Qt.Key.Key_Up,
            Qt.Key.Key_Right,
            Qt.Key.Key_Down,
        ):
            self.step(1 if key in (Qt.Key.Key_Right, Qt.Key.Key_Down) else -1)
        elif self.stack and event.text().isalpha():
            self.step(1, event.text().casefold())
        else:
            super().keyPressEvent(event)

    def step(self, direction, initial=""):
        self.hover.stop()
        choices = self.stack[-1][1]
        active = [
            i for i, c in enumerate(choices) if c.target and c.title.casefold().startswith(initial)
        ]
        if active:
            ix = (
                (active.index(self.current) + direction) % len(active)
                if self.current in active
                else (0 if direction == 1 else -1)
            )
            self.highlight(active[ix])

    def wheelEvent(self, event):
        if self.stack and event.angleDelta().y():
            self.step(1 if event.angleDelta().y() < 0 else -1)
        event.accept()

    def mousePressEvent(self, event):
        if (
            self.rect().contains(event.position().toPoint())
            and event.button() == Qt.MouseButton.RightButton
        ):
            self.back()
        else:
            self.close()
        event.accept()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        origin = QPointF(self.rect().center())
        ring = QRectF(origin.x() - 62, origin.y() - 62, 124, 124)
        p.setPen(QPen(QColor(0, 0, 0, 116), 3))
        p.setBrush(QColor(25, 25, 25, 220))
        p.drawEllipse(ring)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for i, petal in enumerate(self.petals):
            if not petal.choice:
                continue
            dest = QPointF(petal.geometry().center())
            dx, dy = dest.x() - origin.x(), dest.y() - origin.y()
            distance = hypot(dx, dy)
            start = origin + QPointF(dx, dy) * (62 / distance)
            spoke = QPainterPath(start)
            mid_x = (start.x() + dest.x()) / 2
            spoke.cubicTo(mid_x, start.y(), mid_x, dest.y(), dest.x(), dest.y())
            hot = self.current == i
            color = QColor(petal.choice.tint)
            color.setAlpha(255 if hot else 145 if petal.isEnabled() else 60)
            p.setPen(QPen(QColor(0, 0, 0, 160), 6 if hot else 4))
            p.drawPath(spoke)
            p.setPen(QPen(color, 3 if hot else 1.6))
            p.drawPath(spoke)
            sweep = 23 if hot else 14
            angle = -degrees(atan2(dy, dx)) - sweep / 2
            p.setPen(QPen(color, 4 if hot else 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawArc(ring, int(angle * 16), sweep * 16)
        p.end()
