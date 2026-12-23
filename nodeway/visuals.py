"""Small original SVG icons and a compact graphite Qt theme."""

from functools import lru_cache
from pathlib import Path

from PyQt6.QtCore import QDir, QSize, Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPixmap
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtWidgets import QLabel, QPushButton

QDir.addSearchPath("nwicons", str(Path(__file__).resolve().with_name("icons")))

ACCENT = "#b096ff"
COLORS = {
    "chat": "#82c3ff",
    "compare": "#b5a1ff",
    "text": "#6db3ff",
    "read_text": "#8ee0c9",
    "save_text": "#f0c98a",
    "image": "#f39b72",
    "combine": "#be95ff",
    "display": "#60e4b5",
    "llm": "#ffce65",
    "text_completion": "#8fd7ff",
    "lora": "#d69dff",
    "anima": "#ff87c5",
    "krea": "#ff9d6c",
    "moss": "#a3df82",
    "read_metadata": "#80cbff",
    "strip_metadata": "#f99a99",
    "postprocessing": "#93d8fa",
    "chat_input": "#79c6ff",
    "history": "#69e4cd",
    "return": "#ffa977",
    "xml": "#6edce9",
    "replace": "#9da9ff",
    "extract": "#8fd481",
    "filter": "#8fd0d8",
    "listfilter": "#c8e8a0",
    "split": "#e6c07a",
    "stats": "#f2b978",
    "sort": "#7fc9e8",
    "truncate": "#ef9fb8",
    "normalize": "#94e0c6",
    "case": "#e6b3ff",
    "shuffle": "#d0e07f",
    "wrap": "#d8c98a",
    "number": "#a8c9f0",
    "wordfreq": "#f0a8c8",
    "diff": "#b5a1ff",
    "slice": "#8fd8b0",
    "template": "#f2a0b0",
    "indent": "#a8b8e8",
    "escape": "#d8b098",
    "jsonfmt": "#6fd9c9",
    "jsonget": "#79c9d9",
    "mdtext": "#9fc0e8",
    "repeat": "#e0b8c9",
    "pad": "#b8d898",
    "interleave": "#a8d8e0",
    "hash": "#e6d47f",
    "join": "#7fd0a8",
    "dedupe": "#c4a8f0",
    "reverse": "#f0d07f",
    "size": "#abca75",
    "display_image": "#73dbc5",
    "save_image": "#ffbd69",
    "read_st_card": "#69dce2",
    "write_st_card": "#ef91d7",
    "wildcards_read": "#7fd8b0",
    "wildcards_write": "#f0a8d8",
}
PATHS = {
    "postprocessing": "M3 5H8M12 5H21M8 3H12V7H8ZM3 12H14M18 12H21M14 10H18V14H14ZM3 19H6M10 19H21M6 17H10V21H6Z",
    "compare": "M3 4H10V20H3ZM14 4H21V20H14ZM6 8L7 9M17 15L18 16",
    "sort": "M5 3V21M2 18L5 21L8 18M10 5H22M10 12H19M10 19H15",
    "sort_asc": "M5 3V21M2 6L5 3L8 6M10 5H15M10 12H19M10 19H22",
    "quote": "M4 6H10V12L6 18H4L6 12H4ZM14 6H20V12L16 18H14L16 12H14Z",
    "chat_input": "M4 4H20V16H11L5 21V16H4ZM8 8H16M12 8V13",
    "group": "M3 8V3H8M16 3H21V8M21 16V21H16M8 21H3V16M7 7H12V12H7ZM12 12H17V17H12Z",
    "ungroup": "M3 3H11V11H3ZM13 13H21V21H13ZM17 4V9M15 7L17 9L19 7M7 20V15M5 17L7 15L9 17",
    "pause": "M6 4H9V20H6ZM15 4H18V20H15Z",
    "check": "M4 12L9 17L20 6",
    "clock": "M12 3A9 9 0 1 0 12.01 3M12 7V12L16 14",
    "alert": "M12 3L22 21H2ZM12 10V14M12 17H12.1",
    "socket": "M8 8V3M16 8V3M5 8H19V11A7 7 0 0 1 5 11ZM12 18V22",
    "moss": "M3 17C3 7 12 9 20 3C21 19 11 23 5 19M3 21L15 11M9 15V11M9 15H14",
    "read_metadata": "M10 3H3V21H10M14 3H21V21H14M12 11V17M12 7V7.5",
    "strip_metadata": "M12 4L21 13L13 21H9L2 14ZM7 9L16 18M13 21H22",
    "gallery": "M3 7V21H17M7 3H21V17H7ZM7 14L11 10L14 13L17 9L21 13M12 7H12.5",
    "tasks": "M3 5L5 7L9 3M12 5H21M3 12L5 14L9 10M12 12H21M3 19L5 21L9 17M12 19H21",
    "attach": "M20 10L11 19A5 5 0 0 1 4 12L13 3A3.5 3.5 0 0 1 18 8L9 17A1.5 1.5 0 0 1 7 15L15 7",
    "read_st_card": "M13 20H2V4H22V10M6 16Q10 11 14 16M12 9A2 2 0 1 1 8 9A2 2 0 1 1 12 9M19 13V21M16 18L19 21L22 18",
    "write_st_card": "M10 20H2V4H22V8M5 16Q8 12 12 15M11 9A2 2 0 1 1 7 9A2 2 0 1 1 11 9M14 18L20 12L22 14L16 20L13 21Z",
    "wildcards_read": "M3 6Q3 4 5 4H10L13 7H21V20H3ZM7 12H16M7 15H13M9 9H17",
    "wildcards_write": "M3 6Q3 4 5 4H10L13 7H21V20H3ZM12 18V11M9 14L12 11L15 14",
    "wildmap": "M3 6Q3 4 5 4H10L13 7H21V20H3ZM7 9V13M7 13H11M11 11V15M11 15H16M16 13V18",
    "new_folder": "M3 6Q3 4 5 4H10L13 7H21V20H3ZM9 13H15M12 10V16",
    "size": "M3 3H21V21H3ZM8 3V7M13 3V6M17 3V7M3 9H7M3 14H6M3 18H7",
    "swap": "M3 8H21L16 3M21 16H3L8 21",
    "display_image": "M2 12Q12 -4 22 12Q12 28 2 12ZM8 12a4 4 0 1 1 8 0a4 4 0 1 1 -8 0",
    "save_image": "M4 20H20V15M4 20V15M12 3V15L7 10M12 15L17 10",
    "search": "M16 16L21 21M18 10.5A7.5 7.5 0 1 1 3 10.5A7.5 7.5 0 1 1 18 10.5",
    "help": "M9 9a3 3 0 1 1 4 3l-1 1v1M12 17h.2M22 12a10 10 0 1 1 -20 0a10 10 0 1 1 20 0",
    "text": "M4 7V4H20V7M12 4V20M8 20H16",
    "read_text": "M6 2H15L19 6V22H6ZM14 3V7H18M12 10L12 18M9 15L12 18L15 15",
    "save_text": "M6 2H15L19 6V22H6ZM14 3V7H18M12 18V10M9 13L12 10L15 13",
    "image": "M3 3H21V21H3ZM3 17L9 11L13 15L17 10L21 14M15 7h.5",
    "combine": "M4 5H7C12 5 10 12 16 12H21M4 19H7C12 19 10 12 16 12M17 8L21 12L17 16",
    "display": "M3 4H21V17H3ZM12 17V21M8 21H16M7 8H17M7 12H13",
    "llm": "M10 4C11 11 12 12 19 13C12 14 11 15 10 22C9 15 8 14 1 13C8 12 9 11 10 4ZM19 2V8M16 5H22",
    "text_completion": "M3 5H15M3 11H12M3 17H10M16 10L21 15L16 20",
    "lora": "M2 7L12 2L22 7L12 12ZM2 12L12 17L22 12M2 17L12 22L22 17",
    "anima": "M3 4H13M3 4V21H21V11M3 17L9 11L13 15L17 11M19 2V8M16 5H22",
    "xml": "M7 7L2 12L7 17M17 7L22 12L17 17M14 3L10 21",
    "replace": "M3 7H14M11 4L14 7L11 10M21 17H10M13 14L10 17L13 20",
    "extract": "M4 4H20L14.5 11V20L9.5 17.5V11Z",
    "filter": "M3 4H21L14 12V20H10V12Z",
    "listfilter": "M3 5H11M3 10H11M3 15H8M14 10L17 13L22 7",
    "split": "M12 4V10M12 10L5 16M12 10L19 16M5 16V20M19 16V20",
    "stats": "M4 20V12M9.5 20V5M15 20V9M20.5 20V15",
    "truncate": "M4 6H20M4 11H20M4 16H14M4 21H9",
    "normalize": "M12 3L13.2 10.2L20.5 12L13.2 13.8L12 21L10.8 13.8L3.5 12L10.8 10.2Z",
    "case": "M3 20L8 5L13 20M5 15.5H11M16 20V14Q16 12 18 12Q20 12 20 14V20M16 16.5H20",
    "shuffle": "M3 7H7Q11 7 12 12Q13 17 17 17H21M3 17H7Q11 17 12 12Q13 7 17 7H21M18 4L21 7L18 10M18 14L21 17L18 20",
    "wrap": "M3 5H21M3 10H21M3 15H12Q17 15 17 20M14 17L17 20L20 17",
    "number": "M5 4V20M10 4V20M15 4V20M2 18L19 5",
    "wordfreq": "M3 20H21M6 20V14M11 20V9M16 20V4",
    "diff": "M3 4H10V20H3ZM14 4H21V20H14ZM12 11V13M12 11L10 13M12 11L14 13M12 13V17",
    "template": "M9 4H7Q5.5 4 5.5 5.5V9Q5.5 10.5 4 12Q5.5 13.5 5.5 15V18.5Q5.5 20 7 20H9M15 4H17Q18.5 4 18.5 5.5V9Q18.5 10.5 20 12Q18.5 13.5 18.5 15V18.5Q18.5 20 17 20H15",
    "slice": "M3 5H21M3 12H21M3 19H21M8 9V15M16 9V15",
    "indent": "M10 5H21M10 12H18M10 19H21M3 9L6 12L3 15M6 12H8",
    "escape": "M8 5L3 12L8 19M16 5L21 12L16 19M12 4V20",
    "jsonfmt": "M9 4H7Q5.5 4 5.5 5.5V9Q5.5 10.5 4 12Q5.5 13.5 5.5 15V18.5Q5.5 20 7 20H9M15 4H17Q18.5 4 18.5 5.5V9Q18.5 10.5 20 12Q18.5 13.5 18.5 15V18.5Q18.5 20 17 20H15",
    "jsonget": "M8.5 4H7Q5.5 4 5.5 5.5V9Q5.5 10.5 4 12Q5.5 13.5 5.5 15V18.5Q5.5 20 7 20H8.5M12.5 8.3A3.7 3.7 0 1 0 12.5 15.7A3.7 3.7 0 1 0 12.5 8.3M15.1 14.9L19 18.8",
    "mdtext": "M3 5H21V19H3ZM6 16V8L9.5 12L13 8V16M16.5 8V14.5M13.8 12L16.5 14.7L19.2 12",
    "repeat": "M21 12A9 9 0 1 1 17.1 5.5M21 3V8H16",
    "pad": "M4 6H20M4 18H20M9 12H15M5 9L8 12L5 15M19 9L16 12L19 15",
    "interleave": "M3 5H9M15 5H21M3 12H21M3 19H9M15 19H21M9 5L15 12L9 19",
    "hash": "M4 9H20M4 15H20M10 4L8 20M17 4L15 20",
    "join": "M4 4H7C13 4 11 12 17 12H21M4 12H9M4 20H7C13 20 11 12 17 12M17 9L21 12L17 15",
    "dedupe": "M4 5H20M4 12H20M9 8L15 16M15 8L9 16",
    "reverse": "M3 5H12M3 10H12M3 15H12M3 20H12M17 21V6M14 9L17 6L20 9",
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


@lru_cache(maxsize=256)
def pixmap(symbol, color="#dedede", size=18):
    if symbol == "brand":
        shapes = f'<path d="M4.3 19.6V4.4L19.7 19.6V4.4" stroke="{ACCENT}" stroke-width="3.6" stroke-linejoin="round" fill="none"/>'
        for x, y in [(4.3, 19.6), (4.3, 4.4), (19.7, 19.6), (19.7, 4.4)]:
            shapes += (
                f'<circle cx="{x}" cy="{y}" r="4.1" fill="{ACCENT}"/>'
                f'<circle cx="{x}" cy="{y}" r="1.62" fill="#20202a"/>'
            )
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
    b = QPushButton(caption.replace("&", "&&"), parent)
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
    b.setAccessibleName(text.strip() or tip)
    b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
    return b


def gradient(color):
    rgb = QColor(color)

    def tint(weight):
        values = [
            round(base * (1 - weight) + ch * weight)
            for base, ch in zip((36, 37, 47), rgb.getRgb()[:3])
        ]
        return QColor(*values).name()

    return (
        f"background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 {tint(0.20)},stop:1 {tint(0.08)});"
        f"border-top:2px solid {tint(0.84)};border-bottom:1px solid #1d1d27;"
        "border-top-left-radius:8px;border-top-right-radius:8px;"
    )


THEME = """
QWidget { color:#e8e8ef; font-size:13px; }
QMainWindow, QDialog, QMessageBox, #base, #lite { background:#1c1d25; }
QLabel { background:transparent; border:none; }
QLabel#title { font-size:15px; font-weight:600; color:#f9f9fe; }
QLabel#brand { font-size:21px; font-weight:700; letter-spacing:-.8px; }
QLabel#muted { font-size:12px; color:#b5b5c6; }
QLabel#small { font-size:12px; color:#d0d0dc; }
QLabel#hint { font-size:12px; color:#bdbdce; }
QFrame#sidebar { background:#1d1e27; border-right:1px solid #353541; }
QFrame#top, QFrame#strip, QFrame#status { background:#22232d; border-bottom:1px solid #383945; }
QFrame#top { background:#1c1d25; }
QFrame#status { background:#1d1e27; border-top:1px solid #343440; border-bottom:0; }
QFrame#divider { background:#343540; border:none; }
QFrame#card, QFrame#liteCard { background:#272833; border:1px solid #464754; border-radius:9px; }
QLabel#eyebrow { color:#bba9ff; font-size:12px; font-weight:600; }
QLabel#subhead { color:#e6e6f3; font-size:17px; font-weight:600; }
QWidget#chatList { background:#161720; }
QFrame#message { background:#242531; border:1px solid #353644; border-radius:9px; }
QFrame#message[user="true"] { background:#2b283c; border-color:#443e59; border-left:3px solid #b096ff; }
QFrame#message[user="false"] { border-left:3px solid #78b5ff; }
QLabel#chatText { font-size:15px; color:#f0f0f7; }
QLabel#speaker { font-size:14px; font-weight:600; color:#b9a2ff; }
QPushButton, QComboBox { padding:6px 10px; color:#eeeef7; background:#343542; border:1px solid #494a59; border-radius:6px; }
QPushButton#square { padding:0; }
QPushButton[flatStyle="true"] { padding:4px; background:transparent; border-color:transparent; }
QPushButton[flatStyle="true"]:checked { background:#352f4c; color:#c7b8ff; border-color:#66548f; }
QPushButton#tab { font-size:14px; padding:8px 20px; border-radius:0; }
QPushButton#tab:checked { color:#cdbfff; background:#2a273a; border:0; border-bottom:3px solid #ab90ff; }
QPushButton#palette { text-align:left; padding:3px 7px; }
QPushButton:hover, QComboBox:hover { background:#3c3d4d; border-color:#5e5e72; }
QPushButton:focus { border-color:#9180cb; }
QPushButton:pressed { background:#23242c; border:1px solid #15161d; }
QPushButton:disabled { color:#858597; }
QPushButton#run { font-size:14px; font-weight:700; color:#191526; background:#b297ff; border:1px solid #beaaff; padding:8px 22px; }
QPushButton#run:hover { background:#cbb8ff; }
QPushButton#run:pressed { background:#9976f8; }
QLineEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QAbstractItemView { background:#191a22; border:1px solid #41424f; border-radius:6px; padding:6px; selection-background-color:#59478c; selection-color:white; }
QPlainTextEdit { font-size:14px; padding:7px; }
QLineEdit:focus, QPlainTextEdit:focus { border-color:#9678e8; }
QTreeWidget#library { background:transparent; border:none; padding:0; outline:none; }
QTreeWidget#library::item { padding:5px 3px; border:1px solid transparent; border-radius:4px; }
QTreeWidget#library::branch:selected { background:transparent; border:none; }
QTreeWidget#library::item:hover { background:#30313e; }
QTreeWidget#library::item:selected { background:#36304d; color:#d4c7ff; border-color:#5d4d89; }
QTreeWidget { alternate-background-color:#22232d; }
QTreeWidget::item { padding:6px 1px; }
QTreeWidget::item:selected { background:#423658; }
QHeaderView { padding:0; border:none; background:#30313e; }
QHeaderView::section { padding:6px 2px; color:#eee; border:1px solid #262631; background:#393a49; }
QListWidget#gallery { background:#171820; border:1px solid #454555; border-radius:6px; padding:2px; font-size:12px; }
QListWidget { background:transparent; border:none; padding:0; outline:none; }
QListWidget::item { padding:6px; border:1px solid transparent; border-radius:5px; }
QListWidget::item:hover { background:#2d2e39; }
QListWidget::item:selected { background:#37314d; color:#d6cbff; border-color:#75609a; }
QScrollArea, QStackedWidget { border:none; background:transparent; }
QScrollBar:vertical { background:#1c1d25; width:9px; margin:0px; }
QScrollBar::handle:vertical { background:#505162; min-height:22px; border-radius:4px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0px; margin:0px; }
QMenu { padding:5px; background:#282934; border:1px solid #535461; }
QMenu::item { padding:7px 20px 7px 25px; border-radius:4px; }
QMenu::item:selected { background:#59478c; }
QMenu::separator { height:1px; margin:4px; background:#515261; }
QToolTip { color:white; background:#14141d; padding:5px; border:1px solid #57596b; }
QCheckBox { spacing:7px; }
QCheckBox:checked { color:#cbb9ff; }
QCheckBox::indicator { width:14px; height:14px; border:1px solid #555767; border-radius:4px; background:#191a22; }
QCheckBox::indicator:hover { border-color:#bb99ff; }
QCheckBox::indicator:checked { image:url(nwicons:check.svg); border-color:#ae91f9; background:#ae91f9; }
QSpinBox, QDoubleSpinBox { padding:5px 21px 5px 7px; }
QSpinBox::up-button, QDoubleSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::down-button { width:18px; background:#363744; border-left:1px solid #424456; }
QSpinBox::up-button, QDoubleSpinBox::up-button { subcontrol-position:top right; border-top-right-radius:5px; border-bottom:1px solid #24252e; }
QSpinBox::down-button, QDoubleSpinBox::down-button { subcontrol-position:bottom right; border-bottom-right-radius:5px; }
QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover, QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover { background:#565769; }
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow { image:url(nwicons:up.svg); width:10px; height:6px; }
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow { image:url(nwicons:down.svg); width:10px; height:6px; }
QComboBox::drop-down { width:25px; border:0; }
QComboBox::down-arrow { image:url(nwicons:down.svg); width:10px; height:6px; }
QPushButton#run:disabled { background:#484958; color:#aaaabd; border-color:#626374; }
QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled { color:#999; }
QComboBox QAbstractItemView { background:#2d2e39; color:#f5f5f5; selection-background-color:#59478c; }
QScrollBar::handle:vertical:hover { background:#707284; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background:none; }
QSlider::groove:horizontal { height:4px; background:#454654; border-radius:2px; }
QSlider::sub-page:horizontal { background:#9981ee; border-radius:2px; }
QSlider::handle:horizontal { width:14px; margin:-5px 0; border-radius:7px; background:#cab9ff; }
QSlider::handle:horizontal:hover { background:white; }
QLabel#ready { color:#91ddbe; font-size:12px; }
"""
