"""Controls shared by the canvas and Lite. All edits target the same working copy."""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QHBoxLayout,
    QLineEdit,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .images import scaled_size
from .model import LORA_DEFAULTS, RESIZE_DEFAULTS
from .sizes import SIZES, horde_pixels
from .visuals import button, label


def dynamic_toggle(app, node, parent=None):
    control = QCheckBox("Dynamic prompts", parent)
    control.setToolTip(
        "Sample once per run, e.g. {dawn|dusk} or __places__ from wildcards/places.txt. "
        "Off sends exactly what you typed."
    )
    control.setChecked(node.get("dynamicPrompts", False))
    control.toggled.connect(lambda on: app.patch(node["id"], {"dynamicPrompts": on}, False))
    return control


class LoraControl(QWidget):
    """Editing a field does not rebuild the canvas or lose keyboard focus."""

    def __init__(self, app, node, parent=None):
        super().__init__(parent)
        cfg = {**LORA_DEFAULTS, **node}
        key = node["id"]

        def change(field, value):
            app.patch(key, {field: value}, False, (key, field))

        body = QVBoxLayout(self)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(7)
        flags = QHBoxLayout()
        self.enabled = QCheckBox("Enabled")
        self.enabled.setChecked(cfg["loraEnabled"])
        self.enabled.setToolTip("Turn off to bypass this LoRA and its triggers without rewiring.")
        flags.addWidget(self.enabled)
        flags.addSpacing(8)
        self.version = QCheckBox("Version ID")
        self.version.setChecked(cfg["isVersion"])
        self.version.setToolTip("Use a specific numeric Civitai version ID, not a model page ID.")
        flags.addWidget(self.version)
        flags.addStretch()
        if parent:
            flags.addWidget(label("LoRA", name="muted"))
        body.addLayout(flags)
        self.name = QLineEdit(cfg["loraName"])
        self.name.setMaxLength(255)
        self.name.setAccessibleName("LoRA name or Civitai ID")
        self.name.textChanged.connect(lambda text: change("loraName", text))
        body.addWidget(self.name)

        strengths = QHBoxLayout()
        strengths.setSpacing(6)
        self.weights = {}
        for field, title in (("modelWeight", "Model"), ("clipWeight", "CLIP")):
            box = QDoubleSpinBox()
            box.setAccessibleName(title + " strength")
            box.setRange(-5, 5)
            box.setSingleStep(0.05)
            box.setValue(cfg[field])
            box.valueChanged.connect(lambda value, k=field: change(k, value))
            self.weights[field] = box
            strengths.addWidget(label(title))
            strengths.addWidget(box, 1)
        body.addLayout(strengths)
        body.addWidget(label("Trigger words (optional)", name="small"))
        self.triggers = QLineEdit(cfg["triggerWords"])
        self.triggers.setMaxLength(2000)
        self.triggers.setPlaceholderText("Append to positive prompt")
        self.triggers.setAccessibleName("Trigger words")
        self.triggers.textChanged.connect(lambda text: change("triggerWords", text))
        body.addWidget(self.triggers)

        self.enabled.toggled.connect(lambda value: change("loraEnabled", value))
        self.version.toggled.connect(lambda value: change("isVersion", value))
        self.enabled.toggled.connect(self.refresh)
        self.version.toggled.connect(self.refresh)
        self.refresh()

    def refresh(self):
        self.name.setPlaceholderText(
            "Numeric Civitai version ID" if self.version.isChecked() else "LoRA name or Civitai ID"
        )
        for control in (self.name, self.version, self.triggers, *self.weights.values()):
            control.setEnabled(self.enabled.isChecked())


