"""The Wildcards Manager: a dedicated tab that maps a bank as editable nodes.

Every ``.txt`` file in the bank — the root ``wildcards`` folder or one subfolder
bank — becomes a card. Composite wildcards (the ones other wildcards refer to)
sit in the leftmost columns and inner leaves sit on the right, so the graph
reads left to right from the core of the system to its smallest parts. Wires
between cards show references; a wire is more opaque the more often the source
refers to the target. Cards edit entries in place with Dynamic Prompts syntax
highlighting: ``__wildcard__`` links and ``{a|b|c}`` randomization are colored,
and references that resolve to nothing are flagged in red. Saving goes through
the same strict bank pipeline as the Write Wildcards Bank node, so no edit can
escape the bank folder or collide with itself.
"""

from __future__ import annotations

from PyQt6.QtCore import QEvent, QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetrics,
    QKeySequence,
    QPainter,
    QPainterPath,
    QPen,
    QSyntaxHighlighter,
    QTextCharFormat,
)
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QGraphicsDropShadowEffect,
    QGraphicsProxyWidget,
    QGraphicsScene,
    QGraphicsView,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

from .dialogs import ask, show_text
from .model import WorkflowError
from .radial import Choice, RadialMenu
from .visuals import ACCENT, COLORS, button, gradient, icon, label, pixmap
from .wildcards import (
    REFERENCE,
    Wildcard,
    apply_bank,
    bank_root,
    build_graph,
    clean_name,
    columns,
    list_banks,
    parse_bank,
    scan_bank,
    segments,
    serialize_files,
)

CARD_WIDTH = 336
H_GAP, V_GAP = 96, 34
HEADER, FOOTER = 44, 40
LINE = 19.0
MIN_BODY, MAX_BODY = 132, 322

REF_COLOR = "#7fe0c0"
CHOICE_COLOR = "#ffce65"
BROKEN_COLOR = "#ff9d9d"


class BankModel:
    """The whole bank in memory: lines per file, edits, deletions and the graph."""

    def __init__(self, root, bank: str = ""):
        self.root = root
        self.bank = bank or ""
        cards = scan_bank(root, self.bank)
        self.files: dict[str, list[str]] = {card.name: list(card.lines) for card in cards}
        self.added: set[str] = set()
        self.changed: set[str] = set()
        self.deleted: set[str] = set()
        self.graph = None
        self.recompute()

    # -- reading -----------------------------------------------------------

    def names(self) -> list[str]:
        return sorted(self.files)

    def lines(self, name: str) -> list[str]:
        return self.files.get(name, [])

    def text(self, name: str) -> str:
        return "\n".join(self.files.get(name, []))

    def entries(self, name: str) -> int:
        return sum(1 for line in self.lines(name) if line.strip())

    def stats(self) -> tuple[int, int, int]:
        files = len(self.files)
        entries = sum(self.entries(name) for name in self.files)
        broken = sum(sum(counter.values()) for counter in self.graph.broken.values())
        return files, entries, broken

    def broken_for(self, name: str) -> dict[str, int]:
        return dict(self.graph.broken.get(name, {}))

    def incoming(self, name: str) -> list[tuple[str, int]]:
        return sorted(
            (source, weight)
            for (source, target), weight in self.graph.edges.items()
            if target == name
        )

    def outgoing(self, name: str) -> list[tuple[str, int]]:
        return sorted(
            (target, weight)
            for (source, target), weight in self.graph.edges.items()
            if source == name
        )

    def dirty(self) -> bool:
        return bool(self.added or self.changed or self.deleted)

    def resolves(self, ref: str) -> bool:
        """Mirror Dynamic Prompts' exact-then-suffix wildcard resolution."""
        ref = ref.strip().replace("\\", "/").strip("/")
        if not ref or ".." in ref.split("/"):
            return False
        if ref in self._by_name:
            return True
        if "/" in ref:
            return any(card.name.endswith("/" + ref) for card in self._cards)
        matches = sum(1 for card in self._cards if card.name.rsplit("/", 1)[-1] == ref)
        return matches == 1

    # -- editing -----------------------------------------------------------

    def set_text(self, name: str, text: str):
        if name not in self.files:
            return
        lines = text.split("\n")
        if lines and lines[-1] == "":
            # A trailing newline terminates the last line; it is not an entry.
            lines.pop()
        if self.files.get(name) == lines:
            return
        self.files[name] = lines
        self.changed.add(name)
        self.recompute()

    def mark_deleted(self, name: str):
        if name not in self.files:
            return
        self.deleted.add(name)
        self.added.discard(name)
        self.changed.discard(name)
        self.files.pop(name, None)
        self.recompute()

    def add_file(self, name: str):
        name = name.strip().replace("\\", "/").strip("/")
        clean_name(name)
        if name in self.files or name in self.deleted:
            raise WorkflowError(f"A wildcard named '{name}' already exists in this bank.")
        self.files[name] = [""]
        self.added.add(name)
        self.changed.add(name)
        self.recompute()

    def recompute(self):
        cards = []
        for name, lines in sorted(self.files.items()):
            card = Wildcard(name, None, list(lines))
            for ref in REFERENCE.findall("\n".join(lines)):
                card.refs[ref] += 1
            cards.append(card)
        self._cards = cards
        self._by_name = {card.name: card for card in cards}
        self.graph = build_graph(cards)

    # -- persistence -------------------------------------------------------

    def save(self) -> str:
        """Write every edit through the strict bank pipeline, then reload."""
        keep = [
            Wildcard(name, None, list(self.files[name]))
            for name in sorted(self.files)
            if name in self.added or name in self.changed
        ]
        if not keep and not self.deleted:
            raise WorkflowError("Nothing to save yet — edit a wildcard first.")
        lines = []
        if keep:
            lines.extend(serialize_files(keep, self.bank).rstrip("\n").split("\n"))
        # A folder that holds only marked files goes as one DELETE FOLDER; the
        # bank format never combines the two markers on the same subtree.
        folders = self._emptied_folders()
        tops = [
            folder
            for folder in folders
            if not any(other != folder and folder.startswith(other + "/") for other in folders)
        ]
        for name in sorted(
            name
            for name in self.deleted
            if not any(name.startswith(folder + "/") for folder in tops)
        ):
            lines += ["", f"## DELETE FILE: {name}"]
        for folder in sorted(tops):
            lines += ["", f"## DELETE FOLDER: {folder}"]
        plan = parse_bank("\n".join(lines) + "\n", self.bank)
        report = apply_bank(self.root, self.bank, plan, allow_delete=True)
        fresh = BankModel(self.root, self.bank)
        self.bank = fresh.bank
        self.files = fresh.files
        self.added, self.changed, self.deleted = set(), set(), set()
        self.recompute()
        return report.text

    def _emptied_folders(self) -> list[str]:
        """Folders whose every wildcard is being deleted and that hold nothing else."""
        if not self.deleted:
            return []
        base = bank_root(self.root, self.bank)
        if not base.is_dir():
            return []
        folders: set[str] = set()
        for name in self.deleted:
            parts = name.split("/")
            for depth in range(1, len(parts)):
                folders.add("/".join(parts[:depth]))
        result = []
        for folder in sorted(folders, key=lambda value: value.count("/"), reverse=True):
            path = base.joinpath(*folder.split("/"))
            if not path.is_dir() or path.is_symlink():
                continue
            doomed = True
            for child in path.rglob("*"):
                if child.is_symlink() or (child.is_file() and child.suffix.lower() != ".txt"):
                    doomed = False  # a link, note or README keeps the folder alive
                    break
                if child.is_file():
                    relative = child.relative_to(base).with_suffix("").as_posix()
                    if relative not in self.deleted:
                        doomed = False
                        break
            if doomed:
                result.append(folder)
        return result


