"""A keyboard-accessible aspect browser shared by Editor and Lite."""

from PyQt6.QtCore import QRectF, QSize, Qt
from PyQt6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QListView,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
)

from .sizes import SIZES, horde_pixels
from .visuals import COLORS, button, label

TINTS = {"Both": COLORS["size"], "Krea 2": COLORS["krea"], "Anima": COLORS["anima"]}
ALIGN = Qt.AlignmentFlag.AlignCenter


def diagram(size, mini=False):
    """Keep the *actual* proportions even for asymmetrically rounded anchors."""
    w, h = size
    ratio, family = SIZES[size]
    tint = QColor(TINTS[family])
    pix = QPixmap(56, 44) if mini else QPixmap(204, 124)
    pix.fill(Qt.GlobalColor.transparent)
    pix.setDevicePixelRatio(2)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    scale = min((25 if mini else 92) / w, (18 if mini else 37) / h)
    a, b = scale * w, scale * h
    cx, cy = (14, 11) if mini else (51, 21)
    box = QRectF(cx - a / 2, cy - b / 2, a, b)
    g = QLinearGradient(box.topLeft(), box.bottomLeft())
    for at, alpha in ((0, 110), (1, 32)):
        shade = QColor(tint)
        shade.setAlpha(alpha)
        g.setColorAt(at, shade)
    p.setBrush(g)
    p.setPen(QPen(tint, 1.4))
    p.drawRoundedRect(box, 1.3, 1.3)
    if not mini:
        shade = QColor(tint)
        shade.setAlpha(104)
        p.setPen(QPen(shade, 0.7))
        for i in (1, 2):
            x, y = box.left() + i * a / 3, box.top() + i * b / 3
            p.drawLine(round(x), round(box.top()), round(x), round(box.bottom()))
            p.drawLine(round(box.left()), round(y), round(box.right()), round(y))
        font = p.font()
        font.setPixelSize(12)
        font.setBold(True)
        p.setFont(font)
        p.setPen(tint)
        p.drawText(0, 43, 102, 18, ALIGN, ratio)
    p.end()
    return QIcon(pix)


