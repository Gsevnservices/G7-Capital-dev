"""TEXT: shop name, offer badge, product name and price, in English or Hindi.

HarfBuzz picks and joins the letters (needed for Hindi); we then fill their outlines.
"""
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
import uharfbuzz as hb

from .scene import rgb

FONTS = Path(__file__).resolve().parent.parent / "fonts"
DARK, LIGHT = np.array([28, 24, 22], np.float32), np.array([255, 253, 250], np.float32)
missing = set()          # characters our fonts cannot draw (for example emoji)


@lru_cache(None)
def _font(hindi, bold):
    if bold == "serif" and not hindi:            # the Cinematic headline and price: Playfair Display, semi-bold
        font = hb.Font(hb.Face(hb.Blob.from_file_path(str(FONTS / "PlayfairDisplay.ttf"))))
        font.set_variations({"wght": 600})
        return font
    name = f"NotoSans{'Devanagari' if hindi else ''}-{'Bold' if bold else 'Regular'}.ttf"
    return hb.Font(hb.Face(hb.Blob.from_file_path(str(FONTS / name))))


class _Outline:
    """Collects one letter's outline as straight segments."""
    def __init__(self):
        self.paths = []

    def moveTo(self, p):
        self.paths.append([p])

    def lineTo(self, p):
        self.paths[-1].append(p)

    def qCurveTo(self, c, p):
        a = self.paths[-1][-1]
        for t in np.linspace(0.125, 1, 8):
            self.paths[-1].append(tuple((1 - t) ** 2 * a[i] + 2 * t * (1 - t) * c[i] + t * t * p[i] for i in (0, 1)))

    def curveTo(self, c, d, p):
        a = self.paths[-1][-1]
        for t in np.linspace(0.125, 1, 8):
            self.paths[-1].append(tuple((1 - t) ** 3 * a[i] + 3 * t * (1 - t) ** 2 * c[i]
                                        + 3 * t * t * (1 - t) * d[i] + t ** 3 * p[i] for i in (0, 1)))

    def closePath(self):
        pass

    endPath = closePath


def _runs(text):
    """Split into Hindi and non-Hindi stretches, because each needs its own font."""
    out = []
    for ch in text:
        hindi = 0x0900 <= ord(ch) <= 0x097F or ch in "\u200c\u200d"
        if out and out[-1][0] == hindi:
            out[-1][1] += ch
        else:
            out.append([hindi, ch])
    return out


def shape(text, bold, track=0):
    """Text -> list of (font, letter id, x, y) plus the total width, in 1000ths of the size.

    bold: True, False or "serif". track: extra space after every letter, in 1000ths of the size.
    """
    placed, pen = [], 0.0
    for hindi, part in _runs(text):
        font = _font(hindi, bold)
        buf = hb.Buffer()
        buf.add_str(part)
        buf.guess_segment_properties()
        hb.shape(font, buf, {"lnum": True} if bold == "serif" else None)     # figures of equal height
        k = 1000 / font.face.upem
        for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
            if info.codepoint == 0:              # letter not in the font: skip it and report it
                missing.add(part[info.cluster])
                continue
            placed.append((font, info.codepoint, pen + pos.x_offset * k, pos.y_offset * k, k))
            pen += pos.x_advance * k + track
    return placed, pen


