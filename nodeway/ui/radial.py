"""Vector wheel. The insertion point and the clamped on-screen centre are independent."""

import math

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPainterPath, QPen, QRadialGradient, QRegion
from PySide6.QtWidgets import QWidget

from .icons import pix
from .theme import Tone, font
from .widgets import gradient


def ring(parent, pos, items, title='Actions'):
    wheel = Radial(parent, items, title)
    parent._wheel = wheel
    bounds = QGuiApplication.screenAt(pos) or parent.screen()
    bounds = bounds.availableGeometry()
    x = max(bounds.left(), min(pos.x() - wheel.r, bounds.right() - wheel.width()))
    y = max(bounds.top(), min(pos.y() - wheel.r, bounds.bottom() - wheel.height()))
    wheel.move(x, y)
    wheel.show()
    wheel.setFocus()
    wheel.animate()
    return wheel


class Radial(QWidget):
    r = 185

    def __init__(self, parent, items, title):
        super().__init__(parent, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setFixedSize(self.r * 2, self.r * 2)
        # Non-composited X11 sessions do not honour translucent top-level pixels.
        if QGuiApplication.platformName() == 'xcb':
            self.setMask(QRegion(self.r - 171, self.r - 171, 342, 342, QRegion.Ellipse))
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.cfg = parent.window().cfg
        self.stack = [(title, items)]
        self.index = -1
        self.locked = -2
        self.dwell = QTimer(self)
        self.dwell.setSingleShot(True)
        self.dwell.timeout.connect(self.activate)
        self.anim = QVariantAnimation(self)
        self.anim.setDuration(145)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.anim.valueChanged.connect(self.scale_view)
        self.zoom = 1.0

    @property
    def items(self):
        return self.stack[-1][1]

    def scale_view(self, v):
        self.zoom = v
        self.update()

    def animate(self):
        if Tone.motion:
            self.anim.stop()
            self.anim.setStartValue(0.81)
            self.anim.setEndValue(1.0)
            self.anim.start()
        self.update()

    def pick(self, point):
        dx, dy = point.x() - self.r, point.y() - self.r
        distance = math.hypot(dx, dy)
        if distance < 50:
            return -1
        if distance > 173:
            return -2
        fraction = math.atan2(dx, -dy) / (2 * math.pi)
        return math.floor(fraction * len(self.items) + 0.5) % len(self.items)

    def mouseMoveEvent(self, e):
        i = self.pick(e.position())
        if i != self.index:
            self.index = i
            self.dwell.stop()
            if i != self.locked:
                self.locked = -2
            if self.cfg['radial'] == 'Hover' and i >= 0 and self.locked == -2:
                self.dwell.start(max(160, self.cfg['dwell']))
            self.update()

    def mousePressEvent(self, e):
        self.index = self.pick(e.position())
        self.activate()

    def leaveEvent(self, e):
        self.dwell.stop()
        self.index = -2
        self.update()

    def back(self):
        self.dwell.stop()
        if len(self.stack) > 1:
            self.stack.pop()
            self.index = -1
            self.animate()
        else:
            self.close()

    def activate(self):
        self.dwell.stop()
        if self.index == -1:
            self.back()
            return
        if self.index < 0:
            self.close()
            return
        _, name, action, *_ = self.items[self.index]
        if isinstance(action, list):
            self.locked = self.index
            self.stack.append((name, action))
            self.index = -1
            self.animate()
        else:
            self.close()
            QTimer.singleShot(0, action)

    def keyPressEvent(self, e):
        key = e.key()
        count = len(self.items)
        self.dwell.stop()
        if key == Qt.Key_Escape:
            self.close()
        elif key == Qt.Key_Backspace:
            self.back()
        elif key in (Qt.Key_Left, Qt.Key_Up):
            self.index = (self.index - 1) % count
        elif key in (Qt.Key_Right, Qt.Key_Down):
            self.index = (self.index + 1) % count
        elif key in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.activate()
        elif Qt.Key_1 <= key < Qt.Key_1 + count:
            self.index = key - Qt.Key_1
            self.activate()
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(self.r, self.r)
        p.scale(self.zoom, self.zoom)
        shade = QRadialGradient(0, 3, 182)
        shade.setColorAt(0.89, QColor(0, 0, 0, 215))
        shade.setColorAt(1, Qt.transparent)
        p.setPen(Qt.NoPen)
        p.setBrush(shade)
        p.drawEllipse(QPointF(0, 3), 182, 182)
        count = len(self.items)
        angle = 360 / count
        for i, (symbol, name, action, *meta) in enumerate(self.items):
            on = i == self.index
            colour = Tone.bright if on else (meta[0] if meta else '#ececec')
            path = QPainterPath()
            a = 90 - i * angle + angle / 2 - 0.6
            path.arcMoveTo(-169, -169, 338, 338, a)
            path.arcTo(-169, -169, 338, 338, a, -angle + 1.2)
            path.arcTo(-54, -54, 108, 108, a - angle + 1.2, angle - 1.2)
            path.closeSubpath()
            g = QRadialGradient(0, 0, 170)
            for at, c in [
                (0.31, '#1f1f1f'),
                (0.58, Tone.deep if on else '#292929'),
                (0.7, Tone.deep if on else '#303030'),
                (0.707, Tone.mid if on else '#3b3b3b'),
                (0.97, Tone.mid if on else '#303030'),
                (1.0, Tone.bright if on else '#505050'),
            ]:
                g.setColorAt(at, QColor(c))
            p.setBrush(g)
            p.setPen(QPen(QColor(Tone.bright if on else '#616161'), 1.1))
            p.drawPath(path)
            sin, cos = math.sin(math.radians(i * angle)), -math.cos(math.radians(i * angle))
            x, y = sin * 113, cos * 113
            p.drawPixmap(round(x - 11), round(y - 26), pix(symbol, colour, 22))
            p.setPen(QColor('#fff' if on else '#efefef'))
            p.setFont(font(12 if len(name) < 18 else 11, True))
            p.drawText(QRectF(x - 46, y - 1, 92, 37), Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, name)
            p.setPen(QColor('#bcbcbc'))
            p.setFont(font(9, True))
            p.drawText(QRectF(sin * 156 - 8, cos * 156 - 7, 16, 14), Qt.AlignCenter, str(i + 1))
        p.setBrush(gradient(-50, 100, '#555555', (0.48, '#313131'), (0.5, '#242424'), '#181818'))
        p.setPen(QPen(QColor(Tone.bright if self.index == -1 else '#575757'), 1.6))
        p.drawEllipse(QPointF(), 49, 49)
        p.drawPixmap(-11, -24, pix('back' if len(self.stack) > 1 else 'close', Tone.bright, 22))
        p.setPen(QColor('white'))
        p.setFont(font(11, True))
        p.drawText(
            QRectF(-43, 0, 86, 36), Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, self.stack[-1][0]
        )
        p.end()
