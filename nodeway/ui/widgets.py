"""Shared native controls, contextual help, artwork and one-shot sounds."""

from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QObject,
    QRect,
    QRectF,
    QSize,
    Qt,
    QThread,
    QTimer,
    QUrl,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QCursor,
    QFont,
    QFontMetrics,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPixmap,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractItemView,
    QAbstractSpinBox,
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from .. import ASSETS, media
from .icons import icon, pix
from .theme import BAD, Tone, font


def explain(w, explanation):
    if explanation:
        w.setWhatsThis(explanation)
    return w


def box(name='', pad=0, gap=0, horizontal=False, parent=None):
    w = QFrame(parent)
    if name:
        w.setObjectName(name)
    layout = QHBoxLayout(w) if horizontal else QVBoxLayout(w)
    layout.setContentsMargins(*((pad,) * 4 if isinstance(pad, int) else pad))
    layout.setSpacing(gap)
    return w, layout


def put(layout, *items):
    for widget in items:
        if widget is None:
            layout.addStretch(1)
        elif isinstance(widget, int):
            layout.addSpacing(widget)
        elif isinstance(widget, tuple):
            layout.addWidget(*widget)
        else:
            layout.addWidget(widget)
    return layout


def row(*items, name='', pad=0, gap=6):
    frame, layout = box(name, pad, gap, True)
    put(layout, *items)
    return frame


def clear(layout):
    while layout.count():
        part = layout.takeAt(0)
        if part.widget():
            part.widget().hide()
            part.widget().deleteLater()
        elif part.layout():
            clear(part.layout())


def divider(vertical=False):
    f = QFrame()
    f.setObjectName('line')
    if vertical:
        f.setFixedWidth(1)
    else:
        f.setFixedHeight(1)
    return f


def scroll(container, horizontal=False):
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.NoFrame)
    area.setWidget(container)
    container.setAutoFillBackground(False)
    area.viewport().setAutoFillBackground(False)
    if not horizontal:
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    return area


def lbl(text='', style='', wrap=False, tip=''):
    w = QLabel()
    w.setTextFormat(Qt.PlainText)
    w.setText(str(text))
    if style:
        w.setObjectName(style)
    w.setWordWrap(wrap)
    if wrap:
        w.setMinimumWidth(0)
    return explain(w, tip)


def glyph(name, colour=None, size=17):
    w = lbl()
    w.setPixmap(pix(name, colour or Tone.bright, size))
    w.setFixedSize(size, size)
    return w


def clip(text, width=200, px=None, bold=False):
    return QFontMetrics(font(px, bold)).elidedText(str(text).replace('\n', ' '), Qt.ElideRight, width)


def btn(text='', symbol='', fn=None, tip='', style='', colour='', size=17):
    w = QPushButton(text)
    w.setAutoDefault(False)
    if symbol:
        w.setIcon(icon(symbol, colour or ('white' if style == 'primary' else '#dedede'), size))
        w.setIconSize(QSize(size, size))
    if not text and not style:
        style = 'icon'
    if style:
        w.setObjectName(style)
    if not text:
        w.setFixedSize(max(28, size + 10), max(28, size + 10))
    w.setCursor(Qt.PointingHandCursor)
    if tip:
        w.setToolTip(tip)
    w.setAccessibleName(text or tip or symbol)
    if fn:
        w.clicked.connect(lambda _=False: fn())
    return explain(w, tip or text)


def search(placeholder, fn=None):
    w = QLineEdit()
    w.setPlaceholderText(placeholder)
    w.setClearButtonEnabled(True)
    w.addAction(icon('search', '#9e9e9e', 16), QLineEdit.LeadingPosition)
    if fn:
        w.textChanged.connect(fn)
    return explain(
        w, placeholder + '. Type a few letters to narrow the list. Clear the box to see everything.'
    )


def combo(items, current=None, fn=None, editable=False):
    w = QComboBox()
    w.setEditable(editable)
    w.addItems([str(item) for item in items])
    if current is not None:
        w.setCurrentText(str(current))
    w.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    w.setMinimumContentsLength(6)
    if fn:
        w.currentTextChanged.connect(fn)
    return w


