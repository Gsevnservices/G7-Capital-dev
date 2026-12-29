"""CINEMATIC: everything the one premium template needs besides the product and the words.

  under layer   contact shadow, cast shadow, faint reflection and a rim of light. It is drawn BEHIND the
                product, and the rim starts 2 pixels outside the outline, so the product is never touched.
  close-ups     picks the two most detailed parts of the product's own surface, and how far to zoom in.
"""
import json
import re

import cv2
import numpy as np
from PIL import Image

from . import plate
from .cutout import PAD

WINDOW = (0, 0, 1080, 1230)                 # the part of the screen that shows a close-up: left, top, right, bottom
MAX_ZOOM = 2.0                              # never enlarge the photo more than this
SHARE = 0.45                                # a close-up shows about this much of the product's width, if the photo allows
TALL = 760                                  # the under layer is drawn for a product this tall, then resized with it
LUMA = np.float32([0.2126, 0.7152, 0.0722])


# ---------- the layer under the product ----------
def under_layer(cut, scene, glossy, hang, shadow_room=0.2):
    """Returns (RGBA picture, place): where the picture sits, in the product's own pixels."""
    h, w = cut.alpha.shape
    q = TALL / (h - 2 * PAD)
    pw, ph = round(w * q), round(h * q)
    side, top, below = TALL, 120, 330
    size = (pw + 2 * side, top + ph + below)
    put = np.float32([[q, 0, side], [0, q, top]])
    shape = cv2.warpAffine(cut.alpha, put, size, flags=cv2.INTER_AREA).astype(np.float32) / 255
    base = top + (h - PAD) * q
    yy, xx = np.mgrid[0:size[1], 0:size[0]].astype(np.float32)
    ink, glow = plate.rgb(scene.shade), plate.rgb(scene.glow)
    colour, solid = np.zeros((*shape.shape, 3), np.float32), np.zeros_like(shape)        # colour x strength, strength

    def over(c, a):
        nonlocal colour, solid
        colour = np.asarray(c, np.float32) * a[..., None] + colour * (1 - a[..., None])
        solid = a + solid * (1 - a)

    away = -scene.light                                   # shadows fall away from the light
    if hang:                                              # on a wall: the shadow falls behind, away from the light
        for shift, blur, k in ((0.014, 0.010, 0.38), (0.05, 0.035, 0.42)):
            m = np.float32([[1, 0, away * shift * TALL], [0, 1, shift * TALL]])
            over(ink, cv2.GaussianBlur(cv2.warpAffine(shape, m, size), (0, 0), blur * TALL) * k)
    else:
        l, r = cut.base_span()
        gx, gw = side + (l + r) / 2 * q, max((r - l) * q, 40)
        if glossy:                                        # flipped, faded, blurred copy below the base
            flip = np.float32([[1, 0, 0], [0, -1, 2 * base]])
            pix = cv2.warpAffine(cut.rgb, put, size, flags=cv2.INTER_AREA, borderMode=cv2.BORDER_REPLICATE)
            pix = cv2.GaussianBlur(cv2.warpAffine(pix, flip, size, borderMode=cv2.BORDER_REPLICATE), (0, 0), 7)
            mirror = cv2.GaussianBlur(cv2.warpAffine(shape, flip, size), (0, 0), 5)
            over(pix.astype(np.float32), mirror * 0.24 * np.exp(-np.clip(yy - base, 0, None) / (0.17 * TALL)) * (yy >= base - 2))
        # Cast shadow: the outline laid down on the table. It gets softer and lighter with distance.
        lean = np.float32([[1, -away * 0.55, away * 0.55 * base], [0, shadow_room, base * (1 - shadow_room)]])
        laid = cv2.warpAffine(shape, lean, size)
        reach = np.clip((base - yy) / (shadow_room * TALL), 0, 1)
        soft = [cv2.GaussianBlur(laid, (0, 0), s) for s in (6, 16, 32)]
        cast = soft[0] * np.clip(1 - 2 * reach, 0, 1) + soft[1] * (1 - np.abs(2 * reach - 1)) + soft[2] * np.clip(2 * reach - 1, 0, 1)
        over(ink, cast * (0.56 - 0.28 * reach))
        # Contact shadow: a soft pool, then a thin dark line where the base touches.
        for wide, tall, blur, k in ((0.62, 0.075, 0.035, 0.42), (0.53, 0.028, 0.010, 0.60), (0.495, 0.010, 0.004, 0.75)):
            e = ((xx - gx - away * 0.03 * gw) / (wide * gw)) ** 2 + ((yy - base) / max(tall * gw, 4)) ** 2 < 1
            over(ink, cv2.GaussianBlur(e.astype(np.float32), (0, 0), max(blur * gw, 1.5)) * k)

    # Light wrap: a thin glow just outside the outline, on the side the light comes from.
    halo = cv2.GaussianBlur(shape, (0, 0), 9)
    facing = np.clip(-cv2.Sobel(halo, cv2.CV_32F, 1, 0) * scene.light - 0.35 * cv2.Sobel(halo, cv2.CV_32F, 0, 1) * -1, 0, None)
    outside = 1 - cv2.dilate((shape > 0).astype(np.float32), np.ones((5, 5)))
    over(glow, np.clip(facing / max(float(facing.max()), 1e-6), 0, 1) * outside * 0.30 * (yy < base - 6))

    pic = np.dstack([colour / np.maximum(solid, 1e-4)[..., None], solid * 255]).round().clip(0, 255).astype(np.uint8)
    return pic, {"x": -side / q, "y": -top / q, "scale": 1 / q, "w": size[0], "h": size[1]}