def text_mask(text, size, bold=True, track=0):
    """Draw text as a mask (0-255). Height is always 1.4 x size, so lines align."""
    placed, width = shape(text, bold, track)
    ss = 4                                       # draw 4x bigger, then shrink: smooth edges
    f = size * ss / 1000
    W, H = int(np.ceil(width * f)) + 4 * ss, int(1.4 * size) * ss
    big = np.zeros((H, max(W, ss)), np.uint8)
    base = 1.05 * size * ss
    for font, gid, x, y, k in placed:
        pen = _Outline()
        font.draw_glyph_with_pen(gid, pen)
        polys = [np.round([(2 * ss + (x + px * k) * f, base - (y + py * k) * f) for px, py in p]).astype(np.int32)
                 for p in pen.paths if len(p) > 2]
        if polys:
            one = np.zeros_like(big)
            if bold == "serif":                  # its strokes overlap: add up directions, or the overlaps become holes
                turns = np.zeros(big.shape, np.int8)
                for p in polys:
                    one[:] = 0
                    cv2.fillPoly(one, [p], 1)
                    turns += one.astype(np.int8) * (1 if cv2.contourArea(p, oriented=True) > 0 else -1)
                one = (turns != 0).astype(np.uint8) * 255
                # A stroke that crosses itself leaves slivers. They are far smaller than a real opening, as in "e".
                _, gaps, stats, _ = cv2.connectedComponentsWithStats(255 - one, connectivity=4)
                one[(stats[:, cv2.CC_STAT_AREA] < 0.002 * (size * ss) ** 2)[gaps]] = 255
            else:
                cv2.fillPoly(one, polys, 255)    # all outlines together, so holes stay open
            big = np.maximum(big, one)
    return cv2.resize(big, (big.shape[1] // ss, big.shape[0] // ss), interpolation=cv2.INTER_AREA)


def fit_mask(text, size, max_w, bold=True, min_size=26):
    """Shrink text to fit a width; if it is still too long, end it with '…'."""
    while size > min_size and shape(text, bold)[1] * size / 1000 + 4 > max_w:
        size -= 2
    while len(text) > 1 and shape(text, bold)[1] * size / 1000 + 4 > max_w:
        text = text.rstrip("…")[:-1].rstrip() + "…"
    return text_mask(text, size, bold)


# ---------- colours ----------
def contrast(a, b):
    """How readable colour a is on colour b (WCAG ratio; 4.5 and up is good)."""
    def lum(c):
        c = np.asarray(c, np.float32) / 255
        c = np.where(c <= 0.03928, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
        return float(c @ np.array([0.2126, 0.7152, 0.0722]))
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def ink_on(colour):
    """Dark or light text, whichever reads better on this colour."""
    return max((DARK, LIGHT), key=lambda c: contrast(c, colour))


# ---------- building blocks: small see-through pictures (RGBA) ----------
def _patch(w, h):
    return np.zeros((h, w, 4), np.uint8)


def _stamp(patch, mask, x, y, colour):
    """Print a text mask on a patch."""
    h, w = mask.shape
    a = mask.astype(np.float32)[..., None] / 255
    spot = patch[y:y + h, x:x + w].astype(np.float32)
    spot[..., :3] = colour * a + spot[..., :3] * (1 - a)
    spot[..., 3:] = 255 * a + spot[..., 3:] * (1 - a)
    patch[y:y + h, x:x + w] = np.round(spot).astype(np.uint8)


def _panel(w, h, r, colour):
    """A filled box with round corners."""
    m = np.zeros((h * 4, w * 4), np.uint8)
    R, b, rr = r * 4, h * 4 - 1, w * 4 - 1
    cv2.rectangle(m, (R, 0), (rr - R, b), 255, -1)
    cv2.rectangle(m, (0, R), (rr, b - R), 255, -1)
    for c in ((R, R), (rr - R, R), (R, b - R), (rr - R, b - R)):
        cv2.circle(m, c, R, 255, -1)
    p = _patch(w, h)
    p[..., :3] = colour
    p[..., 3] = cv2.resize(m, (w, h), interpolation=cv2.INTER_AREA)
    return p


def pill(text, height, colour, max_w):
    """Text inside a coloured rounded tag: used for the price and the offer."""
    m = fit_mask(text, int(height * 0.50), max_w - height)
    p = _panel(m.shape[1] + height, height, height // 2, colour)
    _stamp(p, m, height // 2, (height - m.shape[0]) // 2, ink_on(colour))
    return p


def rupees(n):
    """1499 -> ₹1,499 and 149999 -> ₹1,49,999 (Indian commas)."""
    s = str(n)
    head, tail = s[:-3], s[-3:]
    while len(head) > 2:
        tail = head[-2:] + "," + tail
        head = head[:-2]
    return "₹" + (head + "," if head else "") + tail


def overlays(fmt, tpl, shop, product, picture):
    """All text for one format: list of (what, patch, left, top)."""
    out = []
    accent = rgb(shop["accent"])
    l, t, r, b = fmt.header
    h = b - t

    # Offer badge, top right.
    badge_w = 0
    if product["offer"]:
        p = pill(product["offer"], h, accent, int(0.45 * (r - l)))
        badge_w = p.shape[1] + 30
        out.append(("badge", p, r - p.shape[1], t))

    # Shop name and handle, top left, dark or light depending on the backdrop there.
    room = r - l - badge_w
    ink = ink_on(picture[t:b, l:l + room].reshape(-1, 3).mean(axis=0))
    name = fit_mask(shop["name"], int(h * 0.44), room)
    handle = fit_mask(shop["handle"], int(h * 0.27), room, bold=False, min_size=20) if shop["handle"] else None
    hh = handle.shape[0] if handle is not None else 0
    p = _patch(max(name.shape[1], handle.shape[1] if hh else 0), name.shape[0] + hh)
    _stamp(p, name, 0, 0, ink)
    if hh:
        _stamp(p, handle, 0, name.shape[0], ink)
    out.append(("shop", p, l, t + (h - p.shape[0]) // 2))

    # Product name + price on a card, so they read well over any surface.
    l, t, r, b = fmt.footer
    h, gap = b - t, 28
    price = pill(product["price"], h - 32, rgb(shop["accent2"]), int(0.5 * (r - l))) if product["price"] else None
    if product["name"] or price is not None:
        room = r - l - 2 * gap - (price.shape[1] + gap if price is not None else 0)
        label = fit_mask(product["name"], int(h * 0.34), room) if product["name"] else None
        w = gap + (label.shape[1] + gap if label is not None else 0) + (price.shape[1] + 16 if price is not None else 0)
        card = _panel(w, h, 28, LIGHT)
        x = gap if label is not None else 16
        if label is not None:
            _stamp(card, label, x, (h - label.shape[0]) // 2, DARK)
            x += label.shape[1] + gap
        if price is not None:
            blit(card, price, x, 16)
        x = l if tpl["text_align"] == "left" else (l + r - w) // 2
        out.append(("price", card, x, t))
    return out


def blit(canvas, patch, x, y, zoom=1.0, opacity=1.0):
    """Lay a patch on a picture, optionally zoomed around its centre."""
    if zoom <= 0.02 or opacity <= 0:
        return
    if zoom != 1.0:
        h, w = patch.shape[:2]
        nw, nh = max(round(w * zoom), 1), max(round(h * zoom), 1)
        patch = cv2.resize(patch, (nw, nh), interpolation=cv2.INTER_AREA if zoom < 1 else cv2.INTER_LINEAR)
        x, y = round(x + (w - nw) / 2), round(y + (h - nh) / 2)
    h, w = patch.shape[:2]
    a = patch[..., 3:].astype(np.float32) / 255 * opacity
    spot = canvas[y:y + h, x:x + w]
    spot[..., :3] = np.round(patch[..., :3] * a + spot[..., :3] * (1 - a)).astype(np.uint8)


def end_card(shop, W, H):
    """Last screen of the reel: shop name, handle and city on the brand colour."""
    accent = rgb(shop["accent"])
    t = np.linspace(0, 1, H, dtype=np.float32)[:, None, None]
    img = np.broadcast_to(accent * (0.62 - 0.30 * t), (H, W, 3))
    img = np.clip(img, 0, 255).astype(np.uint8).copy()
    ink = ink_on(img[H // 2, W // 2])
    lines = [(shop["name"], 104, True), (shop["handle"], 50, False), (shop["city"], 44, False)]
    masks = [fit_mask(s, size, W - 160, bold) for s, size, bold in lines if s]
    y = (H - sum(m.shape[0] + 16 for m in masks)) // 2 - 40
    for m in masks:
        p = _patch(m.shape[1], m.shape[0])
        _stamp(p, m, 0, 0, ink)
        blit(img, p, (W - m.shape[1]) // 2, y)
        y += m.shape[0] + 16
    return img