def popup(parent, items, at=None):
    menu = QMenu(parent)

    def populate(m, actions):
        for spec in actions:
            if not spec:
                m.addSeparator()
                continue
            symbol, title, fn = spec[:3]
            ico = icon(symbol, BAD if symbol == 'trash' else '#e1e1e1', 16) if symbol else QIcon()
            if isinstance(fn, list):
                populate(m.addMenu(ico, title), fn)
            else:
                action = m.addAction(ico, title)
                if fn:
                    action.triggered.connect(lambda _=False, fun=fn: fun())
                else:
                    action.setEnabled(False)

    populate(menu, items)
    menu.exec(at or QCursor.pos())
    menu.deleteLater()


def copy_text(text):
    QApplication.clipboard().setText(text)


class Sheet(QDialog):
    def __init__(self, parent, title, symbol='settings', width=520, height=560):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setWindowIcon(icon(symbol, Tone.bright, 24))
        self.outer = QVBoxLayout(self)
        self.outer.setContentsMargins(0, 0, 0, 0)
        self.outer.setSpacing(0)
        self.head = row(
            glyph(symbol, Tone.bright, 21),
            lbl(title, 'title'),
            None,
            name='bar',
            pad=(17, 13, 17, 13),
            gap=10,
        )
        self.body, self.form = box('', 18, 12)
        self.area = scroll(self.body)
        self.form.setAlignment(Qt.AlignTop)
        self.foot, self.buttons = box('foot', (15, 11, 15, 11), 7, True)
        put(self.outer, self.head, (self.area, 1), self.foot)
        geom = self.screen().availableGeometry()
        self.resize(min(width, geom.width() - 32), min(height, geom.height() - 68))

    def actions(self, action='Apply', cancel='Cancel', extras=(), accept=None, danger=False):
        put(self.buttons, *extras, None)
        if cancel:
            put(self.buttons, btn(cancel, fn=self.reject, tip='Close without applying changes.'))
        ok = btn(
            action,
            'check' if not danger else 'trash',
            accept or self.accept,
            style='danger' if danger else 'primary',
        )
        ok.setDefault(True)
        self.buttons.addWidget(ok)
        return ok


def ask(parent, title, caption, initial='', multi=False):
    d = Sheet(parent, title, 'edit', 620 if multi else 430, 425 if multi else 218)
    w = QPlainTextEdit() if multi else QLineEdit()
    if multi:
        w.setPlainText(initial)
        w.setMinimumHeight(210)
    else:
        w.setText(initial)
        w.setMaxLength(180)
    w.selectAll()
    w.setFocus()
    put(d.form, lbl(caption, 'dim', True), w)
    d.actions('OK')
    if d.exec():
        return w.toPlainText() if multi else w.text().strip()
    return None