# ---------- close-ups ----------
def safe_zoom(cut):
    """How far this photo can be enlarged and still look sharp: 1.0 to 2.0. Measured on the product's own edges."""
    grey = cut.rgb.astype(np.float32) @ LUMA
    calm = cv2.GaussianBlur(grey, (0, 0), 1.0)
    steep = np.hypot(cv2.Sobel(calm, cv2.CV_32F, 1, 0, scale=1 / 8), cv2.Sobel(calm, cv2.CV_32F, 0, 1, scale=1 / 8))
    box = np.ones((21, 21), np.uint8)
    jump = cv2.dilate(calm, box) - cv2.erode(calm, box)
    inside = cv2.erode(cut.alpha, np.ones((31, 31), np.uint8)) >= 250
    if inside.sum() < 1000:
        return 1.5
    best = inside & (steep >= np.percentile(steep[inside], 99))
    if np.median(jump[best]) < 18:                        # no clear lines to judge by, so be careful
        return 1.5
    width = np.median(jump[best] / (np.maximum(steep[best], 1e-3) * np.sqrt(2 * np.pi)))
    blur = np.sqrt(max(width ** 2 - 1.0, 0.01))           # take away the smoothing added above
    return float(np.clip(round(2.6 / blur, 2), 1.0, MAX_ZOOM))


