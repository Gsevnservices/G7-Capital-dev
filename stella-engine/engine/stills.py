"""STILLS: Cinematic pictures. The same set, light, fonts and colours as the Cinematic reel.

  post_4x5      headline, the item on its set, price card, shop strip (1080 x 1350)
  status_9x16   the same for WhatsApp Status, all words between rows 250 and 1570 (1080 x 1920)
  cover         carousel cover (1080 x 1350); the slides after it use post_4x5
  closing       the reel's end card as the last carousel slide

Made in Python and not in Remotion: the strict check needs the product's exact pixels, so they are resized once and
laid on top, with nothing over them. Every area is separate, so words can never cover the product.
"""
import re
from dataclasses import dataclass

import cv2
import numpy as np
from PIL import Image

from . import cinema, motion, plate, text
from .cutout import PAD
from .formats import Box
from .scene import rgb
from .text import DARK, LIGHT

W = 1080
ZOOM, PAN = {"wide": 1.07}, -18            # the camera on the reel's first frame: closer for wide items, 1 for the rest
MAX_WIDE = 0.86 * W                        # as in the reel
MAX_UPSCALE = 2
ORDER = "Call or WhatsApp to order"


@dataclass(frozen=True)
class Layout:
    """Rows on the picture. The item stands between `top` and `base`."""
    height: int
    head: tuple            # headline: first and last row it may use
    top: int
    base: int              # lowest place for the item's base
    card: tuple            # price card, or None
    strip: int             # middle of the shop strip


LAYOUTS = {
    "post_4x5": Layout(1350, (48, 296), 322, 1004, (1036, 1214), 1282),
    "status_9x16": Layout(1920, (256, 504), 536, 1190, (1226, 1426), 1500),
    "cover": Layout(1350, (48, 296), 336, 1150, None, 1282),
}


# ---------- small helpers ----------
def _dark(colour, k):
    return rgb(colour) * (1 - k)


def _gold(shop, dark):
    second = rgb(shop["accent2"])
    return second if text.contrast(second, dark) > 4 else LIGHT


def _wide(words, size, style, track=0):
    return text.shape(words, style, track)[1] * size / 1000 + 8


def _lines(words, max_w, max_h, rows, biggest, smallest, style="serif", step=1.18):
    """Largest text that fits: (list of masks, distance between lines). Too long even at the smallest size: ends in '…'."""
    for size in range(biggest, smallest - 1, -2):
        lines = []
        for w in words.split():
            joined = f"{lines[-1]} {w}" if lines else w
            if lines and _wide(joined, size, style) <= max_w:
                lines[-1] = joined
            else:
                lines.append(w)
        if len(lines) <= rows and len(lines) * int(size * step) <= max_h and all(_wide(s, size, style) <= max_w for s in lines):
            return [_trim(text.text_mask(s, size, style)) for s in lines], int(size * step)
    lines = lines[:rows - 1] + [" ".join(lines[rows - 1:])]
    return [_trim(text.fit_mask(s, smallest, max_w, style, smallest)) for s in lines], int(smallest * step)


def _trim(mask):
    """Without the empty columns left and right, so that centred text is really centred."""
    on = np.where(mask.any(axis=0))[0]
    return mask[:, on[0]:on[-1] + 1] if len(on) else mask


def _caps(words, size, max_w):
    """Wide-spaced small capitals."""
    words = words.upper()
    while size > 22 and _wide(words, size, True, 200) > max_w:
        size -= 1
    while len(words) > 1 and _wide(words, size, True, 200) > max_w:
        words = words.rstrip("…")[:-1].rstrip() + "…"
    return _trim(text.text_mask(words, size, True, 200))


class Canvas:
    """A picture that remembers where every piece of text went."""

    def __init__(self, img):
        self.img, self.placed = img, []

    def ink(self, what, mask, x, y, colour):
        x, y = int(round(x)), int(round(y))
        h, w = mask.shape
        a = mask[..., None].astype(np.float32) / 255
        spot = self.img[y:y + h, x:x + w]
        spot[:] = np.round(colour * a + spot * (1 - a)).astype(np.uint8)
        rows = np.where(mask.any(axis=1))[0]
        if len(rows):
            self.placed.append((what, (x, y + int(rows[0]), x + w, y + int(rows[-1]) + 1)))

    def middle(self, what, mask, y, colour, cx=W / 2):
        self.ink(what, mask, cx - mask.shape[1] / 2, y, colour)

    def fill(self, what, area, colour, k=1.0):
        l, t, r, b = (int(round(v)) for v in area)
        spot = self.img[t:b, l:r]
        spot[:] = np.round(np.asarray(colour) * k + spot * (1 - k)).astype(np.uint8)
        if what:
            self.placed.append((what, (l, t, r, b)))

    def frame(self, area, colour):
        l, t, r, b = area
        for part in ((l, t, r, t + 2), (l, b - 2, r, b), (l, t, l + 2, b), (r - 2, t, r, b)):
            self.fill("", part, colour, 0.85)