def confirm(parent, title, text, action='Continue', danger=False):
    d = Sheet(
        parent,
        title,
        'warning' if danger else 'info',
        490,
        min(470, 215 + 25 * (len(text) // 58 + text.count('\n'))),
    )
    put(d.form, lbl(text, '', True))
    ok = d.actions(action, danger=danger)
    if danger:
        ok.setDefault(False)
        d.buttons.itemAt(d.buttons.count() - 2).widget().setFocus()
    return bool(d.exec())


def warn(parent, text, title='Please check'):
    d = Sheet(
        parent, title, 'warning', 465, min(460, 206 + 25 * (len(str(text)) // 52 + str(text).count('\n')))
    )
    message = lbl(str(text), '', True)
    message.setTextInteractionFlags(Qt.TextSelectableByMouse)
    put(d.form, message)
    d.actions('OK', '')
    d.exec()


def view_text(parent, title, content, subtitle='', symbol='file', accept='', danger=False):
    d = Sheet(parent, title, symbol, 760, 680)
    if subtitle:
        put(d.form, lbl(subtitle, 'dim', True))
    out = QPlainTextEdit()
    out.setPlainText(content)
    out.setReadOnly(True)
    out.setMinimumHeight(260)
    d.form.setAlignment(Qt.AlignmentFlag(0))
    put(d.form, (out, 1))
    d.actions(
        accept or 'Close',
        'Cancel' if accept else '',
        [btn('Copy', 'copy', lambda: copy_text(content))],
        danger=danger,
    )
    return bool(d.exec())


@lru_cache(maxsize=12)
def thumbnail(data, width=140, height=100, cover=False):
    # Bound decoding using Pillow before passing data to the GUI.
    pic = media.pixels(data)
    from PIL import Image, ImageOps

    if cover:
        pic = ImageOps.fit(
            pic, (width * 2, height * 2), method=Image.Resampling.LANCZOS, centering=(0.5, 0.36)
        )
    else:
        pic.thumbnail((width * 2, height * 2), Image.Resampling.LANCZOS)
    image = QPixmap()
    image.loadFromData(media.png(pic))
    image.setDevicePixelRatio(2)
    return image


def rounded_image(p, rect, image, radius=6):
    p.save()
    mask = QPainterPath()
    mask.addRoundedRect(QRectF(rect), radius, radius)
    p.setClipPath(mask)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    # Crop from the original aspect ratio, including during live node resizing.
    ratio = max(rect.width() / image.width(), rect.height() / image.height())
    width = rect.width() / ratio
    height = rect.height() / ratio
    crop = QRectF((image.width() - width) / 2, (image.height() - height) * 0.34, width, height)
    p.drawPixmap(QRectF(rect), image, crop)
    p.restore()


def gradient(y, height, *colours):
    g = QLinearGradient(0, y, 0, y + height)
    for index, colour in enumerate(colours):
        at, value = colour if isinstance(colour, tuple) else (index / (len(colours) - 1), colour)
        g.setColorAt(at, QColor(value))
    return g


class Brand(QWidget):
    def __init__(self):
        super().__init__()
        self.logo = QIcon(str(ASSETS / 'way.svg')).pixmap(96, 96)
        self.setFixedSize(211, 59)
        explain(self, 'NodeWay is your workspace. The tabs share one copy of the same workflow.')

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        p.drawPixmap(QRect(13, 7, 45, 45), self.logo)
        if self.width() > 80:
            f = font(23, True, -1.05)
            f.setWeight(QFont.Bold)
            f.setItalic(True)
            path = QPainterPath()
            path.addText(64, 38, f, 'NodeWay')
            p.fillPath(path.translated(1, 2), QColor('#151515'))
            p.fillPath(path, gradient(19, 24, '#ffffff', '#f5f5f5', '#adadad'))
            p.setFont(font(10, True))
            p.setPen(QColor(Tone.bright))
            p.drawText(175, 26, '2.0')
        p.end()


class Nav(QAbstractButton):
    def __init__(self, name, symbol, tip, fn):
        super().__init__()
        self.setText(name)
        self.symbol = symbol
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(tip)
        explain(self, tip)
        self.clicked.connect(lambda: fn())
        self.setFixedHeight(59)
        self.normal_width = max(100, QFontMetrics(font(Tone.size + 1, True)).horizontalAdvance(name) + 65)
        self.setFixedWidth(self.normal_width)
        self.anim = QVariantAnimation(self)
        self.anim.setDuration(145)
        self.anim.valueChanged.connect(self.glow)
        self.light = 0

    def glow(self, value):
        self.light = value
        self.update()

    def fade(self, value):
        self.anim.stop()
        if Tone.motion:
            self.anim.setStartValue(self.light)
            self.anim.setEndValue(value)
            self.anim.start()
        else:
            self.glow(value)

    def enterEvent(self, event):
        self.fade(24)

    def leaveEvent(self, event):
        self.fade(0)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        on = self.isChecked()
        w = self.width()
        h = self.height()
        if on:
            p.fillRect(self.rect(), gradient(0, h, '#252525', '#242424', Tone.deep))
            p.fillRect(0, 0, 1, h, QColor('#111111'))
            p.fillRect(w - 1, 0, 1, h, QColor('#111111'))
            p.fillRect(1, h - 4, w - 2, 3, QColor(Tone.bright))
            edge = QColor(Tone.bright)
            edge.setAlpha(28)
            p.fillRect(1, h - 8, w - 2, 4, edge)
        if self.light or self.hasFocus():
            p.fillRect(self.rect(), QColor(255, 255, 255, max(self.light, 13)))
        colour = Tone.bright if on else '#d2d2d2'
        f = font(Tone.size + 1, True)
        p.setFont(f)
        text = self.text() if w > 65 else ''
        width = QFontMetrics(f).horizontalAdvance(text)
        x = (w - 21 - (9 + width if text else 0)) // 2
        p.drawPixmap(x, (h - 21) // 2, pix(self.symbol, colour, 21))
        if text:
            p.setPen(QColor('#fff' if on else colour))
            p.drawText(QRect(x + 30, 0, width + 3, h), Qt.AlignVCenter | Qt.AlignLeft, text)
        p.end()


class HelpLens(QObject):
    """An application-level, single-click inspection mode. It consumes the click."""

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.active = False

    def toggle(self):
        if self.active:
            self.cancel()
            return
        self.active = True
        self.win.help_btn.setChecked(True)
        app = QApplication.instance()
        app.installEventFilter(self)
        app.setOverrideCursor(QCursor(Qt.WhatsThisCursor))
        self.win.toast('Click anything for a short explanation.  Esc cancels.')

    def cancel(self):
        if self.active:
            self.active = False
            app = QApplication.instance()
            app.removeEventFilter(self)
            app.restoreOverrideCursor()
            self.win.help_btn.setChecked(False)

    def explanation(self, w, point):
        while w:
            if hasattr(w, 'explain_at'):
                text = w.explain_at(point)
                if text:
                    return text
            if w.whatsThis():
                return w.whatsThis()
            if w.toolTip():
                return w.toolTip()
            if isinstance(w, QLineEdit):
                return 'Type or replace a value here. Select text to copy it.'
            if isinstance(w, QPlainTextEdit):
                return 'This is a text area. Select lines to copy them or edit the unlocked text.'
            if isinstance(w, QComboBox):
                return 'Open this list and pick the value to use.'
            if isinstance(w, QCheckBox):
                return 'Turn this option on or off: ' + w.text()
            if isinstance(w, (QSlider, QAbstractSpinBox)):
                return 'Adjust this number to change how strong the setting is.'
            if isinstance(w, QAbstractItemView):
                return 'Choose an item here to see it. Right-click for available actions.'
            w = w.parentWidget()
        return 'This is part of the workspace for the active workflow. Change tabs to see another view of the same work.'

    def eventFilter(self, obj, event):
        if event.type() == QEvent.KeyPress and event.key() == Qt.Key_Escape:
            self.cancel()
            return True
        if event.type() == QEvent.MouseButtonPress and isinstance(obj, QWidget):
            text = self.explanation(obj, event.globalPosition().toPoint())
            self.cancel()
            if obj != self.win.help_btn:
                QTimer.singleShot(0, lambda: warn(self.win, text, 'What’s this?'))
            return True
        return False


class Cues:
    def __init__(self, win):
        self.win = win
        self.effects = {}

    def play(self, name, preview=None):
        cfg = self.win.cfg
        if not cfg['sounds'] and preview is None:
            return
        try:
            from PySide6.QtMultimedia import QSoundEffect

            if name not in self.effects:
                fx = QSoundEffect(self.win)
                fx.setSource(QUrl.fromLocalFile(str(ASSETS / (name + '.wav'))))
                self.effects[name] = fx
            fx = self.effects[name]
            fx.setVolume((cfg['volume'] if preview is None else preview) / 100)
            fx.play()
        except (ImportError, RuntimeError):
            if preview is not None:
                self.win.toast('Sound output is unavailable on this device.')


class Query(QThread):
    """A disposable worker for explicit, read-only model and worker lookups."""

    ready = Signal(object, str)

    def __init__(self, task):
        super().__init__(QApplication.instance())
        self.task = task
        self.finished.connect(self.deleteLater)

    def run(self):
        try:
            result = self.task()
        except ValueError as exc:
            self.ready.emit(None, str(exc)[:500])
        except Exception as exc:
            self.ready.emit(
                None, 'Request failed: ' + type(exc).__name__ + '. Check the connection or input values.'
            )
        else:
            self.ready.emit(result, '')


class Notice(QFrame):
    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName('toast')
        self.hide()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(17, 11, 17, 11)
        layout.setSpacing(10)
        self.text = lbl('', 'bold', True)
        put(layout, glyph('info'), self.text)
        self.timeout = QTimer(self)
        self.timeout.setSingleShot(True)
        self.timeout.timeout.connect(self.hide)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.opacity = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self.opacity)
        self.fade = QVariantAnimation(self)
        self.fade.setDuration(160)
        self.fade.setEasingCurve(QEasingCurve.OutCubic)
        self.fade.valueChanged.connect(self.opacity.setOpacity)

    def show_message(self, text):
        self.text.setMaximumWidth(min(550, self.parentWidget().width() - 96))
        self.text.setText(str(text))
        self.adjustSize()
        self.move(
            (self.parentWidget().width() - self.width()) // 2,
            self.parentWidget().height() - self.height() - 50,
        )
        self.fade.stop()
        self.opacity.setOpacity(1.0)
        self.show()
        self.raise_()
        if Tone.motion:
            self.fade.setStartValue(0.0)
            self.fade.setEndValue(1.0)
            self.fade.start()
        self.timeout.start(3400)