def close_ups(cut):
    """The two most detailed areas, with little or no overlap. Returns [{x, y, zoom}]; x, y = centre in the cut-out."""
    h, w = cut.alpha.shape
    limit = safe_zoom(cut)
    wish = (WINDOW[2] - WINDOW[0]) / (SHARE * (w - 2 * PAD))
    zoom = round(min(wish, limit), 3)
    rw, rh = (WINDOW[2] - WINDOW[0]) / zoom, (WINDOW[3] - WINDOW[1]) / zoom
    grey = cv2.GaussianBlur(cut.rgb.astype(np.float32) @ LUMA, (0, 0), 1.2)
    solid = (cut.alpha >= 250).astype(np.float32)
    # Local contrast: how much brightness varies within small neighbourhoods, product pixels only.
    k = 2 * int(max(min(rw, rh) / 40, 4)) + 1
    n = np.maximum(cv2.blur(solid, (k, k)), 1e-3)
    mean = cv2.blur(grey * solid, (k, k)) / n
    detail = np.sqrt(np.clip(cv2.blur(grey * grey * solid, (k, k)) / n - mean ** 2, 0, None)) * cv2.erode(solid, np.ones((k, k)))

    size = (min(int(rw), w), min(int(rh), h))
    total = lambda m: cv2.boxFilter(m, cv2.CV_32F, size, normalize=False, borderType=cv2.BORDER_CONSTANT)     # noqa: E731
    filled = total(solid) / (rw * rh)
    score = total(detail) / (rw * rh) * np.clip(filled / max(0.92 * float(filled.max()), 1e-3), 0, 1) ** 2
    ok = lambda size_, full: (min(0.32 * size_, full / 2), max(full - 0.32 * size_, full / 2))                # noqa: E731
    (x0, x1), (y0, y1) = ok(rw, w), ok(rh, h)             # may pass the outline a little, so small products still get two different shots
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    allowed = (xx >= int(x0)) & (xx <= np.ceil(x1)) & (yy >= int(y0)) & (yy <= np.ceil(y1))
    out, room = [], allowed.astype(np.float32)
    for _ in range(2):
        y, x = np.unravel_index(int(np.argmax(np.where(allowed, score * room + 1e-6 * room, -1))), score.shape)
        out.append({"x": float(x), "y": float(y), "zoom": zoom})
        shared = np.clip(1 - np.abs(xx - x) / rw, 0, 1) * np.clip(1 - np.abs(yy - y) / rh, 0, 1)
        room *= (1 - shared) ** 2
    return out, {"zoom": zoom, "zoom_limit_from_sharpness": limit}


# ---------- job files ----------
def initials(name):
    """'Sharma Crockery' -> 'SC'. A Hindi letter keeps its vowel sign."""
    words = [w for w in re.split(r"[\s\-&.]+", name) if w]
    first = [re.match(r"[\u0900-\u097F][\u093C\u093E-\u094D\u0900-\u0903]*|.", w)[0] for w in words[:2]]
    return "".join(first).upper()


def extras(cut, look_at, shop, tpl, scene):
    """For motion.write_job: writes the extra pictures and returns the extra job facts.

    look_at: the cut-out used to choose the close-ups. Tests pass the untouched one.
    """
    def write(folder, slug):
        save = lambda img, name, **kw: (Image.fromarray(img).save(folder / name, **kw), f"jobs/{slug}/{name}")[1]   # noqa: E731
        look = tpl["motion"]["cinematic"]
        # The table's far edge on the screen decides how far back the shadow may lie.
        edge_y = plate.BASE_Y - 0.30 * (1 - scene.facts["table_edge"]) * scene.facts["screen_px"]
        room = float(np.clip(0.7 * (plate.BASE_Y - edge_y) / 880, 0.06, 0.24))
        pic, place = under_layer(cut, scene, look["glossy"], tpl["surface"] == "wall", room)
        spots, facts = close_ups(look_at)
        t = np.clip(scene.travel / 2 * 65535, 0, 65535).astype(np.uint16)[::2, ::2]
        travel = np.dstack([(t >> 8).astype(np.uint8), (t & 255).astype(np.uint8), np.zeros(t.shape, np.uint8)])
        logo = ""
        if shop.get("logo"):
            with Image.open(shop["logo"]) as im:
                im = im.convert("RGBA")
                im.thumbnail((720, 360), Image.Resampling.LANCZOS)
                im.save(folder / "logo.png")
                logo = f"jobs/{slug}/logo.png"
        return {"scene": {"src": save(scene.picture, "scene.jpg", quality=95, subsampling=0), "soft": save(scene.soft, "scene_soft.jpg", quality=92),
                          "travel": save(travel, "travel.png"), "edge": plate.EDGE, "baseY": plate.BASE_Y, "light": scene.light,
                          "top": scene.top, "shade": scene.shade, "glow": scene.glow,
                          "under": {"src": save(pic, "under.png"), **place}},
                "closeUps": spots, "closeUpFacts": facts, "logo": logo, "initials": initials(shop["name"]),
                "headline": look[shop["language"]]}
    return write


def describe(job_file):
    """What was chosen, for verify.json."""
    return json.loads(job_file.read_text(encoding="utf-8"))["closeUpFacts"]
