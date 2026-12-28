"""FORMATS: the size of each output, and which area belongs to text and which to the product.

Text and product get separate areas, so text can never cover the product.
All areas are (left, top, right, bottom) in pixels.
"""
from dataclasses import dataclass

MAX_UPSCALE = 2.0      # never enlarge a small product more than this; it would look blurry


@dataclass(frozen=True)
class Format:
    width: int
    height: int
    header: tuple      # shop name and offer badge
    product: tuple     # the product
    footer: tuple      # product name and price


# On 9:16, Instagram and WhatsApp cover the top 250px and bottom 350px with their own
# buttons, so all text stays between 250 and 1570.
VERTICAL = Format(1080, 1920, (64, 270, 1016, 370), (110, 430, 970, 1370), (64, 1430, 1016, 1560))

FORMATS = {
    "post_1x1": Format(1080, 1080, (56, 48, 1024, 138), (120, 180, 960, 860), (56, 910, 1024, 1030)),
    "post_4x5": Format(1080, 1350, (56, 56, 1024, 150), (110, 205, 970, 1110), (56, 1170, 1024, 1295)),
    "status_9x16": VERTICAL,
    "reel_9x16": VERTICAL,
}


@dataclass(frozen=True)
class Box:
    """Where the cut-out goes: top-left corner and one single scale (never stretched)."""
    x: float
    y: float
    scale: float

    def zoomed(self, z, ax, ay):
        """The same box, zoomed by z around the fixed point (ax, ay)."""
        return Box(ax + (self.x - ax) * z, ay + (self.y - ay) * z, self.scale * z)


def fit_box(cut, area, hang=False):
    """Largest box that fits the area. Stands on the area's floor, or centred if hang."""
    from .cutout import PAD
    left, top, right, bottom = area
    w, h = cut.content
    s = min((right - left) / w, (bottom - top) / h, MAX_UPSCALE)
    x = (left + right) / 2 - (w / 2 + PAD) * s
    y = (top + bottom) / 2 - (h / 2 + PAD) * s if hang else bottom - (h + PAD) * s
    return Box(x, y, s)