def card_height(lines: int) -> int:
    body = min(max(int(min(lines, 17) * LINE), MIN_BODY), MAX_BODY)
    return HEADER + body + FOOTER


class ManagerHighlighter(QSyntaxHighlighter):
    """Colors ``__links__``, ``{randomization}`` and broken references."""

    def __init__(self, document, model: BankModel):
        super().__init__(document)
        self.model = model
        self.link_format = QTextCharFormat()
        self.link_format.setForeground(QColor(REF_COLOR))
        self.choice_format = QTextCharFormat()
        self.choice_format.setForeground(QColor(CHOICE_COLOR))
        self.broken_format = QTextCharFormat()
        self.broken_format.setForeground(QColor(BROKEN_COLOR))
        self.broken_format.setUnderlineStyle(QTextCharFormat.UnderlineStyle.WaveUnderline)
        self.broken_format.setUnderlineColor(QColor(BROKEN_COLOR))
        self.plain_format = QTextCharFormat()
        self.plain_format.setForeground(QColor("#d6d6e4"))

    def highlightBlock(self, text: str):
        offset = 0
        for value, kind in segments(text):
            if kind == "ref":
                target = self.broken_format if not self.model.resolves(value[2:-2]) else self.link_format
                self.setFormat(offset, len(value), target)
            elif kind == "choice":
                self.setFormat(offset, len(value), self.choice_format)
            else:
                self.setFormat(offset, len(value), self.plain_format)
            offset += len(value)


