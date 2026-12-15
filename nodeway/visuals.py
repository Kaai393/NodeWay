"""Small original SVG icons and a bevelled graphite Qt theme."""

from functools import lru_cache

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPixmap
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtWidgets import QLabel, QPushButton

ACCENT = "#ff964d"
COLORS = {
    "text": "#6db3ff",
    "image": "#f39b72",
    "combine": "#be95ff",
    "display": "#60e4b5",
    "llm": "#ffce65",
    "generate": "#f58dc8",
    "anima": "#ff87c5",
    "krea": "#ff9d6c",
    "history": "#69e4cd",
    "return": "#ffa977",
    "xml": "#6edce9",
}
PATHS = {
    "text": "M4 7V4H20V7M12 4V20M8 20H16",
    "image": "M3 3H21V21H3ZM3 17L9 11L13 15L17 10L21 14M15 7h.5",
    "combine": "M4 5H7C12 5 10 12 16 12H21M4 19H7C12 19 10 12 16 12M17 8L21 12L17 16",
    "display": "M3 4H21V17H3ZM12 17V21M8 21H16M7 8H17M7 12H13",
    "llm": "M10 4C11 11 12 12 19 13C12 14 11 15 10 22C9 15 8 14 1 13C8 12 9 11 10 4ZM19 2V8M16 5H22",
    "generate": "M3 4H13M3 4V21H21V11M3 17L9 11L13 15L17 11M19 2V8M16 5H22",
    "xml": "M7 7L2 12L7 17M17 7L22 12L17 17M14 3L10 21",
    "graph": "M3 3H10V10H3ZM14 14H21V21H14ZM6.5 10V15Q6.5 17.5 9 17.5H14",
    "folder": "M3 6Q3 4 5 4H10L13 7H21V20H3Z",
    "lite": "M3 4H21V20H3ZM3 10H21M10 10V20",
    "chat": "M4 4H20V17H11L5 21V17H4Z",
    "play": "M6 4L20 12L6 20Z",
    "plus": "M12 4V20M4 12H20",
    "minus": "M4 12H20",
    "save": "M4 3H16L21 8V21H4ZM9 3V9H15V3M8 21V14H17V21",
    "copy": "M9 9H21V21H9ZM5 15H3V3H15V5",
    "fit": "M4 10V4H10M14 4H20V10M4 14V20H10M14 20H20V14",
    "edit": "M4 20L9 19L21 7L17 3L5 15ZM14 6L18 10",
    "import": "M12 15V3M6 9L12 15L18 9M4 15V20H20V15",
    "export": "M12 15V3M6 9L12 3L18 9M4 15V20H20V15",
    "undo": "M9 5L3 11L9 17M4 11H15Q21 11 21 19",
    "redo": "M15 5L21 11L15 17M20 11H9Q3 11 3 19",
    "up": "M6 15L12 9L18 15",
    "down": "M6 9L12 15L18 9",
    "tune": "M3 7H8M12 7H21M3 17H13M17 17H21M8 5H12V9H8ZM13 15H17V19H13Z",
    "log": "M4 5L10 11L4 17M13 18H21",
    "close": "M5 5L19 19M19 5L5 19",
    "dots": "M5 12H5.5M12 12H12.5M19 12H19.5",
    "panel": "M3 4H21V20H3ZM9 4V20",
    "grip": "M5 6H19M5 12H19M5 18H19",
    "history": "M3 5V10H8M3 10A9 9 0 1 1 5 18M12 7V12L15 14",
    "return": "M4 5H20V17H11L5 21V17H4ZM8 11H16M11 8L8 11L11 14",
    "krea": "M3 18L16 5L19 8L6 21ZM13 8L16 11M6 3V9M3 6H9M19 14V20M16 17H22",
    "retry": "M3 4V10H9M3 10A9 9 0 1 1 4 16",
    "prev": "M15 5L8 12L15 19",
    "next": "M9 5L16 12L9 19",
    "send": "M3 3L21 12L3 21L6 12ZM6 12H20",
    "delete": "M3 6H21M6 6L7 21H17L18 6M9 6V3H15V6M10 10V17M14 10V17",
}
PATHS["anima"] = PATHS["generate"]


@lru_cache(maxsize=256)
def pixmap(symbol, color="#dedede", size=18):
    if symbol == "brand":
        shapes = f'<path d="M4 19V5L20 19V5" stroke="{ACCENT}" stroke-width="3.5" fill="none"/>'
        for x, y in [(4, 19), (4, 5), (20, 19), (20, 5)]:
            shapes += f'<rect x="{x - 3.2}" y="{y - 3.2}" rx="1.6" width="6.4" height="6.4" fill="{ACCENT}"/>'
    else:
        path = PATHS[symbol]
        fill = color if symbol == "play" else "none"
        width = "3" if symbol == "dots" else "1.9"
        shapes = f'<path d="{path}" fill="{fill}" stroke="{color}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round"/>'
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">{shapes}</svg>'
    buf = QPixmap(size * 2, size * 2)
    buf.fill(Qt.GlobalColor.transparent)
    paint = QPainter(buf)
    QSvgRenderer(svg.encode()).render(paint)
    paint.end()
    buf.setDevicePixelRatio(2)
    return buf


