"""Neutral graphite, polished edges and one luminous accent. All dimensions in logical pixels."""

from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication

from .. import ASSETS

ACCENTS = {
    'Lagoon': ('#58dbff', '#048dbe', '#165168'),
    'Jade': ('#5ae8c2', '#008c77', '#145343'),
    'Iris': ('#c1a1ff', '#8354cf', '#483464'),
    'Orchid': ('#ff9ce0', '#be408b', '#632650'),
    'Amber': ('#ffca73', '#ce7319', '#67441f'),
    'Glacier': ('#8ebaff', '#3976d4', '#223f70'),
}
GOOD = '#73e7ae'
BAD = '#ff938c'
GOLD = '#ffd08a'
DIM = '#aaaeb1'


class Tone:
    bright, mid, deep = ACCENTS['Lagoon']
    size = 13
    family = 'Inter'
    motion = True
    compact = False
    loaded = False


def font(px=None, bold=False, spacing=0):
    f = QFont(Tone.family)
    f.setPixelSize(round(px or Tone.size))
    f.setWeight(QFont.DemiBold if bold else QFont.Normal)
    if spacing:
        f.setLetterSpacing(QFont.AbsoluteSpacing, spacing)
    return f


def apply(config):
    app = QApplication.instance()
    if not Tone.loaded:
        for path in sorted(ASSETS.glob('Inter-*.ttf')):
            fid = QFontDatabase.addApplicationFont(str(path))
            if path.name == 'Inter-Regular.ttf' and fid >= 0:
                Tone.family = QFontDatabase.applicationFontFamilies(fid)[0]
        Tone.loaded = True
    Tone.bright, Tone.mid, Tone.deep = ACCENTS.get(config['accent'], ACCENTS['Lagoon'])
    Tone.size = max(11, min(17, config['fontSize']))
    Tone.motion = config['motion']
    Tone.compact = config['compact']
    app.setFont(font())
    app.setStyle('Fusion')
    pal = app.palette()
    for role, value in [
        (QPalette.Window, '#232323'),
        (QPalette.Base, '#171717'),
        (QPalette.AlternateBase, '#252525'),
        (QPalette.Text, '#eaeaea'),
        (QPalette.WindowText, '#eeeeee'),
        (QPalette.Button, '#393939'),
        (QPalette.ButtonText, '#f0f0f0'),
        (QPalette.Highlight, Tone.deep),
        (QPalette.HighlightedText, 'white'),
        (QPalette.PlaceholderText, '#929292'),
        (QPalette.Link, Tone.bright),
    ]:
        pal.setColor(role, QColor(value))
    pal.setColor(QPalette.Disabled, QPalette.Text, QColor('#848484'))
    app.setPalette(pal)
    app.setStyleSheet(stylesheet())