class WildcardCard(QFrame):
    """One wildcard file as an editable node in the manager map."""

    commit = pyqtSignal(str)
    menu_requested = pyqtSignal(object, object)
    hover = pyqtSignal(object, bool)

    def __init__(self, manager, name: str, lines: list[str]):
        super().__init__()
        self.manager = manager
        self.name = name
        self.touched = False
        self.loading = False
        self.setObjectName("card")
        self.setFixedSize(CARD_WIDTH, card_height(len(lines)))
        color = COLORS["wildcards_read"]
        self.head = QFrame(self)
        self.head.setStyleSheet("QFrame#head {" + gradient(color) + "}")
        self.head.setObjectName("head")
        self.head.setGeometry(1, 1, CARD_WIDTH - 2, HEADER - 1)
        self.head.setCursor(Qt.CursorShape.OpenHandCursor)
        badge = label(parent=self.head)
        badge.setPixmap(pixmap("wildcards_read", color, 19))
        badge.setGeometry(13, 12, 19, 19)
        metrics = QFontMetrics(self.head.font())
        self.title = label(
            metrics.elidedText(name, Qt.TextElideMode.ElideRight, CARD_WIDTH - 150),
            self.head,
            "title",
        )
        self.title.setGeometry(40, 1, CARD_WIDTH - 118, HEADER - 1)
        self.title.setToolTip(name + ".txt · Double-click to focus, right-click for the menu")
        self.more = button(
            symbol="dots",
            tip="Wildcard menu",
            flat=True,
            parent=self.head,
            callback=lambda: self.menu_requested.emit(self, self.more.mapToGlobal(self.more.rect().center())),
        )
        self.more.move(CARD_WIDTH - 38, 6)
        self.state = label("", self.head, "small")
        self.state.setGeometry(CARD_WIDTH - 122, 1, 66, HEADER - 1)
        self.state.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.body = QPlainTextEdit(self)
        self.body.setObjectName("bankEdit")
        self.body.setFrameShape(QFrame.Shape.NoFrame)
        self.body.setTabChangesFocus(True)
        self.body.setPlaceholderText("One entry per line…")
        self.body.setGeometry(12, HEADER + 6, CARD_WIDTH - 24, self.height() - HEADER - FOOTER - 8)
        self.highlighter = ManagerHighlighter(self.body.document(), manager.model)
        self.loading = True
        self.body.setPlainText("\n".join(lines))
        self.loading = False
        self.body.textChanged.connect(self.mark_touched)
        self.body.installEventFilter(self)
        footer = QWidget(self)
        footer.setGeometry(1, self.height() - FOOTER, CARD_WIDTH - 2, FOOTER - 1)
        row = QHBoxLayout(footer)
        row.setContentsMargins(10, 4, 10, 4)
        row.setSpacing(6)
        self.add_button = button("Add entry", "plus", self.add_entry, flat=True)
        self.remove_button = button("Delete line", "delete", self.remove_line, flat=True)
        for control in (self.add_button, self.remove_button, self.more):
            control.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # keep focus in the text
        self.info = label("", name="muted")
        row.addWidget(self.add_button)
        row.addWidget(self.remove_button)
        row.addStretch(1)
        row.addWidget(self.info)
        self.refresh_badges()

    # -- geometry ----------------------------------------------------------

    def resize_for(self, count: int):
        self.setFixedSize(CARD_WIDTH, card_height(count))
        self.body.setGeometry(12, HEADER + 6, CARD_WIDTH - 24, self.height() - HEADER - FOOTER - 8)

    # -- editing -----------------------------------------------------------

    def mark_touched(self):
        if self.loading:
            return
        self.touched = True
        self.state.setText("●")
        self.state.setStyleSheet("color:" + CHOICE_COLOR + ";")
        self.state.setToolTip("Unsaved edits — Save commits every card to the bank")

    def commit_now(self):
        if not self.touched:
            return
        self.touched = False
        self.state.setText("")
        self.commit.emit(self.name)

    def text(self) -> str:
        return self.body.toPlainText()

    def set_text(self, lines: list[str]):
        self.loading = True
        self.body.setPlainText("\n".join(lines))
        self.loading = False
        self.touched = False
        self.state.setText("")

    def add_entry(self):
        lines = self.body.toPlainText().split("\n")
        lines.append("")
        self.loading = True
        self.body.setPlainText("\n".join(lines))
        self.loading = False
        cursor = self.body.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        self.body.setTextCursor(cursor)
        self.body.ensureCursorVisible()
        self.body.setFocus()
        self.mark_touched()
        self.commit_now()

    def remove_line(self):
        number = self.body.textCursor().blockNumber()
        lines = self.body.toPlainText().split("\n")
        if len(lines) <= 1 or not 0 <= number < len(lines):
            return
        lines.pop(number)
        self.loading = True
        self.body.setPlainText("\n".join(lines))
        self.loading = False
        self.mark_touched()
        self.commit_now()

    def refresh_badges(self):
        model = self.manager.model
        if model is None:
            return
        broken = model.broken_for(self.name)
        entries = model.entries(self.name)
        self.info.setText(f"{entries} entries" + (f" · {len(broken)} broken" if broken else ""))
        self.info.setStyleSheet("color:" + BROKEN_COLOR + ";" if broken else "")
        tip = f"<b>{self.name}</b><br>{entries} entries"
        refs = model.incoming(self.name)
        if refs:
            tip += "<br><br>Referenced by:<br>" + "<br>".join(
                f"· {source} ×{weight}" for source, weight in refs[:12]
            )
        outs = model.outgoing(self.name)
        if outs:
            tip += "<br><br>Refers to:<br>" + "<br>".join(
                f"· {target} ×{weight}" for target, weight in outs[:12]
            )
        if broken:
            tip += (
                "<br><br><font color='"
                + BROKEN_COLOR
                + "'>Missing targets: "
                + ", ".join(broken)
                + "</font>"
            )
        self.setToolTip(tip)

    # -- events ------------------------------------------------------------

    def enterEvent(self, event):
        self.hover.emit(self, True)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.hover.emit(self, False)
        super().leaveEvent(event)

    def eventFilter(self, watched, event):
        if watched is self.body and event.type() == QEvent.Type.FocusOut:
            self.commit_now()
        return False

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() < HEADER:
            self.manager.map.select(self.name)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() < HEADER:
            self.manager.map.focus(self.name)
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def contextMenuEvent(self, event):
        if event.pos().y() < HEADER:
            self.menu_requested.emit(self, event.globalPos())
            event.accept()
        else:
            super().contextMenuEvent(event)


