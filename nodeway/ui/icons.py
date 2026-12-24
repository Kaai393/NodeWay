"""Original 24-unit line glyphs. Rasterized once per colour, size and density."""

from functools import lru_cache

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

GLYPHS = {
    'chat': 'M7 18H5a3 3 0 0 1-3-3V6a3 3 0 0 1 3-3h14a3 3 0 0 1 3 3v9a3 3 0 0 1-3 3h-7l-5 4Z M7 8h10 M7 13h6',
    'lite': 'M9 3h12v8H9zM3 3h2v8H3zM3 15h18v6H3z',
    'editor': 'M3 3h6v6H3zM15 15h6v6h-6zM9 6h7a2 2 0 0 1 2 2v7M6 9v7a2 2 0 0 0 2 2h7',
    'tree': 'M9 2h6v5H9zM2 17h6v5H2zM16 17h6v5h-6zM12 7v5M5 17v-5h14v5',
    'gallery': 'M7 3h12a2 2 0 0 1 2 2v12H7zM3 7v14h14M7 15l5-5 3 3 2-2 4 4M16 7h.1',
    'image': 'M5 3h14q2 0 2 2v14q0 2-2 2H5q-2 0-2-2V5q0-2 2-2ZM3 17l6-6 5 5 3-3 4 4M15 8a1 1 0 1 1 2 0 1 1 0 1 1-2 0',
    'folder': 'M2 7V5q0-2 2-2h5l3 3h8q2 0 2 2v10q0 2-2 2H4q-2 0-2-2ZM2 9h20',
    'open': 'M2 17V6q0-2 2-2h5l3 3h7q2 0 2 2M2 19l3-8h18l-3 9H3Z',
    'library': 'M3 3h4v18H3zM3 8h4M10 3h3v18h-3zM16 5l3-1 4 15-3 1Z',
    'grid': 'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
    'tasks': 'M3 5l2 2 4-4M12 6h9M3 12l2 2 4-4M12 13h9M3 19l2 2 4-4M12 20h9',
    'settings': 'M9.5 4 10 2h4l.5 2 2.1 1.1L19 4.5l2 3.4-1.7 1.8.2 2.3 2 1.4-1 3.8-2.5.2-1.7 1.8.1 2-4.2.8-1-2-2.4-.5-1.9 1.3-3-2.6 1.1-2.3-1-2.1-2.2-.7.3-4 2.4-.5L6 6.5l-.5-2.1 3.3-1.5Z M8.4 12a3.6 3.6 0 1 1 7.2 0 3.6 3.6 0 0 1-7.2 0',
    'sliders': 'M3 6h5m4 0h9M3 12h11m4 0h3M3 18h2m4 0h12M8 4h4v4H8zM14 10h4v4h-4zM5 16h4v4H5z',
    'help': 'M8.5 8a3.6 3.6 0 1 1 5.1 3.4c-1.1.6-1.6 1.3-1.6 2.8M12 17v.3M2 12a10 10 0 1 1 20 0 10 10 0 1 1-20 0',
    'cursor': 'M4 2l14 12-7 .1-3.7 6.5Z M12 15l3 6M15 6a3 3 0 1 1 4.1 2.8L19 10',
    'info': 'M10.5 11H12v6m-1.7 0h3.4M12 7v.2M2 12a10 10 0 1 1 20 0 10 10 0 1 1-20 0',
    'close': 'M5 5l14 14M19 5 5 19',
    'plus': 'M12 4v16M4 12h16',
    'minus': 'M4 12h16',
    'check': 'M4 12l5 5L20 6',
    'down': 'M5 9l7 7 7-7',
    'up': 'M5 15l7-7 7 7',
    'prev': 'M15 5l-7 7 7 7',
    'next': 'M9 5l7 7-7 7',
    'back': 'M21 12H3m7-7-7 7 7 7',
    'right': 'M3 12h18m-7-7 7 7-7 7',
    'more': 'M4.5 11v2M12 11v2M19.5 11v2',
    'menu': 'M3 6h18M3 12h18M3 18h18',
    'save': 'M3 3h14l4 4v14H3ZM7 3v7h9V3M7 21v-7h10v7M13 5v3',
    'send': 'M2 11 22 2l-7 20-4-8-9-3ZM11 14 22 2',
    'play': 'M6 3l15 9-15 9Z',
    'stop': 'M5 5h14v14H5z',
    'pause': 'M7 4v16M17 4v16',
    'search': 'M3 10a7 7 0 1 1 14 0 7 7 0 1 1-14 0M15 15l6 6',
    'text': 'M4 8V4h16v4M12 4v16M8 20h8',
    'braces': 'M9 3H8Q6 3 6 5v4q0 3-3 3 3 0 3 3v4q0 2 3 2M15 3h1q2 0 2 2v4q0 3 3 3-3 0-3 3v4q0 2-3 2',
    'code': 'M7 7l-5 5 5 5M17 7l5 5-5 5M14 3l-4 18',
    'edit': 'M4 15 16 3l5 5L9 20l-6 1ZM13 6l5 5M5 15l4 4M14 20h7',
    'list': 'M4 5h1M4 12h1M4 19h1M9 5h12M9 12h12M9 19h12',
    'sort': 'M6 3v17m-4-4 4 4 4-4M12 5h10M12 10h7M12 15h4',
    'filter': 'M2 4h20l-8 9v6l-4 2v-8Z',
    'chart': 'M4 18v-6h3v6H4ZM11 18V5h3v13h-3ZM18 18V9h3v9h-3ZM2 21h21',
    'display': 'M2 4h20v13H2zM12 17v4M8 21h8M5 8h11M5 12h6',
    'swap': 'M3 7h17l-4-4M21 17H4l4 4',
    'join': 'M2 5h4q3 0 5 5l2 2h8m-4-4 4 4-4 4M2 19h4q3 0 5-5l2-2',
    'split': 'M2 12h3c6 0 4-7 11-7h5M18 2l3 3-3 3M5 12c6 0 4 7 11 7h5m-3-3 3 3-3 3',
    'shuffle': 'M2 6h4c6 0 6 12 12 12h4l-3-3M19 21l3-3M2 18h4q2 0 4-3M14 9q2-3 4-3h4m-3-3 3 3-3 3',
    'layers': 'M2 8l10-5 10 5-10 5ZM2 12l10 5 10-5M2 16l10 5 10-5',
    'cut': 'M2 6a3 3 0 1 1 6 0 3 3 0 1 1-6 0M2 18a3 3 0 1 1 6 0 3 3 0 1 1-6 0M7 8l14 12M7 16 21 4',
    'spark': 'M9 4q1 8 8 9-7 1-8 9-1-8-8-9 7-1 8-9ZM18 1q.5 4 4 5-3.5.5-4 5-.5-4-4-5 3.5-.5 4-5Z',
    'history': 'M3 10a9 9 0 1 1 2 8M3 4v6h6M12 7v5l3 2',
    'cards': 'M5 16 2 5l12-3 1 3M8 6h13v16H8zM12 12a2.5 2.5 0 1 1 5 0 2.5 2.5 0 1 1-5 0M11 19q3.5-6 7 0',
    'person': 'M8 7a4 4 0 1 1 8 0 4 4 0 1 1-8 0M4 21a8 7 0 1 1 16 0',
    'size': 'M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5M9 9h6v6H9Z',
    'copy': 'M7 7h13v14H7zM4 17H3V3h13v1',
    'trash': 'M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7M14 10v7',
    'undo': 'M3 4v7h7M3 11c5-8 17-7 18 1 0 5-4 8-9 8',
    'redo': 'M21 4v7h-7M21 11C16 3 4 4 3 12c0 5 4 8 9 8',
    'reload': 'M5 7a9 9 0 0 1 16 3M21 4v6h-6M19 17a9 9 0 0 1-16-3M3 20v-6h6',
    'paperclip': 'M9 14 17 6a2 2 0 0 1 3 3L9 20a4.5 4.5 0 0 1-6-6L14 3a6 6 0 0 1 8 8L12 21',
    'download': 'M12 3v12m-5-5 5 5 5-5M3 15v5h18v-5',
    'share': 'M9 4H4v16h16v-5M11 13 21 3m-7 0h7v7',
    'panel': 'M2 4h20v16H2zM9 4v16M5 8h1M5 12h1',
    'link': 'M9 15l6-6M8 11l-4 4a4 4 0 0 0 5 6l5-5M10 8l5-5a4 4 0 0 1 6 5l-5 5',
    'pin': 'M8 3h8l-1 7 4 5H5l4-5ZM12 15v7',
    'speaker': 'M2 9h4l5-5v16l-5-5H2ZM15 8q4 4 0 8M18 5q7 7 0 14',
    'mute': 'M2 9h4l5-5v16l-5-5H2ZM16 9l6 6M22 9l-6 6',
    'warning': 'M12 3 2 21h20ZM12 9v5M12 17v.5',
    'eye': 'M2 12Q12-3 22 12 12 27 2 12ZM9 12a3 3 0 1 1 6 0 3 3 0 1 1-6 0',
    'quote': 'M3 13q0-8 7-8-4 2-4 7h4v7H3ZM14 13q0-8 7-8-4 2-4 7h4v7h-7Z',
    'fingerprint': 'M5 12a7 7 0 1 1 14 0v4M8 18v-6a4 4 0 0 1 8 0v7M12 11v10M5 15v1M2 11a10 10 0 1 1 20 0',
    'pulse': 'M2 12h4l3-8 5 16 3-8h5',
    'file': 'M5 2h9l5 5v15H5zM14 2v6h5M8 12h7M8 16h5',
    'key': 'M12 9a5 5 0 1 1 3 3L6 21H3v-4ZM16 6l1 1',
    'star': 'M12 2 15 9 22 9 17 14 18 21 12 17 6 21 7 14 2 9 9 9Z',
}


@lru_cache(maxsize=768)
def pix(name, colour='#e0e0e0', size=18):
    if name not in GLYPHS:
        name = 'grid'
    weight = 3.2 if name == 'more' else 1.75
    src = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{QColor(colour).name()}" stroke-width="{weight}" stroke-linecap="round" stroke-linejoin="round"><path d="{GLYPHS[name]}"/></svg>'
    renderer = QSvgRenderer(src.encode())
    out = QPixmap(size * 2, size * 2)
    out.fill(Qt.transparent)
    painter = QPainter(out)
    renderer.render(painter, QRectF(0, 0, size * 2, size * 2))
    painter.end()
    out.setDevicePixelRatio(2)
    return out


def icon(name, colour='#dedede', size=18):
    return QIcon(pix(name, colour, size))