class ResizeControl(QWidget):
    """Live dimension preview, separate limits retained when changing units."""

    def __init__(self, app, node, original=None, parent=None):
        super().__init__(parent)
        self.app, self.key = app, node["id"]
        self.original = original
        cfg = {**RESIZE_DEFAULTS, **node}
        body = QVBoxLayout(self)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(5)
        top = QHBoxLayout()
        body.addLayout(top)
        self.toggle = QCheckBox("Resize down")
        self.toggle.setToolTip(
            "Reduce output dimensions without cropping or enlarging the original."
        )
        self.toggle.setChecked(cfg["resize"])
        top.addWidget(self.toggle)
        top.addStretch(1)
        self.info = label(name="small")
        top.addWidget(self.info)
        row = QHBoxLayout()
        row.setSpacing(7)
        self.mode = QComboBox()
        for name, value in [
            ("Longest side", "longest"),
            ("Shortest side", "shortest"),
            ("Megapixels", "megapixels"),
        ]:
            self.mode.addItem(name, value)
        self.mode.setCurrentIndex(self.mode.findData(cfg["resizeMode"]))
        row.addWidget(self.mode, 1)
        self.limit = QStackedWidget()
        self.limit.setFixedWidth(118)
        self.limit.setFixedHeight(32)
        self.pixels = QSpinBox()
        self.pixels.setRange(1, 32768)
        self.pixels.setValue(cfg["resizePixels"])
        self.pixels.setSuffix(" px")
        self.pixels.setSingleStep(64)
        self.mp = QDoubleSpinBox()
        self.mp.setRange(0.01, 100.0)
        self.mp.setSingleStep(0.1)
        self.mp.setValue(cfg["resizeMP"])
        self.mp.setSuffix(" MP")
        for spin in (self.pixels, self.mp):
            self.limit.addWidget(spin)
            spin.valueChanged.connect(self.change)
        self.toggle.toggled.connect(self.change)
        self.mode.currentIndexChanged.connect(self.change)
        row.addWidget(self.limit)
        body.addLayout(row)
        self.refresh()

    def refresh(self):
        settings = {
            "resize": self.toggle.isChecked(),
            "resizeMode": self.mode.currentData(),
            "resizePixels": self.pixels.value(),
            "resizeMP": self.mp.value(),
        }
        self.limit.setCurrentIndex(1 if settings["resizeMode"] == "megapixels" else 0)
        for widget in (self.mode, self.limit):
            widget.setEnabled(settings["resize"])
        if self.original:
            w, h = scaled_size(*self.original, settings)
            self.info.setText(f"{w} × {h} px")
            self.info.setToolTip(
                f"Source: {self.original[0]} × {self.original[1]}\nOutput: {w} × {h}"
            )
        else:
            self.info.setText("Keep aspect ratio")
        return settings

    def change(self):
        self.app.patch(self.key, self.refresh(), False, group="resize:" + self.key)


class SizeControl(QWidget):
    def __init__(self, app, node, parent=None):
        super().__init__(parent)
        width, height = node["width"], node["height"]
        body = QVBoxLayout(self)
        body.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        row.setSpacing(6)
        picker = QComboBox()
        picker.setMinimumContentsLength(15)
        picker.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        picker.setMaxVisibleItems(16)
        for (w, h), (ratio, model) in SIZES.items():
            picker.addItem(f"{ratio}   ·   {w} × {h}   ·   {model}", (w, h))
            if (width, height) == (w, h):
                picker.setCurrentIndex(picker.count() - 1)
        row.addWidget(picker, 1)

        def set_size(size):
            app.patch(node["id"], {"width": size[0], "height": size[1]})

        picker.activated.connect(lambda i: set_size(picker.itemData(i)))
        swap = button(
            symbol="swap", callback=lambda: set_size((height, width)), tip="Swap width and height"
        )
        swap.setEnabled(width != height)
        row.addWidget(swap)
        body.addLayout(row)
        hint = label(
            f"Horde request: {horde_pixels(width)} × {horde_pixels(height)} px", name="small"
        )
        hint.setToolTip("Stable Horde accepts multiples of 64. Ports carry native dimensions.")
        hint.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        body.addWidget(hint)