class SizeBrowser(QDialog):
    def __init__(self, owner, size):
        super().__init__(owner)
        self.setWindowTitle("Size Pick · 1 MP canvases")
        self.setMinimumSize(510, 340)
        self.resize(674, min(488, owner.screen().availableGeometry().height() - 64))
        self.selected = size
        body = QVBoxLayout(self)
        body.setContentsMargins(15, 13, 15, 14)
        body.setSpacing(10)
        header = QHBoxLayout()
        header.addWidget(label("Choose a canvas", name="subhead"))
        self.count = label(name="muted")
        header.addWidget(self.count)
        header.addStretch()
        self.family = QComboBox()
        self.family.setAccessibleName("Recommended sizes for model")
        self.family.addItems(["All models", "Anima", "Krea 2"])
        header.addWidget(self.family)
        body.addLayout(header)
        row = QHBoxLayout()
        row.setSpacing(4)
        self.direction = QButtonGroup(self)
        for i, text in enumerate(("All shapes", "Landscape", "Portrait", "Square")):
            b = button(text)
            b.setAutoDefault(False)
            b.setCheckable(True)
            b.setChecked(not i)
            b.setStyleSheet(
                "QPushButton:checked{background:#503b29;color:#ffc68b;border:1px solid #ba7e49;}"
            )
            self.direction.addButton(b, i)
            row.addWidget(b, 1)
        body.addLayout(row)
        self.tiles = QListWidget()
        self.tiles.setAccessibleName("Aspect ratios and pixel sizes")
        self.tiles.setViewMode(QListView.ViewMode.IconMode)
        self.tiles.setResizeMode(QListView.ResizeMode.Adjust)
        self.tiles.setMovement(QListView.Movement.Static)
        self.tiles.setIconSize(QSize(102, 62))
        self.tiles.setGridSize(QSize(123, 106))
        self.tiles.setUniformItemSizes(True)
        self.tiles.setVerticalScrollMode(QListView.ScrollMode.ScrollPerPixel)
        self.tiles.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.tiles.setStyleSheet("""
            QListWidget {background:#191919; padding:3px; border:1px solid #484848; border-top-color:#101010; font-size:12px;}
            QListWidget::item {padding:6px; background:#303030; border:1px solid #464646; border-top-color:#555; border-radius:5px;}
            QListWidget::item:hover {background:#414141; border-color:#999;}
            QListWidget::item:selected {background:#393151; border:1px solid #b096ff; color:white;}
        """)
        body.addWidget(self.tiles, 1)
        self.native = label(name="hint")
        body.addWidget(self.native)
        foot = QHBoxLayout()
        self.actual = label(name="hint")
        foot.addWidget(self.actual)
        foot.addStretch()
        foot.addWidget(button("Cancel", callback=self.reject))
        apply = button("Use size", "check", self.accept, color="#241c14")
        apply.setObjectName("run")
        apply.setDefault(True)
        foot.addWidget(apply)
        body.addLayout(foot)
        self.direction.idClicked.connect(self.populate)
        self.family.currentIndexChanged.connect(self.populate)
        self.tiles.currentItemChanged.connect(self.preview)
        self.tiles.itemActivated.connect(self.accept)
        self.populate()
        self.tiles.setFocus()

    def populate(self):
        shape = self.direction.checkedId()
        family = self.family.currentText() if self.family.currentIndex() else None
        self.tiles.blockSignals(True)
        self.tiles.clear()
        preferred = None
        sizes = sorted(SIZES, key=lambda s: (s[0] / s[1], s[0]))
        for w, h in sizes:
            ratio, model = SIZES[w, h]
            if family and model not in (family, "Both"):
                continue
            if shape and shape != (1 if w > h else 2 if w < h else 3):
                continue
            item = QListWidgetItem(diagram((w, h)), f"{w} × {h}")
            item.dimensions = (w, h)
            item.setToolTip(f"{model} · {ratio}\nHorde: {horde_pixels(w)} × {horde_pixels(h)}")
            item.setData(Qt.ItemDataRole.AccessibleTextRole, f"{model} {ratio}, {w} by {h} pixels")
            item.setTextAlignment(ALIGN)
            self.tiles.addItem(item)
            if self.selected == (w, h) or (not preferred and self.selected == (h, w)):
                preferred = item
        self.tiles.blockSignals(False)
        self.count.setText(f"·  {self.tiles.count()} sizes")
        selected = preferred or self.tiles.item(0)
        self.tiles.setCurrentItem(selected)
        self.tiles.scrollToItem(selected)

    def showEvent(self, event):
        super().showEvent(event)
        self.tiles.scrollToItem(self.tiles.currentItem())

    def preview(self, item):
        if item is None:
            return
        self.selected = w, h = item.dimensions
        ratio, model = SIZES[w, h]
        family = "Anima + Krea 2" if model == "Both" else model
        self.native.setText(
            f"{family}   ·   {ratio}   ·   Ports: {w} × {h} px   ·   {w * h / 1e6:.2f} MP"
        )
        self.native.setStyleSheet(f"color:{TINTS[model]}; font-weight:600;")
        self.actual.setText(f"Horde: {horde_pixels(w)} × {horde_pixels(h)} px  (64 px grid)")


class SizePicker(QComboBox):
    """Retain native combo keyboard selection and accessibility; show an icon grid on click."""

    def __init__(self, owner, size):
        super().__init__()
        self.owner = owner
        self.setAccessibleName("Choose canvas resolution")
        self.setToolTip("Browse shapes for Anima and Krea 2")
        self.setIconSize(QSize(28, 22))
        self.setMinimumContentsLength(13)
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        for (w, h), (ratio, model) in SIZES.items():
            self.addItem(diagram((w, h), True), f"{ratio}  ·  {w} × {h}", (w, h))
            if (w, h) == size:
                self.setCurrentIndex(self.count() - 1)

    def showPopup(self):
        browser = SizeBrowser(self.owner, self.currentData())
        if browser.exec() and browser.selected != self.currentData():
            index = list(SIZES).index(browser.selected)
            self.setCurrentIndex(index)
            self.activated.emit(index)
        browser.deleteLater()
        self.hidePopup()

    def wheelEvent(self, event):
        # Scrolling the canvas or Lite should not silently change the selected size.
        event.ignore()