def icon(symbol, color="#dedede"):
    return QIcon(pixmap(symbol, color, 24))


def label(text="", parent=None, name=""):
    w = QLabel(parent)
    w.setTextFormat(Qt.TextFormat.PlainText)
    w.setText(text)
    w.setObjectName(name)
    return w


def button(text="", symbol=None, callback=None, tip="", flat=False, color="#dedede", parent=None):
    caption = "  " + text if symbol and text and not text.startswith(" ") else text
    b = QPushButton(caption, parent)
    if symbol:
        b.setIcon(icon(symbol, color))
        b.setIconSize(QSize(17, 17))
    if not text:
        b.setObjectName("square")
        b.setFixedSize(31, 30)
    if flat:
        b.setProperty("flatStyle", True)
    if callback:
        b.clicked.connect(lambda _=False: callback())
    if tip:
        b.setToolTip(tip)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    return b


def gradient(color):
    rgb = QColor(color)

    def tone(base, weight):
        vals = [round(base * (1 - weight) + ch * weight) for ch in rgb.getRgb()[:3]]
        return QColor(*vals).name()

    return (
        "background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 "
        + tone(61, 0.19)
        + ",stop:1 "
        + tone(38, 0.16)
        + ");border-top:2px solid "
        + tone(71, 0.67)
        + ";border-bottom:1px solid #191919;border-top-left-radius:7px;border-top-right-radius:7px;"
    )


THEME = """
QWidget { color:#e6e6e6; font-size:13px; }
QMainWindow, QDialog, QMessageBox, #base, #lite { background:#222; }
QLabel { background:transparent; border:none; }
QLabel#title { font-size:15px; font-weight:600; color:#fafafa; }
QLabel#brand { font-size:21px; font-weight:700; letter-spacing:-.8px; }
QLabel#muted { font-size:12px; color:#aeaeae; }
QLabel#small { font-size:12px; color:#ccc; }
QLabel#hint { font-size:12px; color:#bababa; }
QFrame#sidebar { background:#262626; border-right:1px solid #121212; }
QFrame#top, QFrame#strip, QFrame#status { background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #393939,stop:1 #292929); border-bottom:1px solid #0d0d0d; border-top:1px solid #484848; }
QFrame#top { background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #303030,stop:1 #222); }
QFrame#status { background:#292929; }
QFrame#divider { background:#151515; border-bottom:1px solid #404040; }
QFrame#card, QFrame#liteCard { background:#323232; border:1px solid #505050; border-radius:8px; }
QWidget#chatList { background:#1c1c1c; }
QFrame#message { background:#2b2b2b; border:1px solid #424242; border-radius:6px; }
QFrame#message[user="true"] { background:#34322f; border-color:#574638; }
QLabel#chatText { font-size:15px; color:#eee; }
QLabel#speaker { font-size:14px; font-weight:600; color:#ff964d; }
QPushButton, QComboBox { padding:6px 10px; color:#eee; background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #515151,stop:.55 #414141,stop:1 #393939); border:1px solid #191919; border-top-color:#656565; border-radius:5px; }
QPushButton#square { padding:0; }
QPushButton[flatStyle="true"] { padding:4px; background:transparent; border-color:transparent; }
QPushButton#tab { font-size:14px; padding:8px 20px; border-radius:0; }
QPushButton#tab:checked { color:#ffb578; background:#3a312b; border-bottom:3px solid #ff964d; }
QPushButton#palette { text-align:left; padding:3px 7px; }
QPushButton:hover, QComboBox:hover { background:#515151; border-color:#777; }
QPushButton:pressed { background:#272727; border:1px solid #121212; }
QPushButton:disabled { color:#787878; }
QPushButton#run { font-size:14px; font-weight:700; color:#291a0c; background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #ffb679,stop:1 #fb8538); border:1px solid #111; border-top-color:#ffce9e; padding:8px 22px; }
QPushButton#run:hover { background:#ffc38b; }
QPushButton#run:pressed { background:#e97424; }
QLineEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QAbstractItemView { background:#1e1e1e; border:1px solid #494949; border-top-color:#121212; border-radius:5px; padding:6px; selection-background-color:#8d4921; selection-color:white; }
QPlainTextEdit { font-size:14px; padding:6px; }
QLineEdit:focus, QPlainTextEdit:focus { border-color:#cb7940; }
QListWidget { background:transparent; border:none; padding:0; outline:none; }
QListWidget::item { padding:6px; border:1px solid transparent; border-radius:5px; }
QListWidget::item:hover { background:#343434; }
QListWidget::item:selected { background:#483629; color:#ffb47b; border-color:#875334; }
QScrollArea, QStackedWidget { border:none; background:transparent; }
QScrollBar:vertical { background:#242424; width:10px; margin:0px; }
QScrollBar::handle:vertical { background:#555; min-height:22px; border-radius:4px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0px; }
QMenu { padding:5px; background:#333; border:1px solid #555; }
QMenu::item { padding:7px 20px 7px 25px; border-radius:4px; }
QMenu::item:selected { background:#68513f; }
QMenu::separator { height:1px; margin:4px; background:#555; }
QToolTip { color:white; background:#141414; padding:5px; border:1px solid #555; }
QCheckBox { spacing:7px; }
"""
