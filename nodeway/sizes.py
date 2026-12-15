"""1 MP canvas choices. Native anchors are distinct from Horde's 64px grid."""

from __future__ import annotations

# Labels describe the nominal aspect class; dimensions are always shown as well.
# Krea 2 Turbo's published 1K buckets and Anima's common ~1 MP shapes, plus
# useful intermediate Horde-native ratios. Portraits use the same anchors.
_LANDSCAPE = (
    ("1:1", 1024, 1024, "Both"),
    ("5:4", 1152, 928, "Krea 2"),
    ("4:3", 1184, 896, "Krea 2"),
    ("3:2", 1248, 832, "Krea 2"),
    ("16:9", 1376, 768, "Krea 2"),
    ("2.35:1", 1568, 672, "Krea 2"),
    ("17:15", 1088, 960, "Anima"),
    ("9:7", 1152, 896, "Anima"),
    ("19:13", 1216, 832, "Anima"),
    ("8:5", 1280, 800, "Anima"),
    ("5:3", 1280, 768, "Anima"),
    ("16:9", 1344, 768, "Anima"),
    ("2:1", 1408, 704, "Anima"),
    ("23:11", 1472, 704, "Anima"),
    ("21:9", 1536, 640, "Anima"),
    ("5:2", 1600, 640, "Anima"),
    ("3:1", 1728, 576, "Anima"),
    ("4:1", 2048, 512, "Anima"),
)
SIZES = {(w, h): (ratio, model) for ratio, w, h, model in _LANDSCAPE}
SIZES.update(
    {
        (h, w): (":".join(reversed(ratio.split(":"))), model)
        for ratio, w, h, model in _LANDSCAPE
        if w != h
    }
)


def horde_pixels(size: int) -> int:
    """Horde accepts multiples of 64. Resolve half-steps towards the smaller job."""
    return max(64, min(3072, ((size + 31) // 64) * 64))