def stylesheet():
    a, b, d = Tone.bright, Tone.mid, Tone.deep
    z = Tone.size
    pad = 4 if Tone.compact else 6
    return f"""
    QWidget {{color:#ededed;font-family:'{Tone.family}';font-size:{z}px;selection-background-color:{d};selection-color:white;}}
    QMainWindow, QDialog, QWidget#base {{background:#1c1c1c;}}
    QFrame {{border:none;}}
    QFrame#side {{background:#222;border-right:1px solid #090909;}}
    QFrame#well {{background:#181818;border:1px solid #3a3a3a;border-radius:7px;}}
    QFrame#header {{background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #444,stop:.47 #303030,stop:.5 #292929,stop:1 #1d1d1d);border-top:1px solid #676767;border-bottom:1px solid #070707;}}
    QFrame#bar {{background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #373737,stop:1 #252525);border-top:1px solid #505050;border-bottom:1px solid #101010;}}
    QFrame#sub {{background:#262626;border-bottom:1px solid #111;}}
    QFrame#foot {{background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #323232,stop:1 #212121);border-top:1px solid #494949;}}
    QFrame#card {{background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #303030,stop:.32 #282828,stop:1 #252525);border:1px solid #474747;border-top:1px solid #585858;border-bottom:1px solid #0f0f0f;border-radius:9px;}}
    QFrame#section {{background:#202020;border:1px solid #363636;border-radius:7px;}}
    QFrame#line {{background:#444;}}
    QFrame#toast {{background:#272727;border:1px solid {b};border-radius:8px;}}
    QLabel {{background:transparent; border:none;}}
    QLabel#title {{font-size:{z + 4}px;font-weight:600;}}
    QLabel#big {{font-size:{z + 9}px;font-weight:600;}}
    QLabel#bold {{font-weight:600;}}
    QLabel#small {{font-size:{z - 1}px;color:#bcbcbc;}}
    QLabel#dim {{color:#b6b6b6;}}
    QLabel#kicker {{font-size:{max(10, z - 2)}px;color:#bcbcbc;font-weight:600;letter-spacing:1.3px;}}
    QLabel#accent {{color:{a};font-weight:600;}}
    QLabel#hint {{color:{a};font-size:{z - 1}px;}}
    QLabel#badge {{font-size:{z - 2}px;color:{a};background:{d};border-radius:4px;padding:3px 6px;font-weight:600;}}
    QLabel#warning {{color:{GOLD};}}
    QLabel#bad {{color:{BAD};}}
    QLabel#good {{color:{GOOD};}}
    QPushButton,QToolButton {{color:#eee;font-weight:500;padding:{pad}px 11px;border:1px solid #101010;border-top:1px solid #676767;border-radius:5px;background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #494949,stop:.49 #3b3b3b,stop:.5 #333,stop:1 #2f2f2f);}}
    QPushButton:hover,QToolButton:hover {{color:white;border:1px solid #737373;background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #585858,stop:.5 #454545,stop:1 #3b3b3b);}}
    QPushButton:focus,QToolButton:focus {{border:1px solid {b};}}
    QPushButton:pressed,QPushButton:checked,QToolButton:pressed {{background:{d};border-color:{b};color:{a};}}
    QPushButton#icon,QPushButton#flat,QPushButton#tab {{background:transparent;color:#d1d1d1;border:1px solid transparent;padding:5px 7px;}}
    QPushButton#icon {{padding:3px;}}
    QPushButton#flat:hover,QPushButton#icon:hover,QPushButton#tab:hover {{background:#3d3d3d;color:white;border:1px solid #505050;}}
    QPushButton#icon:checked,QPushButton#flat:checked,QPushButton#tab:checked {{background:{d};border:1px solid {b};color:white;}}
    QPushButton#primary {{color:white;font-weight:600; border:1px solid {b};border-top:1px solid {a};border-bottom:1px solid #0a0a0a;border-radius:6px;padding:{pad + 1}px 15px;background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 {b},stop:.47 {b},stop:.5 {QColor(b).darker(125).name()},stop:1 {QColor(b).darker(143).name()});}}
    QPushButton#primary:hover {{border:1px solid {a};background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 {QColor(b).lighter(115).name()},stop:1 {QColor(b).darker(110).name()});}}
    QPushButton#primary:pressed {{background:{d};}}
    QPushButton#danger {{color:#ffc5c0;background:#642e2b;border-top:1px solid #af655e;}}
    QPushButton#danger:hover {{background:#7d3931;}}
    QPushButton:disabled,QPushButton#primary:disabled,QPushButton#icon:disabled,QPushButton#flat:disabled {{background:transparent;color:#777;border:1px solid transparent;}}
    QLineEdit,QComboBox,QPlainTextEdit,QTextEdit,QSpinBox,QDoubleSpinBox {{background:#171717;border:1px solid #484848;border-top:1px solid #101010;border-radius:5px;padding:{pad}px 8px;}}
    QLineEdit:focus,QComboBox:focus,QPlainTextEdit:focus,QTextEdit:focus,QSpinBox:focus,QDoubleSpinBox:focus {{border:1px solid {b};}}
    QPlainTextEdit#clear,QLineEdit#clear,QTextEdit#clear {{background:transparent;border:none;padding:2px;}}
    QComboBox {{padding-right:22px;}}
    QComboBox::drop-down {{border:none;width:24px;}}
    QComboBox::down-arrow {{image:url("{(ASSETS / 'down.svg').as_posix()}");height:7px;width:11px;}}
    QSpinBox,QDoubleSpinBox {{padding-right:20px;}}
    QSpinBox::up-button,QDoubleSpinBox::up-button {{width:20px;background:#353535;border-top-right-radius:4px;subcontrol-origin:border;subcontrol-position:top right;}}
    QSpinBox::down-button,QDoubleSpinBox::down-button {{width:20px;background:#2b2b2b;border-bottom-right-radius:4px;subcontrol-origin:border;subcontrol-position:bottom right;}}
    QSpinBox::up-arrow,QDoubleSpinBox::up-arrow {{image:url("{(ASSETS / 'up.svg').as_posix()}");height:6px;width:9px;}}
    QSpinBox::down-arrow,QDoubleSpinBox::down-arrow {{image:url("{(ASSETS / 'down.svg').as_posix()}");height:6px;width:9px;}}
    QSpinBox::up-button:hover,QDoubleSpinBox::up-button:hover,QSpinBox::down-button:hover,QDoubleSpinBox::down-button:hover {{background:{d};}}
    QComboBox QAbstractItemView {{border:1px solid #555;background:#282828;selection-background-color:{d};}}
    QMenu {{background:#2b2b2b;border:1px solid #585858;border-radius:6px;padding:5px;}}
    QMenu::item {{padding:7px 32px 7px 10px;border-radius:3px;}}
    QMenu::item:selected {{background:{d};color:white;}}
    QMenu::item:disabled {{color:#8b8b8b;}}
    QMenu::separator {{height:1px;background:#454545;margin:5px;}}
    QMenu::icon {{padding-left:5px;}}
    QToolTip {{background:#303030;color:white;border:1px solid #656565;padding:6px;}}
    QScrollArea,QAbstractScrollArea#transparent {{background:transparent;border:none;}}
    QScrollBar:vertical {{background:#1e1e1e;width:11px;margin:1px;}}
    QScrollBar:horizontal {{background:#1e1e1e;height:11px;margin:1px;}}
    QScrollBar::handle {{background:#555;border-radius:4px;min-height:32px;min-width:32px;}}
    QScrollBar::handle:hover {{background:#808080;}}
    QScrollBar::add-line,QScrollBar::sub-line {{height:0px;width:0px;}}
    QScrollBar::add-page,QScrollBar::sub-page {{background:transparent;}}
    QTreeWidget,QListWidget,QTableWidget {{background:transparent;border:none;outline:0;}}
    QTreeWidget::item,QListWidget::item {{padding:{pad}px 4px;border:1px solid transparent;border-radius:4px;}}
    QTreeWidget::item:hover,QListWidget::item:hover {{background:#353535;}}
    QTreeWidget::item:selected,QListWidget::item:selected {{background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 {QColor(d).lighter(120).name()},stop:1 {d});color:white;border:1px solid {QColor(d).lighter(150).name()};}}
    QHeaderView::section {{background:#333;color:#ccc;padding:6px;border:none;}}
    QTableWidget {{gridline-color:#454545;background:#1f1f1f;}}
    QSplitter::handle {{background:#121212;}}
    QSplitter::handle:hover {{background:{b};}}
    QCheckBox {{spacing:8px;padding:3px 0;}}
    QCheckBox::indicator {{width:15px;height:15px;border:1px solid #606060;background:#161616;border-radius:4px;}}
    QCheckBox::indicator:checked {{background:{b};border:1px solid {a};image:url("{(ASSETS / 'tick.svg').as_posix()}");}}
    QSlider::groove:horizontal {{background:#141414;border-radius:2px;height:5px;}}
    QSlider::sub-page:horizontal {{background:{b};border-radius:2px;}}
    QSlider::handle:horizontal {{width:13px;margin:-5px 0;background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 white,stop:1 #aaa);border-radius:7px;border:1px solid #222;}}
    QProgressBar {{background:#141414;border-radius:3px;height:6px;color:white;}}
    QProgressBar::chunk {{background:{b};border-radius:3px;}}
    QTabWidget::pane {{border:none;background:transparent;}}
    QTabBar::tab {{padding:9px 13px;color:#bbb;background:#303030;border-bottom:2px solid #4a4a4a;}}
    QTabBar::tab:selected {{border-bottom-color:{a};color:white;background:{d};}}
    """
