"""POSTS v2: bold pictures. Headline band, sticker badge, colour block behind the price, shop name strip.

Made in Python, not in Remotion: the strict check needs the product's exact pixels, and Python resizes
them once with no browser in between. Every area is separate, so nothing can cover the product.
"""
from dataclasses import dataclass

import cv2
import numpy as np

from . import scene, text
from .formats import fit_box
from .scene import rgb
from .text import DARK, LIGHT


@dataclass(frozen=True)
class Layout:
    """Areas are (left, top, right, bottom). Fills run to the picture's edge."""
    width: int
    height: int
    band: int              # the headline band is filled from the top down to here
    headline: tuple        # where the headline text goes (narrower when there is a sticker)
    sticker: tuple         # centre x, centre y, radius
    product: tuple
    footer: tuple          # name and price
    strip: tuple           # shop name; colour runs from its top to the bottom of the picture
    rows: int = 2          # most lines in the headline


LAYOUTS = {
    "post_1x1": Layout(1080, 1080, 176, (48, 16, 1032, 160), (925, 132, 110), (110, 262, 970, 800),
                       (56, 836, 1024, 966), (48, 992, 1032, 1080)),
    "post_4x5": Layout(1080, 1350, 222, (56, 22, 1024, 202), (912, 172, 128), (100, 322, 980, 1040),
                       (56, 1080, 1024, 1226), (56, 1256, 1024, 1350)),
    # Text on 9:16 stays between 250 and 1570, clear of the apps' own buttons.
    "status_9x16": Layout(1080, 1920, 446, (64, 258, 1016, 430), (902, 436, 132), (110, 590, 970, 1288),
                          (64, 1326, 1016, 1468), (64, 1492, 1016, 1568)),
    "cover": Layout(1080, 1350, 372, (56, 26, 1024, 350), (900, 352, 128), (100, 500, 980, 1210),
                    (56, 1226, 1024, 1240), (56, 1256, 1024, 1350), rows=3),
}


def _wrap(words, size, max_w):
    lines = []
    for w in words.split():
        joined = f"{lines[-1]} {w}" if lines else w
        if lines and text.shape(joined, True)[1] * size / 1000 + 4 <= max_w:
            lines[-1] = joined
        else:
            lines.append(w)
    return lines


def fit_lines(words, max_w, max_h, rows, biggest=170, smallest=30):
    """Largest text that fits the width, the height and the number of lines. Returns masks and step."""
    for size in range(biggest, smallest - 1, -2):
        lines = _wrap(words, size, max_w)
        step = int(size * 1.24)
        if (len(lines) <= rows and len(lines) * step <= max_h
                and all(text.shape(s, True)[1] * size / 1000 + 4 <= max_w for s in lines)):
            return [text.text_mask(s, size) for s in lines], step
    return [text.fit_mask(words, smallest, max_w)], int(smallest * 1.24)


