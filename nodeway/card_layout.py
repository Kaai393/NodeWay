"""Reflow a node from immutable design rectangles, without rebuilding its editors."""

from __future__ import annotations

from PyQt6.QtCore import QRect, Qt
from PyQt6.QtGui import QFontMetrics
from PyQt6.QtWidgets import QWidget

from .model import MAX_NODE_HEIGHT, MAX_NODE_WIDTH

# Minimum widths leave room for native controls, regardless of the current zoom.
MIN_WIDTHS = {
    "text": 290,
    "read_text": 290,
    "save_text": 250,
    "display": 222,
    "combine": 242,
    "xml": 246,
    "replace": 278,
    "extract": 278,
    "filter": 278,
    "listfilter": 278,
    "split": 250,
    "stats": 252,
    "sort": 250,
    "truncate": 260,
    "normalize": 306,
    "case": 230,
    "shuffle": 280,
    "wrap": 250,
    "number": 250,
    "wordfreq": 280,
    "diff": 250,
    "template": 280,
    "slice": 250,
    "indent": 250,
    "join": 278,
    "dedupe": 250,
    "reverse": 250,
    "escape": 280,
    "jsonfmt": 306,
    "repeat": 306,
    "pad": 288,
    "interleave": 288,
    "hash": 306,
    "llm": 280,
    "text_completion": 250,
    "chat_input": 230,
    "return": 240,
    "history": 224,
    "read_metadata": 298,
    "image": 306,
    "size": 326,
    "read_st_card": 318,
    "write_st_card": 318,
    "lora": 304,
}


class CardLayout:
    """Anchor controls while giving spare space to the primary editable surface.

    For rows of ports, distribute extra height between rows. Always calculate
    from the original rectangles: no rounding drift after repeated drags.
    """

    def __init__(self, card, height):
        self.width, self.height = card.w, height
        self.collapsed = card.n.get("collapsed", False)
        self.min_width = MIN_WIDTHS.get(card.kind, 306)
        self.min_height = height
        self.sockets = card.sockets.copy()
        self.rects = [
            (widget, widget.geometry())
            for widget in card.children()
            if isinstance(widget, QWidget) and widget is not card.head
        ]
        self.band = (65, height - 29)
        if card.kind in ("read_st_card", "write_st_card"):
            self.band = (239, height - 29)
        if card.flex is not None:
            rect = card.flex.geometry()
            self.band = rect.y(), rect.y() + rect.height()
            self.min_height = height - rect.height() + card.flex_min
        self.drag_pixmap = None

    def apply(self, card, width, height, *, final=True):
        width = max(self.min_width, min(round(width), MAX_NODE_WIDTH))
        height = max(self.min_height, min(round(height), MAX_NODE_HEIGHT))
        if self.collapsed:
            height = self.height
        dx, dy = width - self.width, height - self.height
        start, end = self.band

        def shift(y):
            if not dy or y <= start:
                return 0
            if y >= end:
                return dy
            return round(dy * (y - start) / (end - start))

        card.w = width
        # A fixed-size constraint is copied to the QGraphicsProxyWidget at
        # embedding time and would leave a stale scene hit box after a drag.
        card.resize(width, height)
        card.head.setGeometry(1, 1, width - 2, 43)
        card.heading.setGeometry(43, 1, width - 116, 41)
        card.heading.setText(
            QFontMetrics(card.heading.font()).elidedText(
                card.title, Qt.TextElideMode.ElideRight, width - 122
            )
        )
        card.more.move(width - 39, 6)
        card.collapse.move(width - 69, 6)
        card.sockets = {key: y + shift(y) for key, y in self.sockets.items()}
        for widget, original in self.rects:
            rect = QRect(original)
            anchor = getattr(widget, "nw_anchor", "fill")
            if anchor == "right":
                rect.translate(dx, 0)
            elif anchor == "fill":
                rect.setWidth(rect.width() + dx)
            if widget is card.flex:
                rect.setHeight(rect.height() + dy)
            else:
                rect.translate(0, shift(rect.y() + rect.height() / 2))
            widget.setGeometry(rect)
            if source := getattr(widget, "nw_elide", None):
                text, inset = source
                text = QFontMetrics(widget.font()).elidedText(
                    text, Qt.TextElideMode.ElideRight, rect.width() - inset
                )
                widget.setText("  " + text.replace("&", "&&") if inset else text)
        if card.flex is not None and getattr(card.flex, "nw_image", None):
            # During live drags, use the same cached thumbnail for every frame.
            # Read the full resolution source only once at the final geometry.
            target = card.flex
            if final:
                if dx or dy or self.drag_pixmap is not None:
                    card.refresh_thumbnail(target)
                self.drag_pixmap = None
            else:
                if self.drag_pixmap is None:
                    self.drag_pixmap = target.pixmap()
                if self.drag_pixmap and not self.drag_pixmap.isNull():
                    target.setPixmap(
                        self.drag_pixmap.scaled(
                            target.width() - 2,
                            target.height() - 2,
                            Qt.AspectRatioMode.KeepAspectRatio,
                            Qt.TransformationMode.FastTransformation,
                        )
                    )
        card.update()
