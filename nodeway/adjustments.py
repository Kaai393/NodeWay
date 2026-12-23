"""Native grading panel. Only the current on-device source can be previewed."""

from __future__ import annotations

import logging

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QGridLayout,
    QHBoxLayout,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .images import decode
from .model import ADJUSTMENTS, WorkflowError, incoming, node_by_id
from .postprocessing import adjusted_image
from .visuals import button, label

log = logging.getLogger(__name__)
PRESETS = {
    "Neutral": {},
    "Golden hour": {"temperature": 40, "vibrance": 20, "highlights": -12, "bloom": 28},
    "Silver print": {"saturation": -100, "contrast": 18, "shadows": 6, "sharpness": 15},
    "Cool dusk": {"temperature": -38, "shadows": -8, "brightness": -8, "vibrance": 32},
    "Soft light": {"contrast": -10, "bloom": 62, "brightness": 5, "temperature": 10},
    "Crisp detail": {"hdr": 48, "vibrance": 16, "contrast": 8, "sharpness": 25},
}
HINTS = {
    "highlights": "Lighten or darken the bright tones independently.",
    "shadows": "Lift or deepen the darkest tones independently.",
    "hue": "Rotate colors around the color wheel in degrees.",
    "temperature": "Shift midtones toward cool blue or warm amber.",
    "vibrance": "Change muted colors more than already saturated colors.",
    "hdr": "Compress the tonal range and bring out local detail in a single exposure.",
    "bloom": "Diffuse a soft glow around the brightest pixels.",
}


class _FocusWheel:
    def wheelEvent(self, event):
        if self.hasFocus():
            super().wheelEvent(event)
        else:
            event.ignore()


class Slider(_FocusWheel, QSlider):
    pass


class Number(_FocusWheel, QSpinBox):
    pass