# ---------- the item and its set ----------
def place(cut, item, lay):
    """Size and place, by the reel's rules inside this picture's own area. Returns (Box, row of the floor in the cut-out, row of
    the floor on the picture)."""
    h, w = cut.alpha.shape
    cw, tall = w - 2 * PAD, item["base_y"] - PAD
    room = lay.base - lay.top
    if item["hook"]:                                                      # hangs from the top of the area, off the floor
        scale = min((room - 40) / tall, MAX_WIDE / cw, item["usable_zoom"], MAX_UPSCALE)
        ground, base = item["hook"]["y"] + room / scale, lay.base
    else:
        scale = min(room / tall, MAX_WIDE / cw, item["usable_zoom"], MAX_UPSCALE)
        ground, base = item["base_y"], int(round(lay.base - 0.36 * (room - tall * scale)))
    return Box(int(round(W / 2 - w / 2 * scale)), int(round(base - ground * scale)), scale), ground, base


def camera_view(scene, base, height, zoom=1.0):
    """The set as the reel's camera sees it on the first frame: near things have moved more. Same light rays and grain.

    base: the row the item stands on. Same arithmetic as the background in motion/src/lib/backdrop.tsx.
    """
    e = plate.EDGE
    y, x = np.mgrid[0:height, 0:W].astype(np.float32)
    qx, qy = x, y
    for _ in range(6):
        g = cv2.remap(scene.travel, qx + e, qy + e, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        qx = 540 + (x - 540 - PAN * g) / (1 + (zoom - 1) * g)
        qy = base + (y - base) / (1 + (zoom - 1) * g)
    img = cv2.remap(scene.picture, qx + e, qy + e, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE).astype(np.float32) / 255
    dx, dy = x - (-260 if scene.light < 0 else W + 260), y + 220
    a, r = np.arctan2(dy, np.abs(dx)), np.hypot(dx, dy) / 2000
    step = lambda lo, hi, v: (lambda t: t * t * (3 - 2 * t))(np.clip((v - lo) / (hi - lo), 0, 1))          # noqa: E731
    beams = np.sin(a * 17) + 0.7 * np.sin(a * 29 + 1.7) + 0.45 * np.sin(a * 53 + 4)
    ray = np.clip(0.5 + 0.27 * beams, 0, 1) ** 2.4 * np.exp(-1.7 * r) * step(0.12, 0.45, a) * (1 - step(1.15, 1.45, a))
    img = 1 - (1 - img) * (1 - rgb(scene.glow) / 255 * (ray * 0.34)[..., None])
    rng = np.random.default_rng(3)
    img += ((rng.random((height, W)) + rng.random((height, W)) - 1) * 0.016)[..., None]
    return (np.clip(img, 0, 1) * 255).round().astype(np.uint8)


def set_for(cut, item, tpl, which="status_9x16"):
    """One set for all pictures of one item. It is made once, for the tallest picture; the others use a part of it."""
    return plate.build(tpl, cut, item, place(cut, item, LAYOUTS[which])[2])


def _stage(cut, item, tpl, lay, scene):
    """The item standing on its set, without words. Returns (picture, Box)."""
    box, ground, base = place(cut, item, lay)
    shift = int(round(scene.facts["surface_y"])) - base                    # so the set's surface is on the item's base row
    view = camera_view(_moved(scene, shift, lay.height), base, lay.height, ZOOM.get(item["shape"], 1.0))
    edge = scene.facts["table_edge_y"]
    behind = 9999 if edge is None else base - item["base_depth"] * box.scale - (edge - shift)
    room = float(np.clip(0.7 * behind / max((item["base_y"] - PAD) * box.scale, 1), 0.05, 0.24))
    under, at = cinema.under_layer(cut, item, scene, tpl["motion"]["cinematic"]["glossy"], room, ground)
    m = np.float32([[at["scale"] * box.scale, 0, box.x + at["x"] * box.scale], [0, at["scale"] * box.scale, box.y + at["y"] * box.scale]])
    a = under[..., 3:].astype(np.float32) / 255                            # colours x strength, so soft edges stay clean
    laid = cv2.warpAffine(np.dstack([under[..., :3] * a, a * 255]).astype(np.float32), m, (W, lay.height), flags=cv2.INTER_AREA if m[0, 0] < 1 else cv2.INTER_LINEAR)
    img = laid[..., :3] + view * (1 - laid[..., 3:] / 255)
    # The product last, resized once from the original photo.
    sharp = np.asarray(motion._sharp(cut, box.scale)).astype(np.float32)
    h, w = sharp.shape[:2]
    spot = img[box.y:box.y + h, box.x:box.x + w]
    k = sharp[..., 3:] / 255
    k[sharp[..., 3] >= 250] = 1
    spot[:] = sharp[..., :3] * k + spot * (1 - k)
    return img.round().clip(0, 255).astype(np.uint8), box


def _moved(scene, shift, height):
    """The part of the set that starts `shift` rows lower, with its spare edge."""
    e = plate.EDGE
    rows = np.clip(np.arange(-e, height + e) + shift + e, 0, scene.picture.shape[0] - 1)
    return plate.Plate(scene.picture[rows], scene.soft, scene.travel[rows], scene.light, scene.top, scene.shade, scene.glow, scene.facts)


# ---------- words, as in the reel ----------
def _headline(c, shop, words, lay, scene):
    t, b = lay.head
    ink = text.ink_on(c.img[t:b, 90:-90].reshape(-1, 3).mean(axis=0))
    label = _caps(shop["name"], 28, 820)
    masks, step = _lines(words, 900, b - t - 46, 2, 98, 40, step=1.12)
    y = t + 46
    halo = np.zeros(c.img.shape[:2], np.float32)                           # a soft glow behind the words, for easy reading
    for i, m in enumerate(masks):
        x = (W - m.shape[1]) // 2
        spot = halo[y + i * step:y + i * step + m.shape[0], x:x + m.shape[1]]
        spot[:] = np.maximum(spot, m / 255)
    halo = cv2.GaussianBlur(halo, (0, 0), 17)[..., None] * 0.45
    c.img[: lay.top - 8] = (c.img * (1 - halo) + (LIGHT if ink is DARK else DARK) * halo)[: lay.top - 8].round().astype(np.uint8)
    c.middle("label", label, t, ink)
    for i, m in enumerate(masks):
        c.middle("headline", m, y + i * step - int(0.12 * step), ink)


def _price_card(c, shop, words, area):
    price, offer, mrp = words["price"], words["offer"], words.get("mrp", "") if words["price"] else ""
    if not (price or offer):
        return
    t, b = area
    dark = _dark(shop["accent"], 0.62)
    gold = _gold(shop, dark)
    big = _lines(price or words["name"] or shop["name"], 470 if mrp else 760, 200, 1, 104, 40)[0][0]
    old = _trim(text.fit_mask(f"MRP {mrp}", 36, 300, False)) if mrp else None
    off = _caps(offer, 30, 700) if offer else None
    row = big.shape[1] + (30 + old.shape[1] if mrp else 0)
    w = max(560, row + 128, (off.shape[1] if offer else 0) + 128)
    l, r = (W - w) // 2, (W + w) // 2
    c.fill("card", (l, t, r, b), dark, 0.78)
    c.frame((l + 10, t + 10, r - 10, b - 10), gold)
    high = lambda m: (lambda n: (int(n[0]), int(n[-1]) + 1))(np.where(m.any(axis=1))[0])                   # noqa: E731
    p0, p1 = high(big)
    gap = 18 if offer else 0
    o0, o1 = high(off) if offer else (0, 0)
    y = t + (b - t - (o1 - o0) - gap - (p1 - p0)) / 2
    if offer:
        c.middle("offer", off, y - o0, gold)
    y += o1 - o0 + gap
    x = (W - row) / 2
    c.ink("price", big, x, y - p0, LIGHT)
    if mrp:
        m0, m1 = high(old)
        grey, x = LIGHT + (dark - LIGHT) * 0.25, x + big.shape[1] + 30
        c.ink("mrp", old, x, y + (p1 - p0) - m1 - 4, grey)
        mid = y + (p1 - p0) - 4 - (m1 - m0) / 2
        c.fill("mrp struck out", (x - 4, mid - 1, x + old.shape[1] + 4, mid + 2), grey)


def _strip(c, shop, middle):
    """Shop · area · phone. On one line if it fits, otherwise on two. The phone is never shortened."""
    dark, second = _dark(shop["accent"], 0.6), rgb(shop["accent2"])
    rest = f"  ·  {shop['area']}  ·  {shop['phone']}"
    size = 42
    width = lambda s: _wide(shop["name"], s, "serif") + _wide(rest, s * 0.76, False)                       # noqa: E731
    while size > 32 and width(size) > 880:
        size -= 1
    one = width(size) <= 880
    h = 84 if one else 118
    t, b = middle - h // 2, middle + h // 2
    c.fill("strip", (60, t, 1020, b), dark, 0.72)
    for y in (t, b - 2):
        c.fill("", (60, y, 1020, y + 2), second, 0.85)
    if one:
        name, more = text.text_mask(shop["name"], size, "serif"), text.text_mask(rest, int(size * 0.76), False)
        x = (W - name.shape[1] - more.shape[1]) / 2
        base = middle + 0.36 * size                                        # both on one line of writing
        c.ink("strip name", name, x, base - 1.05 * size, LIGHT)
        c.ink("strip contact", more, x + name.shape[1], base - 1.05 * int(size * 0.76), LIGHT)
        return
    name = _lines(shop["name"], 860, 60, 1, 40, 26)[0][0]
    phone = f"  ·  {shop['phone']}"
    area = shop["area"]
    while len(area) > 1 and _wide(area + phone, 28, False) > 860:
        area = area.rstrip("…")[:-1].rstrip() + "…"
    c.middle("strip name", name, middle - 56 + (54 - name.shape[0]) // 2, LIGHT)
    c.middle("strip contact", _trim(text.text_mask(area + phone, 28, False)), middle + 10, LIGHT)


def compose(which, tpl, shop, cut, item, scene, headline, words):
    """One finished picture. Returns (picture, product place, list of (what, area) for the tests)."""
    lay = LAYOUTS[which]
    img, box = _stage(cut, item, tpl, lay, scene)
    c = Canvas(img)
    _headline(c, shop, headline, lay, scene)
    if lay.card:
        _price_card(c, shop, words, lay.card)
    _strip(c, shop, lay.strip)
    return c.img, box, c.placed


# ---------- the closing slide ----------
HANDSET = ("M6.62 10.79c1.44 2.83 3.76 5.14 6.59 6.59l2.2-2.2c.27-.27.67-.36 1.02-.24 1.12.37 2.33.57 3.57.57.55 0 1 .45 1 1V20c0 .55-.45 1-1 1"
           "-9.39 0-17-7.61-17-17 0-.55.45-1 1-1h3.5c.55 0 1 .45 1 1 0 1.25.2 2.45.57 3.57.11.35.03.74-.25 1.02l-2.2 2.2z")


def _handset():
    """The reel's phone icon as points on a 24 x 24 grid."""
    pts, at = [], np.zeros(2)
    for kind, body in re.findall(r"([a-zA-Z])([^a-zA-Z]*)", HANDSET):
        n = [float(v) for v in re.findall(r"-?(?:\d+\.?\d*|\.\d+)", body)]
        if kind == "M":
            at = np.array(n)
        elif kind == "V":
            at = np.array([at[0], n[0]])
        elif kind == "h":
            at = at + [n[0], 0]
        elif kind == "l":
            at = at + n
        elif kind == "c":
            for i in range(0, len(n), 6):
                a, b, d = (at + n[i + j:i + j + 2] for j in (0, 2, 4))
                for t in np.linspace(0.1, 1, 10):
                    pts.append((1 - t) ** 3 * at + 3 * t * (1 - t) ** 2 * a + 3 * t * t * (1 - t) * b + t ** 3 * d)
                at = d
        pts.append(at)
    return np.array(pts)


def _icon(c, kind, size, x, y, colour):
    ss = 8
    m = np.zeros((size * ss, size * ss), np.uint8)
    put = lambda pts: np.round(np.asarray(pts) * size * ss / 24).astype(np.int32)                          # noqa: E731
    if kind == "phone":
        cv2.fillPoly(m, [put(_handset())], 255)
        c.ink("icon phone", cv2.resize(m, (size, size), interpolation=cv2.INTER_AREA), x, y, colour)
        return
    cv2.circle(m, tuple(int(v) for v in put((12, 11.9))), int(10.3 * size * ss / 24), 255, -1)             # speech bubble
    cv2.fillPoly(m, [put([(3.1, 17.1), (1.7, 22.3), (7.0, 20.9)])], 255)
    c.ink("icon whatsapp", cv2.resize(m, (size, size), interpolation=cv2.INTER_AREA), x, y, rgb("#25D366"))
    m[:] = 0
    cv2.fillPoly(m, [put(_handset() * 0.54 + 5.6)], 255)
    c.ink("icon whatsapp", cv2.resize(m, (size, size), interpolation=cv2.INTER_AREA), x, y, np.float32([255, 255, 255]))


def closing(shop, scene, H=1350):
    """Logo or initials, shop, area, address, phone, WhatsApp and how to order. Returns (picture, placed)."""
    dark = _dark(shop["accent"], 0.7)
    gold = _gold(shop, dark)
    soft = scene.soft[(scene.soft.shape[0] - H) // 2:][:H].astype(np.float32)
    k = np.linspace(0.74, 0.90, H, dtype=np.float32)[:, None, None]
    c = Canvas((dark * k + soft * (1 - k)).round().astype(np.uint8))

    parts = []                                                             # (height, how to draw it at row y)
    if shop.get("logo"):
        with Image.open(shop["logo"]) as im:
            im = im.convert("RGBA")
            im.thumbnail((420, 200), Image.Resampling.LANCZOS)
            logo = np.asarray(im).astype(np.float32)

        def draw_logo(y):
            h, w = logo.shape[:2]
            x, a = (W - w) // 2, logo[..., 3:] / 255
            c.img[y:y + h, x:x + w] = (logo[..., :3] * a + c.img[y:y + h, x:x + w] * (1 - a)).round().astype(np.uint8)
            c.placed.append(("logo", (x, y, x + w, y + h)))
        parts.append((logo.shape[0] + 24, draw_logo))
    else:
        def monogram(y):
            m = np.zeros((190 * 4, 190 * 4), np.uint8)
            cv2.circle(m, (380, 380), 372, 255, 8, cv2.LINE_AA)
            cv2.circle(m, (380, 380), 338, 150, 6, cv2.LINE_AA)
            c.middle("ring", cv2.resize(m, (190, 190), interpolation=cv2.INTER_AREA), y, gold)
            letters = _lines(cinema.initials(shop["name"]), 124, 130, 1, 82, 40)[0][0]
            on = np.where(letters.any(axis=1))[0]
            c.middle("monogram", letters, y + 95 - (on[0] + on[-1]) / 2, gold)
        parts.append((190 + 22, monogram))

    def add(what, masks, step, colour, after=0):
        for i, m in enumerate(masks):
            parts.append((step + (after if i == len(masks) - 1 else 0), lambda y, m=m: c.middle(what, m, y + (step - m.shape[0]) / 2, colour)))
    add("name", *_lines(shop["name"], 860, 250, 2, 104, 44), LIGHT, 14)
    parts.append((34, lambda y: c.fill("", (W / 2 - 130, y, W / 2 + 130, y + 2), gold)))
    area = f"{shop['area']}, {shop['city']}" if shop["city"] and shop["city"] != shop["area"] else shop["area"]
    add("area", *_lines(area, 860, 60, 1, 44, 26, True, 1.36), LIGHT, 4)
    add("address", *_lines(shop["address"], 820, 150, 3, 36, 26, False, 1.36), LIGHT + (dark - LIGHT) * 0.14, 26)

    def contact(kind, number):
        def draw(y):
            m, s = _lines(number, 700, 90, 1, 54, 34, True)[0][0], 46 if kind == "phone" else 54
            x = (W - s - 22 - m.shape[1]) // 2
            _icon(c, kind, s, x, y + (72 - s) // 2, gold)
            c.ink(kind, m, x + s + 22, y + 36 - m.shape[0] * 0.49, LIGHT)
        return draw
    parts += [(76, contact("phone", shop["phone"])), (76 + 34, contact("whatsapp", shop["whatsapp"]))]

    def order(y):
        m = _trim(text.text_mask(ORDER, 38, True))
        c.frame(((W - m.shape[1]) // 2 - 44, y, (W + m.shape[1]) // 2 + 44, y + 84), gold)
        c.middle("order", m, y + 42 - m.shape[0] * 0.49, gold)
    parts.append((84, order))
    y = (H - sum(h for h, _ in parts)) // 2
    for h, draw in parts:
        draw(int(y))
        y += h
    return c.img, c.placed