class ManagerMap(QGraphicsView):
    """The bank graph: cards in layered columns with weighted reference wires."""

    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self.setScene(QGraphicsScene(self))
        self.setSceneRect(-40000, -40000, 80000, 80000)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.FullViewportUpdate)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setMouseTracking(True)
        self.cards: dict[str, QGraphicsProxyWidget] = {}
        self.positions: dict[str, QPointF] = {}
        self.selected: str | None = None
        self.hovered: str | None = None
        self.filter_term = ""
        self.panning = None

    # -- population --------------------------------------------------------

    def rebuild(self):
        previous = {key: proxy.zValue() for key, proxy in self.cards.items()}
        selected = self.selected
        self.scene().clear()
        self.cards.clear()
        self.positions.clear()
        model = self.manager.model
        for name in model.names():
            card = WildcardCard(self.manager, name, model.lines(name))
            card.commit.connect(self.manager.card_changed)
            card.menu_requested.connect(self.manager.card_menu)
            card.hover.connect(self.card_hover)
            proxy = self.scene().addWidget(card)
            proxy.setZValue(previous.get(name, 1))
            shadow = QGraphicsDropShadowEffect()
            shadow.setBlurRadius(15)
            shadow.setOffset(0, 4)
            shadow.setColor(QColor(0, 0, 0, 120))
            proxy.setGraphicsEffect(shadow)
            self.cards[name] = proxy
        self.layout_columns()
        self.selected = selected if selected in self.cards else None
        self.apply_filter(self.filter_term)
        self.viewport().update()

    def layout_columns(self):
        """Place cards left to right: composites first, inner leaves last."""
        model = self.manager.model
        layers = columns(model.graph)
        x = 0.0
        layout: dict[str, tuple[float, float]] = {}
        heights: list[float] = []
        for layer in layers:
            y = 0.0
            for name in layer:
                card = self.cards[name].widget()
                layout[name] = (x, y)
                y += card.height() + V_GAP
            heights.append(max(y - V_GAP, 0.0))
            x += CARD_WIDTH + H_GAP
        tallest = max(heights, default=0.0)
        for index, layer in enumerate(layers):
            offset = (tallest - heights[index]) / 2
            for name in layer:
                px, py = layout[name]
                point = QPointF(px, py + offset)
                self.positions[name] = point
                proxy = self.cards[name]
                proxy.setPos(point)
                card = proxy.widget()
                if proxy.size().toSize() != card.size():
                    proxy.resize(card.width(), card.height())
        span = QRectF(0, 0, max(x - H_GAP, 1), max(tallest, 1))
        self.scene().setSceneRect(span.adjusted(-260, -240, 260, 240))

    def relayout(self):
        self.layout_columns()
        self.viewport().update()

    # -- state -------------------------------------------------------------

    def select(self, name: str | None):
        self.selected = name
        self.viewport().update()

    def card_hover(self, card, entered: bool):
        self.hovered = card.name if entered else None
        self.viewport().update()

    def focus(self, name: str):
        if name not in self.cards:
            return
        self.select(name)
        box = self.cards[name].sceneBoundingRect()
        self.resetTransform()
        target = min(1.05, (self.width() - 60) / box.width(), (self.height() - 60) / box.height())
        self.scale(target, target)
        self.centerOn(box.center())
        self.manager.zoom_label.setText(f"{target:.0%}")

    def fit(self):
        if self.width() < 80 or self.height() < 80:
            # The tab layout has not given us a real size yet; try again.
            QTimer.singleShot(30, self.fit)
            return
        box = self.scene().itemsBoundingRect()
        self.resetTransform()
        if not box.isNull():
            pad = 48
            factor = min(
                1.0, (self.width() - pad) / box.width(), (self.height() - pad) / box.height()
            )
            self.scale(factor, factor)
            self.centerOn(box.center())
            self.manager.zoom_label.setText(f"{factor:.0%}")
        else:
            self.centerOn(0, 0)
            self.manager.zoom_label.setText("100%")

    def zoom(self, factor: float):
        current = self.transform().m11()
        target = max(0.12, min(1.6, current * factor))
        self.scale(target / current, target / current)
        self.manager.zoom_label.setText(f"{target:.0%}")

    def apply_filter(self, term: str):
        self.filter_term = term.strip().casefold()
        matched = set()
        if self.filter_term:
            model = self.manager.model
            for name, lines in model.files.items():
                if self.filter_term in name.casefold() or any(
                    self.filter_term in line.casefold() for line in lines
                ):
                    matched.add(name)
        for name, proxy in self.cards.items():
            proxy.setOpacity(1.0 if not self.filter_term or name in matched else 0.22)
        self.viewport().update()
        if self.filter_term:
            self.manager.set_stats(f"{len(matched)} of {len(self.cards)} wildcards match")

    # -- painting ----------------------------------------------------------

    def edge_path(self, source: str, target: str) -> QPainterPath | None:
        if source not in self.positions or target not in self.positions:
            return None
        left = self.positions[source]
        right = self.positions[target]
        start = QPointF(left.x() + CARD_WIDTH, left.y() + HEADER / 2 + 6)
        end = QPointF(right.x(), right.y() + HEADER / 2 + 6)
        bend = max(H_GAP * 0.55, abs(end.x() - start.x()) * 0.5)
        path = QPainterPath(start)
        path.cubicTo(start + QPointF(bend, 0), end - QPointF(bend, 0), end)
        return path

    def drawBackground(self, painter, rect):
        painter.fillRect(rect, QColor("#14151d"))
        step = 22 if self.transform().m11() > 0.45 else 66
        painter.setPen(QPen(QColor("#32333f"), 1.6))
        painter.drawPoints(
            [
                QPointF(x, y)
                for x in range(int(rect.left() // step) * step, int(rect.right()) + 1, step)
                for y in range(int(rect.top() // step) * step, int(rect.bottom()) + 1, step)
            ]
        )
        model = self.manager.model
        if model is None:
            return
        edges = model.graph.edges
        strongest = max(edges.values(), default=1)
        hot_names = {name for name in (self.selected, self.hovered) if name}
        for (source, target), weight in sorted(edges.items()):
            path = self.edge_path(source, target)
            if path is None or not path.controlPointRect().adjusted(-4, -4, 4, 4).intersects(rect):
                continue
            ratio = (weight / strongest) ** 0.6
            hot = bool(hot_names) and (source in hot_names or target in hot_names)
            if self.filter_term and not hot:
                seen = self.filter_term in source.casefold() or self.filter_term in target.casefold()
                alpha = 0.55 if seen else 0.10
            else:
                alpha = 0.24 + 0.62 * ratio
                if hot_names and not hot:
                    alpha *= 0.28
            color = QColor(ACCENT if hot else "#6f9fd8")
            color.setAlphaF(alpha)
            painter.setPen(QPen(QColor(0, 0, 0, min(150, int(alpha * 255))), (5 if hot else 4)))
            painter.drawPath(path)
            pen = QPen(color, (2.8 if hot else 1.5) + 1.4 * ratio)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.drawPath(path)
            if self.transform().m11() > 0.3 and (hot or ratio > 0.4):
                tip = path.pointAtPercent(1.0)
                angle = path.angleAtPercent(0.99)
                painter.save()
                painter.translate(tip)
                painter.rotate(-angle)
                painter.setBrush(QBrush(color))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawPolygon([QPointF(-10, 0), QPointF(2, -5.5), QPointF(2, 5.5)])
                painter.restore()
        if self.transform().m11() > 0.34 and self.positions:
            painter.save()
            font = QFont(self.font())
            font.setPixelSize(13)
            font.setBold(True)
            painter.setFont(font)
            painter.setPen(QColor("#5d5e70"))
            columns_x = sorted({point.x() for point in self.positions.values()})
            total = len(columns_x)
            for index, column_x in enumerate(columns_x):
                caption = (
                    "Core wildcards"
                    if index == 0
                    else "Inner leaves"
                    if index == total - 1
                    else f"Layer {index + 1}"
                )
                painter.drawText(
                    QRectF(column_x, -86, CARD_WIDTH, 22), Qt.AlignmentFlag.AlignCenter, caption
                )
            painter.restore()

    def drawForeground(self, painter, rect):
        if self.selected and self.selected in self.cards:
            painter.setPen(QPen(QColor(ACCENT), 1.7))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(
                self.cards[self.selected].sceneBoundingRect().adjusted(-3, -3, 3, 3), 10, 10
            )
        if not self.cards:
            painter.save()
            painter.resetTransform()
            painter.translate(QPointF(self.viewport().rect().center()))
            painter.setPen(QColor("#ececec"))
            font = QFont(self.font())
            font.setPixelSize(21)
            font.setBold(True)
            painter.setFont(font)
            painter.drawText(QRectF(-280, -46, 560, 32), Qt.AlignmentFlag.AlignCenter, "No wildcards here yet")
            font.setPixelSize(14)
            font.setBold(False)
            painter.setFont(font)
            painter.setPen(QColor("#bdbdbd"))
            for y, line in (
                (6, "Add one with New wildcard; Save creates the file in this bank."),
                (30, "Each .txt in wildcards/ (and its subfolders) becomes a card."),
            ):
                painter.drawText(QRectF(-300, y, 600, 22), Qt.AlignmentFlag.AlignCenter, line)
            painter.restore()

    # -- interaction -------------------------------------------------------

    def contextMenuEvent(self, event):
        if isinstance(self.itemAt(event.pos()), QGraphicsProxyWidget):
            return super().contextMenuEvent(event)
        self.manager.bank_menu(event.globalPos())
        event.accept()

    def mousePressEvent(self, event):
        if event.button() in (Qt.MouseButton.LeftButton, Qt.MouseButton.MiddleButton):
            hit = self.itemAt(event.position().toPoint())
            if not isinstance(hit, QGraphicsProxyWidget):
                self.scene().clearFocus()
                self.select(None)
                point = event.position().toPoint()
                self.panning = (
                    point,
                    self.horizontalScrollBar().value(),
                    self.verticalScrollBar().value(),
                )
                self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.panning:
            point = event.position().toPoint()
            self.horizontalScrollBar().setValue(
                self.panning[1] - (point.x() - self.panning[0].x())
            )
            self.verticalScrollBar().setValue(
                self.panning[2] - (point.y() - self.panning[0].y())
            )
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self.panning:
            self.panning = None
            self.viewport().unsetCursor()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event):
        if not event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            focus = self.scene().focusItem()
            if focus is not None and hasattr(focus, "widget"):
                inner = focus.widget().focusWidget()
                if isinstance(inner, QPlainTextEdit):
                    return super().wheelEvent(event)
        self.zoom(1.14 if event.angleDelta().y() > 0 else 1 / 1.14)
        event.accept()

    def keyPressEvent(self, event):
        if event.matches(QKeySequence.StandardKey.SelectAll):
            event.accept()
            return
        if event.key() == Qt.Key.Key_F and not self.scene().focusItem():
            self.fit()
            event.accept()
            return
        if event.key() == Qt.Key.Key_Escape:
            self.select(None)
            self.scene().clearFocus()
            self.manager.app.notify("Ready")
            event.accept()
            return
        super().keyPressEvent(event)


class Manager(QWidget):
    """The Wildcards tab: toolbar, map and status strip for one bank."""

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.model: BankModel | None = None
        self.loaded = False
        self.setObjectName("managerRoot")
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self.strip = QFrame()
        self.strip.setObjectName("strip")
        self.strip.setFixedHeight(57)
        bar = QHBoxLayout(self.strip)
        bar.setContentsMargins(14, 0, 14, 0)
        bar.setSpacing(7)
        self.bank_box = QComboBox()
        self.bank_box.setAccessibleName("Wildcards bank to manage")
        self.bank_box.setMinimumWidth(190)
        self.bank_box.currentIndexChanged.connect(self.bank_changed)
        bar.addWidget(label("Bank", name="muted"))
        bar.addWidget(self.bank_box)
        self.reload_button = button("Reload", "retry", self.reload, "Rescan the bank from disk (F5)")
        self.save_button = button("Save", "save", self.save_changes, "Write every edit back to the bank")
        self.add_button = button("New wildcard", "plus", self.new_wildcard, "Create a wildcard file in this bank")
        bar.addWidget(self.reload_button)
        bar.addWidget(self.save_button)
        bar.addWidget(self.add_button)
        bar.addWidget(
            button(symbol="fit", callback=lambda: self.map.fit(), tip="Fit graph (F)", flat=True)
        )
        bar.addStretch(1)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Filter wildcards and entries…")
        self.search.setClearButtonEnabled(True)
        self.search.addAction(icon("search", "#a2a2a2"), QLineEdit.ActionPosition.LeadingPosition)
        self.search.setMinimumWidth(200)
        self.search.textChanged.connect(self.apply_filter)
        bar.addWidget(self.search)
        bar.addWidget(button(symbol="minus", callback=lambda: self.map.zoom(1 / 1.18), tip="Zoom out", flat=True))
        self.zoom_label = label("100%", name="small")
        self.zoom_label.setFixedWidth(42)
        self.zoom_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        bar.addWidget(self.zoom_label)
        bar.addWidget(button(symbol="plus", callback=lambda: self.map.zoom(1.18), tip="Zoom in", flat=True))
        root.addWidget(self.strip)
        self.map = ManagerMap(self)
        root.addWidget(self.map, 1)
        status = QFrame()
        status.setObjectName("status")
        status.setFixedHeight(37)
        foot = QHBoxLayout(status)
        foot.setContentsMargins(14, 0, 14, 0)
        foot.setSpacing(9)
        self.stats = label("·", name="small")
        foot.addWidget(self.stats, 1)
        self.dirty_label = label("", name="muted")
        foot.addWidget(self.dirty_label)
        root.addWidget(status)
        self.wheel = RadialMenu(self)

    # -- bank selection and loading ---------------------------------------

    def open(self):
        """Load on first visit; refresh the numbers when revisiting."""
        if not self.loaded:
            self.reload(confirm=False)
        else:
            self.update_stats()

    def refresh_banks(self):
        current = self.model.bank if self.model else ""
        self.bank_box.blockSignals(True)
        self.bank_box.clear()
        banks = list_banks(self.app.store.root)
        self.bank_box.addItem("wildcards (root)", "")
        for name in banks[1:]:
            self.bank_box.addItem(name, name)
        index = self.bank_box.findData(current)
        self.bank_box.setCurrentIndex(max(0, index))
        self.bank_box.blockSignals(False)

    def select_bank(self, bank: str):
        bank = bank or ""
        if self.model is not None and self.model.bank != bank and self.model.dirty():
            answer = QMessageBox.question(
                self,
                "Unsaved wildcard edits",
                "Discard unsaved edits and open another bank?",
            )
            if answer != QMessageBox.StandardButton.Yes:
                self.refresh_banks()  # snap the selector back to the loaded bank
                return
        if self.model is None or self.model.bank != bank:
            try:
                self.model = BankModel(self.app.store.root, bank)
            except WorkflowError as exc:
                self.app.notify(str(exc), True)
                return
        self.loaded = True
        self.refresh_banks()
        self.map.rebuild()
        self.map.fit()
        self.update_stats()

    def bank_changed(self, _index):
        if self.bank_box.signalsBlocked() or not self.loaded:
            return
        self.reload()  # confirm=True keeps unsaved edits from vanishing

    def reload(self, confirm=True):
        if confirm and self.model and self.model.dirty():
            answer = QMessageBox.question(
                self,
                "Unsaved wildcard edits",
                "Discard unsaved edits and rescan the bank from disk?",
            )
            if answer != QMessageBox.StandardButton.Yes:
                self.refresh_banks()  # snap the selector back to the loaded bank
                return
        try:
            self.model = BankModel(self.app.store.root, self.bank_box.currentData() or "")
        except WorkflowError as exc:
            self.app.notify(str(exc), True)
            return
        self.loaded = True
        self.refresh_banks()
        self.map.rebuild()
        self.map.fit()
        self.update_stats()
        self.app.notify("Wildcards bank loaded · " + (self.model.bank or "root"))

    # -- editing -----------------------------------------------------------

    def card_changed(self, name: str):
        if self.model is None:
            return
        proxy = self.map.cards.get(name)
        if proxy is None:
            return
        card = proxy.widget()
        self.model.set_text(name, card.text())
        card.resize_for(len(self.model.lines(name)))
        card.highlighter.rehighlight()
        card.refresh_badges()
        self.map.relayout()
        self.update_stats()
        self.set_dirty()

    def save_changes(self):
        if self.model is None:
            return
        for proxy in self.map.cards.values():
            if proxy.widget().touched:
                proxy.widget().commit_now()
        if not self.model.dirty():
            self.app.notify("Nothing to save — the bank matches disk.")
            return
        try:
            report = self.model.save()
        except WorkflowError as exc:
            self.app.notify(str(exc), True)
            QMessageBox.warning(self, "Cannot save the bank", str(exc))
            return
        except OSError:
            self.app.notify("Cannot write to wildcards/. Check permissions.", True)
            return
        self.refresh_banks()
        self.map.rebuild()
        self.map.apply_filter(self.search.text())
        self.update_stats()
        self.app.notify("Wildcards saved · " + report)

    def new_wildcard(self):
        if self.model is None:
            return
        name = ask(
            self,
            "New wildcard",
            "colors/warm",
            "Name",
            200,
            "A relative name, folders included — colors/warm creates colors/warm.txt when you save.",
        )
        if not name:
            return
        try:
            self.model.add_file(name)
        except WorkflowError as exc:
            self.app.notify(str(exc), True)
            return
        self.map.rebuild()
        self.update_stats()
        self.set_dirty()
        self.map.select(name)
        proxy = self.map.cards.get(name)
        if proxy:
            self.map.ensureVisible(proxy)
            proxy.widget().body.setFocus()

    def delete_wildcard(self, name: str):
        if self.model is None:
            return
        answer = QMessageBox.question(
            self,
            "Delete wildcard",
            f"Mark '{name}' ({self.model.entries(name)} entries) for deletion?\n\n"
            "The file is removed from disk when you press Save.",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.model.mark_deleted(name)
        self.map.rebuild()
        self.update_stats()
        self.set_dirty()
        self.app.notify(f"'{name}' marked for deletion · press Save to remove the file")

    # -- presentation ------------------------------------------------------

    def apply_filter(self, term):
        if self.loaded:
            self.map.apply_filter(term)

    def focus_search(self):
        self.search.setFocus()
        self.search.selectAll()

    def update_stats(self):
        if self.model is None:
            self.stats.setText("·")
            return
        files, entries, broken = self.model.stats()
        text = f"{files} wildcards · {entries:,} entries"
        if broken:
            text += f" · {broken} broken reference(s)"
        if self.model.dirty():
            text += " · unsaved changes"
        self.stats.setText(text)
        self.set_dirty()
        self.map.viewport().update()

    def set_stats(self, text: str):
        self.stats.setText(text)

    def set_dirty(self):
        if self.model and self.model.dirty():
            self.dirty_label.setText("● Unsaved — Save writes files to the bank")
            self.dirty_label.setStyleSheet("color:" + CHOICE_COLOR + ";")
            self.save_button.setText("  Save ●")
        else:
            self.dirty_label.setText("")
            self.save_button.setText("Save")

    # -- menus -------------------------------------------------------------

    def bank_menu(self, point):
        self.wheel.open_at(
            point,
            "Bank",
            (
                Choice("New wildcard…", "plus", self.new_wildcard, "#94dbce"),
                Choice("Fit graph", "fit", self.map.fit, "#e7e7e7"),
                Choice("Reload bank", "retry", self.reload, "#b1cafb", "Rescan the bank from disk (F5)"),
                Choice(
                    "Save changes",
                    "save",
                    self.save_changes if self.model and self.model.dirty() else None,
                    ACCENT,
                ),
                Choice(
                    "Bank statistics",
                    "stats",
                    self.show_stats if self.model and self.model.files else None,
                    "#f2b978",
                ),
            ),
        )

    def card_menu(self, card, point):
        name = card.name
        model = self.model
        if model is None:
            return
        self.wheel.open_at(
            point,
            name.rsplit("/", 1)[-1],
            (
                Choice(
                    "Focus wildcard",
                    "search",
                    lambda: self.map.focus(name),
                    "#aad0ff",
                    "Zoom to this wildcard",
                ),
                Choice(
                    "Add entry",
                    "plus",
                    lambda: card.widget().add_entry(),
                    "#94dbce",
                    "Append an empty line to this wildcard",
                ),
                Choice(
                    "Copy reference",
                    "copy",
                    lambda: self.copy_reference(name),
                    "#a6ccff",
                    "Copy the __name__ syntax for prompts",
                ),
                Choice(
                    "References…",
                    "graph",
                    lambda: self.show_references(name),
                    "#6edce9",
                    "What refers here and what this refers to",
                ),
                Choice(
                    "Delete wildcard…",
                    "delete",
                    lambda: self.delete_wildcard(name),
                    "#ff9595",
                    "Mark the file for deletion, applied on Save",
                ),
                Choice(
                    "New wildcard…",
                    "wildcards_write",
                    self.new_wildcard,
                    "#f0a8d8",
                    "Create another wildcard file in this bank",
                ),
                Choice("Fit graph", "fit", self.map.fit, "#e7e7e7"),
                Choice(
                    "Save changes",
                    "save",
                    self.save_changes if model.dirty() else None,
                    ACCENT,
                    "Write every edit back to the bank",
                ),
            ),
        )

    def copy_reference(self, name):
        QApplication.clipboard().setText(f"__{name}__")
        self.app.notify("Copied __" + name + "__")

    def show_references(self, name):
        incoming = self.model.incoming(name)
        outgoing = self.model.outgoing(name)
        broken = self.model.broken_for(name)
        parts = [f"__{name}__", ""]
        parts.append("Referenced by " + (f"{len(incoming)} wildcard(s):" if incoming else "nothing."))
        parts.extend(f"  {source} ×{weight}" for source, weight in incoming)
        parts.append("")
        parts.append("Refers to " + (f"{len(outgoing)} wildcard(s):" if outgoing else "nothing."))
        parts.extend(f"  {target} ×{weight}" for target, weight in outgoing)
        if broken:
            parts += ["", "Missing targets: " + ", ".join(broken)]
        show_text(self, "Wildcard references", "\n".join(parts))

    def show_stats(self):
        files, entries, broken = self.model.stats()
        show_text(
            self,
            "Bank statistics",
            f"Bank: {self.model.bank or 'wildcards (root)'}\n"
            f"Wildcards: {files}\nEntries: {entries:,}\nBroken references: {broken}",
        )