def sticker(kind, words, radius, colour, turn=-9):
    """The offer badge, in the category's shape, slightly turned."""
    ss, c = 4, radius * 4
    a = np.linspace(0, 2 * np.pi, 360, endpoint=False)
    if kind == "tag":
        pts = np.array([(-.62, -.96), (.62, -.96), (.88, -.62), (.88, .96), (-.88, .96), (-.88, -.62)])
    else:
        r = {"scallop": 0.93 + 0.07 * np.abs(np.cos(a * 8)), "seal": 0.965 + 0.035 * np.cos(a * 20),
             "burst": 0.9 + 0.1 * (4 * np.abs((a * 16 / (2 * np.pi)) % 1 - 0.5) - 1)}[kind]
        pts = np.stack([r * np.cos(a), r * np.sin(a)], 1)
    m = np.zeros((2 * c, 2 * c), np.uint8)
    cv2.fillPoly(m, [np.round(pts * 0.98 * c + c).astype(np.int32)], 255)
    p = np.zeros((2 * radius, 2 * radius, 4), np.uint8)
    p[..., :3] = colour
    p[..., 3] = cv2.resize(m, (2 * radius, 2 * radius), interpolation=cv2.INTER_AREA)
    masks, step = fit_lines(words, int(radius * 1.36), int(radius * 1.2), 2, int(radius * 0.72), 18)
    y = radius - len(masks) * step // 2 - (masks[0].shape[0] - step) // 2
    for k in masks:
        text._stamp(p, k, radius - k.shape[1] // 2, y, text.ink_on(colour))
        y += step
    turned = cv2.warpAffine(p, cv2.getRotationMatrix2D((radius, radius), -turn, 1), (2 * radius, 2 * radius),
                            flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(*map(int, colour), 0))
    return turned


def compose(which, tpl, shop, cut, headline, name="", price="", offer="", strip_right=""):
    """One finished picture. Returns (picture, product place, list of (what, area) for the tests)."""
    lay = LAYOUTS[which]
    W, H = lay.width, lay.height
    accent, accent2 = rgb(shop["accent"]), rgb(shop["accent2"])
    box = fit_box(cut, lay.product, tpl["surface"] == "wall")
    img = scene.still(tpl, cut, box, W, H)
    placed = []

    def put(what, patch, x, y):
        text.blit(img, patch, int(x), int(y))
        placed.append((what, (int(x), int(y), int(x) + patch.shape[1], int(y) + patch.shape[0])))

    def fill(what, area, colour):
        l, t, r, b = area
        img[t:b, l:r] = np.round(colour)
        placed.append((what, area))

    # Headline band, with a thin line in the second brand colour under it.
    fill("band", (0, 0, W, lay.band), accent)
    fill("band line", (0, lay.band, W, lay.band + 10), accent2)
    l, t, r, b = lay.headline
    cx, cy, rad = lay.sticker
    masks, step = fit_lines(headline, (cx - rad - 28 if offer else r) - l, b - t, lay.rows, 150)
    y = (t + b) / 2 - len(masks) * step / 2 - (masks[0].shape[0] - step) / 2
    for m in masks:
        p = text._patch(m.shape[1], m.shape[0])
        text._stamp(p, m, 0, 0, text.ink_on(accent))
        put("headline", p, l if offer else (l + r - m.shape[1]) / 2, y)
        y += step
    if offer:
        put("sticker", sticker(tpl["motion"]["sticker"], offer, rad, accent2), cx - rad, cy - rad)

    # Name on a light card, price on a solid block of colour next to it.
    l, t, r, b = lay.footer
    h, parts = b - t, []
    if price:
        m = text.fit_mask(price, int(h * 0.66), int((r - l) * (0.5 if name else 0.8)))
        p = text._panel(m.shape[1] + 72, h, 18, accent2)
        text._stamp(p, m, 36, (h - m.shape[0]) // 2, text.ink_on(accent2))
        parts.append(("price", p))
    if name:
        used = parts[0][1].shape[1] if parts else 0
        m = text.fit_mask(name, int(h * 0.40), r - l - used - 64 - 14)
        p = text._panel(m.shape[1] + 64, h, 18, LIGHT)
        text._stamp(p, m, 32, (h - m.shape[0]) // 2, DARK)
        parts.insert(0, ("name", p))
    x = (l + r - sum(p.shape[1] for _, p in parts) - 14 * (len(parts) - 1)) / 2
    for what, p in parts:
        put(what, p, x, t)
        x += p.shape[1] + 14

    # Shop name strip.
    l, t, r, b = lay.strip
    dark = accent * 0.45
    fill("strip", (0, t, W, H), dark)
    ink, h = text.ink_on(dark), b - t
    right = text.fit_mask(strip_right or shop["handle"], int(h * 0.36), (r - l) // 2 - 20, bold=False, min_size=22) if (strip_right or shop["handle"]) else None
    left = text.fit_mask(shop["name"], int(h * 0.46), r - l - (right.shape[1] + 30 if right is not None else 0))
    for what, m, x in (("shop", left, l), ("handle", right, r - (right.shape[1] if right is not None else 0))):
        if m is not None:
            p = text._patch(m.shape[1], m.shape[0])
            text._stamp(p, m, 0, 0, ink)
            put(what, p, x, (t + b - m.shape[0]) / 2)
    return img, box, placed


def closing(shop, order, W=1080, H=1350):
    """Last carousel slide: shop, city, handle and "DM to order". No product on it."""
    accent, accent2 = rgb(shop["accent"]), rgb(shop["accent2"])
    img = np.empty((H, W, 3), np.uint8)
    img[:] = np.round(accent * 0.68)
    ink = text.ink_on(img[0, 0])
    img[:26] = img[-26:] = np.round(accent2)
    masks, step = fit_lines(shop["name"], 900, 460, 3, 150)
    lines = [(m, step) for m in masks]
    lines += [(text.fit_mask(s, size, 900, bold), int(size * 1.7)) for s, size, bold in ((shop["city"], 56, False), (shop["handle"], 56, True)) if s]
    label = text.pill(order, 130, accent2, 800)
    y = (H - sum(s for _, s in lines) - 60 - 130) // 2
    for m, s in lines:
        p = text._patch(m.shape[1], m.shape[0])
        text._stamp(p, m, 0, 0, ink)
        text.blit(img, p, (W - m.shape[1]) // 2, y)
        y += s
    text.blit(img, label, (W - label.shape[1]) // 2, y + 60)
    return img
