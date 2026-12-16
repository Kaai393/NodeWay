"""A reusable native radial popup. It never enters a nested event loop."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from PyQt6.QtCore import QPoint, QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QGuiApplication, QLinearGradient, QPainter, QPen
from PyQt6.QtWidgets import QPushButton, QWidget

from .model import TITLES
from .visuals import ACCENT, COLORS, pixmap

# Clockwise, starting at twelve o'clock. Groups are the same at every zoom.
GROUPS = (
    ("Text", "text", ("text", "combine", "xml", "display")),
    ("Chat & models", "llm", ("llm", "text_completion", "chat_input", "history", "return")),
    (
        "Images",
        "image",
        ("image", "display_image", "save_image", "read_metadata", "strip_metadata"),
    ),
    ("Stable Horde", "anima", ("anima", "krea", "moss", "size", "lora")),
    ("ST cards", "read_st_card", ("read_st_card", "write_st_card")),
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
        self.clicked.connect(lambda: wheel.pick(index))
        self.choice = None

    def bind(self, choice, center):
        self.choice = choice
        self.setAccessibleName(choice.title if self.index >= 0 else choice.tip)
        self.setToolTip(choice.tip)
        self.setEnabled(choice.target is not None)
        self.move(center.x() - self.width() // 2, center.y() - self.height() // 2)
        self.show()
        self.update()

    def enterEvent(self, event):
        if self.isEnabled():
            self.wheel.highlight(self.index)
        super().enterEvent(event)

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
            wash.setAlpha(78 if self.isDown() else 36)
            p.setBrush(wash)
        else:
            p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(tint if hot or center else QColor("#898989"), 2 if hot else 1))
        p.drawRoundedRect(r.adjusted(1, 1, -1, -1), r.height() / 2, r.height() / 2)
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
            p.drawPixmap(40, 21, pixmap(c.symbol, c.tint, 30))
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
            p.drawText(44, 3, 136, 44, Qt.AlignmentFlag.AlignVCenter, c.title)
            if c.branch:
                p.drawPixmap(179, 17, pixmap("next", c.tint, 16))
            else:
                font.setPixelSize(11)
                font.setBold(False)
                p.setFont(font)
                p.setPen(QColor("#bcbcbc"))
                p.drawText(178, 3, 16, 44, Qt.AlignmentFlag.AlignCenter, str(self.index + 1))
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
        self.update()

    def highlight(self, index):
        if self.current != index:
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
            self.stack.pop()
            self.arrange()
        else:
            self.close()

    def hideEvent(self, event):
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
            direction = 1 if key in (Qt.Key.Key_Right, Qt.Key.Key_Down) else -1
            choices = self.stack[-1][1]
            active = [i for i, c in enumerate(choices) if c.target]
            if active:
                ix = (
                    (active.index(self.current) + direction) % len(active)
                    if self.current in active
                    else (0 if direction == 1 else -1)
                )
                self.highlight(active[ix])
        else:
            super().keyPressEvent(event)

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
        for i, petal in enumerate(self.petals):
            if petal.choice:
                dest = QPointF(petal.geometry().center())
                p.setPen(QPen(QColor(0, 0, 0, 155), 5))
                p.drawLine(origin, dest)
                color = petal.choice.tint if self.current == i else "#858585"
                p.setPen(QPen(QColor(color), 2))
                p.drawLine(origin, dest)
        p.end()