class AdjustmentDialog(QDialog):
    def __init__(self, owner, settings, source=None, rotate=0, flip_h=False, flip_v=False):
        super().__init__(owner)
        self.setWindowTitle("Postprocessing")
        self.source = source if source is not None else QImage()
        self.inputs = {}
        self.loading = False
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.render_preview)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 14, 16, 14)
        outer.setSpacing(12)
        top = QHBoxLayout()
        top.addWidget(label("Postprocessing", name="title"))
        top.addStretch()
        self.preset = QComboBox()
        self.preset.setAccessibleName("Look")
        self.preset.addItems(["Custom", *PRESETS])
        top.addWidget(self.preset)
        top.addWidget(button("Reset", "undo", lambda: self.set_values({}, {"rotate": 0, "flipH": False, "flipV": False})))
        outer.addLayout(top)
        content = QHBoxLayout()
        content.setSpacing(12)
        left = QVBoxLayout()
        self.preview = label(
            "Connect an image first.\nFor generated images, run once\nto make a preview available."
        )
        self.preview.setMinimumSize(206, 140)
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setStyleSheet(
            "background:#14151c; border:1px solid #41424d; border-radius:6px; color:#aaa;"
        )
        self.preview.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        left.addWidget(self.preview, 1)
        self.original = QCheckBox("Show original")
        self.original.setEnabled(not self.source.isNull())
        self.original.toggled.connect(self.render_preview)
        left.addWidget(self.original)
        content.addLayout(left, 1)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setMinimumWidth(330)
        area.setMaximumWidth(415)
        panel = QWidget()
        panel.setObjectName("lite")
        grid = QGridLayout(panel)
        grid.setContentsMargins(0, 2, 8, 2)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(5)
        grid.setColumnStretch(1, 1)
        for row, (key, (name, low, high)) in enumerate(ADJUSTMENTS.items()):
            title = label(name)
            slider = Slider(Qt.Orientation.Horizontal)
            slider.setMinimumWidth(94)
            spin = Number()
            spin.setFixedWidth(80)
            if key == "hue":
                spin.setSuffix("°")
            for widget in (slider, spin):
                widget.setRange(low, high)
                widget.setAccessibleName(name)
                widget.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            for col, widget in enumerate((title, slider, spin)):
                grid.addWidget(widget, row, col)
                widget.setToolTip(HINTS.get(key, name))
            slider.valueChanged.connect(spin.setValue)
            spin.valueChanged.connect(slider.setValue)
            spin.valueChanged.connect(self.changed)
            self.inputs[key] = spin
        grid.setRowStretch(len(ADJUSTMENTS), 1)
        divider = label("Orientation", name="eyebrow")
        grid.addWidget(divider, len(ADJUSTMENTS) + 1, 0, 1, 3)
        turn = QComboBox()
        turn.setAccessibleName("Rotation")
        for text, value in (("None", 0), ("90° clockwise", 1), ("180°", 2), ("270° clockwise", 3)):
            turn.addItem(text, value)
        turn.setCurrentIndex(max(0, turn.findData(int(rotate or 0))))
        turn.setToolTip("Turn the result in quarter-turns, after the tonal changes.")
        turn.currentIndexChanged.connect(self.changed)
        grid.addWidget(label("Rotate"), len(ADJUSTMENTS) + 2, 0)
        grid.addWidget(turn, len(ADJUSTMENTS) + 2, 1, 1, 2)
        self.turn = turn
        flips = QHBoxLayout()
        flips.setSpacing(10)
        self.flip_h = QCheckBox("Flip horizontal")
        self.flip_h.setChecked(bool(flip_h))
        self.flip_h.setToolTip("Mirror the result left to right, after the tonal changes.")
        self.flip_v = QCheckBox("Flip vertical")
        self.flip_v.setChecked(bool(flip_v))
        self.flip_v.setToolTip("Mirror the result top to bottom, after the tonal changes.")
        self.flip_h.toggled.connect(self.changed)
        self.flip_v.toggled.connect(self.changed)
        flips.addWidget(self.flip_h)
        flips.addWidget(self.flip_v)
        flips.addStretch()
        grid.addLayout(flips, len(ADJUSTMENTS) + 3, 0, 1, 3)
        area.setWidget(panel)
        content.addWidget(area, 1)
        outer.addLayout(content, 1)
        foot = QHBoxLayout()
        note = label(
            "Local preview only. Run the workflow to apply at full resolution.", name="hint"
        )
        note.setWordWrap(True)
        foot.addWidget(note, 1)
        actions = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        actions.accepted.connect(self.accept)
        actions.rejected.connect(self.reject)
        foot.addWidget(actions)
        outer.addLayout(foot)
        self.preset.textActivated.connect(self.choose)
        self.set_values(settings)
        screen = self.screen().availableGeometry()
        self.resize(min(860, screen.width() - 48), min(540, screen.height() - 92))

    def choose(self, name):
        if name in PRESETS:
            # A preset rewrites only the tonal values; the orientation stays.
            self.loading = True
            for key, spin in self.inputs.items():
                spin.setValue(PRESETS[name].get(key, 0))
            self.loading = False
            self.changed()

    def orientation(self):
        return {
            "rotate": self.turn.itemData(self.turn.currentIndex()),
            "flipH": self.flip_h.isChecked(),
            "flipV": self.flip_v.isChecked(),
        }

    def set_values(self, options, orientation=None):
        self.loading = True
        for key, spin in self.inputs.items():
            spin.setValue(options.get(key, 0))
        if orientation is not None:
            self.turn.setCurrentIndex(max(0, self.turn.findData(orientation["rotate"])))
            self.flip_h.setChecked(orientation["flipH"])
            self.flip_v.setChecked(orientation["flipV"])
        self.loading = False
        self.changed()

    def values(self):
        return {key: spin.value() for key, spin in self.inputs.items() if spin.value()}

    def changed(self):
        if not self.loading:
            current = self.values()
            self.preset.setCurrentText(
                next((k for k, v in PRESETS.items() if v == current), "Custom")
            )
            self.timer.start(50)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.timer.start(50)

    def render_preview(self):
        if self.source.isNull():
            return
        try:
            look = self.values()
            turn = self.orientation()
            image = (
                self.source
                if self.original.isChecked()
                else adjusted_image(
                    self.source, look, turn["rotate"], turn["flipH"], turn["flipV"]
                )
            )
            self.preview.setPixmap(
                QPixmap.fromImage(image).scaled(
                    max(1, self.preview.width() - 6),
                    max(1, self.preview.height() - 6),
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
        except WorkflowError as exc:
            log.warning("Local preview failed: %s", exc)
            self.preview.setText(str(exc))


def edit_adjustments(app, key):
    node = node_by_id(app.doc, key)
    if not node:
        return
    source = QImage()
    link = incoming(app.doc, node, "image")
    if link:
        try:
            value = app.image_value(link["from"])
            if value:
                image = decode(value)
                if max(image.width(), image.height()) > 512:
                    image = image.scaled(
                        512,
                        512,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                source = image
        except WorkflowError as exc:
            log.warning("Cannot load postprocessing preview: %s", exc)
            app.notify(str(exc), True)
    dialog = AdjustmentDialog(
        app,
        node.get("adjustments", {}),
        source,
        node.get("rotate", 0),
        node.get("flipH", False),
        node.get("flipV", False),
    )
    if dialog.exec():
        look = dialog.values()
        turn = dialog.orientation()
        previous = {
            "rotate": node.get("rotate", 0),
            "flipH": node.get("flipH", False),
            "flipV": node.get("flipV", False),
        }
        if turn != previous or look != node.get("adjustments", {}):
            patch = {**turn, **({"adjustments": look} if look != node.get("adjustments", {}) else {})}
            app.patch(key, patch)
            app.notify("Adjustments updated. Run to apply at full resolution.")
    dialog.deleteLater()
