"""CINEMATIC: everything the one premium template needs besides the product and the words.

  under layer   contact shadow, cast shadow, faint reflection and a rim of light. It is drawn BEHIND the
                product, and the rim starts 2 pixels outside the outline, so the product is never touched.
  smooth edge   softens the cut-out's edge by one pixel for close-ups, outside the product only.
"""
import re

import cv2
import numpy as np
from PIL import Image

from . import plate
from .cutout import PAD

TALL = 760                                  # the under layer is drawn for a product this tall, then resized with it


# ---------- the layer under the product ----------
def under_layer(cut, item, scene, glossy, room=0.2, ground=None):
    """Returns (RGBA picture, place): where the picture sits, in the product's own pixels.

    room: how far back the shadow may lie, as a share of the product's height, so it stays on the table.
    ground: for a garment on a hanger, the row of the cut-out that lies on the floor, below the garment.
    """
    h, w = cut.alpha.shape
    q = TALL / (h - 2 * PAD)
    pw, ph = round(w * q), round(h * q)
    hook = item.get("hook") if ground else None
    side, top, below = TALL, 120, 330 + (int((ground - item["base_y"]) * q) if hook else 0)
    size = (pw + 2 * side, top + ph + below)
    put = np.float32([[q, 0, side], [0, q, top]])
    shape = cv2.warpAffine(cut.alpha, put, size, flags=cv2.INTER_AREA).astype(np.float32) / 255
    base = top + item["base_y"] * q
    yy, xx = np.mgrid[0:size[1], 0:size[0]].astype(np.float32)
    ink, glow = plate.rgb(scene.shade), plate.rgb(scene.glow)
    colour, solid = np.zeros((*shape.shape, 3), np.float32), np.zeros_like(shape)        # colour x strength, strength

    def over(c, a):
        nonlocal colour, solid
        colour = np.asarray(c, np.float32) * a[..., None] + colour * (1 - a[..., None])
        solid = a + solid * (1 - a)

    away = -scene.light                                   # shadows fall away from the light
    lying = item["shape"] == "flat" and item["view"] == "top-down"
    if item["hangs"] or lying:                            # shadow falls on what is right behind it
        for shift, blur, k in ((0.014, 0.010, 0.38), (0.05, 0.035, 0.42)) if item["hangs"] else ((0.010, 0.006, 0.55), (0.030, 0.022, 0.45)):
            m = np.float32([[1, 0, away * shift * TALL], [0, 1, shift * TALL]])
            over(ink, cv2.GaussianBlur(cv2.warpAffine(shape, m, size), (0, 0), blur * TALL) * k)
    if hook:                                              # the peg it hangs from, and a soft shadow on the floor
        px, py, r = side + hook["x"] * q, top + (hook["y"] + 2.6 * hook["r"]) * q, max(hook["r"] * q, 4)
        peg = lambda dx, dy, size, blur: cv2.GaussianBlur(((xx - px - dx) ** 2 + (yy - py - dy) ** 2 < size ** 2).astype(np.float32), (0, 0), blur)   # noqa: E731
        over(ink, peg(away * r, r, 1.1 * r, 0.6 * r) * 0.5)
        over(plate.rgb("#8C8478"), peg(0, 0, r, 0.7))
        over(glow, peg(-away * 0.35 * r, -0.35 * r, 0.35 * r, 0.25 * r) * 0.6)
        l, r = item["body_x"]
        gx, gw, floor = side + (l + r) / 2 * q + away * 0.05 * (r - l) * q, (r - l) * q, top + ground * q
        for wide, tall, blur, k in ((0.50, 0.060, 0.060, 0.34), (0.36, 0.030, 0.030, 0.30)):
            e = ((xx - gx) / (wide * gw)) ** 2 + ((yy - floor) / (tall * gw)) ** 2 < 1
            over(ink, cv2.GaussianBlur(e.astype(np.float32), (0, 0), blur * gw) * k)
    if not lying and not hook:
        # The part on the ground is an oval: `deep` is half its height, as seen from this camera angle.
        l, r = item["base_x"]
        gx, gw, deep = side + (l + r) / 2 * q, max((r - l) * q, 40), item["base_depth"] * q
        middle = base - deep
        if glossy and item["view"] != "top-down" and not item["hangs"]:
            # Flipped, faded, blurred copy. It is folded along the real curve of the base, so it always touches.
            fold = (middle + deep * np.sqrt(np.clip(1 - ((xx - gx) / (gw / 2)) ** 2, 0, 1))).astype(np.float32)
            pix = cv2.warpAffine(cut.rgb, put, size, flags=cv2.INTER_AREA, borderMode=cv2.BORDER_REPLICATE)
            pix = cv2.GaussianBlur(cv2.remap(pix, xx, 2 * fold - yy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE), (0, 0), 7)
            mirror = cv2.GaussianBlur(cv2.remap(shape, xx, 2 * fold - yy, cv2.INTER_LINEAR), (0, 0), 5)
            over(pix.astype(np.float32), mirror * 0.24 * np.exp(-np.clip(yy - fold, 0, None) / (0.17 * TALL)) * (yy >= fold - 2))
        if not item["hangs"]:
            # Cast shadow: the outline laid down on the table. It gets softer and lighter with distance.
            lean = np.float32([[1, -away * 0.55, away * 0.55 * middle], [0, room, middle * (1 - room)]])
            laid = cv2.warpAffine(shape, lean, size)
            reach = np.clip((middle - yy) / (room * TALL), 0, 1)
            soft = [cv2.GaussianBlur(laid, (0, 0), s) for s in (6, 16, 32)]
            cast = soft[0] * np.clip(1 - 2 * reach, 0, 1) + soft[1] * (1 - np.abs(2 * reach - 1)) + soft[2] * np.clip(2 * reach - 1, 0, 1)
            over(ink, cast * (0.56 - 0.28 * reach))
        # Contact shadow: a soft pool, then a thin dark line, both following the base's own curve.
        lighter = 0.55 if item["hangs"] else 1                # clothes only brush the floor
        for wide, tall, blur, k in ((0.62, 0.075, 0.035, 0.42), (0.53, 0.028, 0.010, 0.60), (0.495, 0.010, 0.004, 0.75)):
            e = ((xx - gx - away * 0.03 * gw) / (wide * gw)) ** 2 + ((yy - middle) / (deep + max(tall * gw, 4))) ** 2 < 1
            over(ink, cv2.GaussianBlur(e.astype(np.float32), (0, 0), max(blur * gw, 1.5)) * k * lighter)

    # Light wrap: a thin glow just outside the outline, on the side the light comes from.
    halo = cv2.GaussianBlur(shape, (0, 0), 9)
    facing = np.clip(-cv2.Sobel(halo, cv2.CV_32F, 1, 0) * scene.light - 0.35 * cv2.Sobel(halo, cv2.CV_32F, 0, 1) * -1, 0, None)
    outside = 1 - cv2.dilate((shape > 0).astype(np.float32), np.ones((5, 5)))
    over(glow, np.clip(facing / max(float(facing.max()), 1e-6), 0, 1) * outside * 0.30 * (yy < base - 6))

    pic = np.dstack([colour / np.maximum(solid, 1e-4)[..., None], solid * 255]).round().clip(0, 255).astype(np.uint8)
    return pic, {"x": -side / q, "y": -top / q, "scale": 1 / q, "w": size[0], "h": size[1]}


# ---------- the edge at close-up size ----------
def smooth_edge(pic):
    """Softens a jagged cut-out edge by 1 pixel, OUTSIDE the product only. Product pixels stay as they are.

    The soft pixel takes its colour from the product next to it, so none of the old background shows.
    """
    px = np.array(pic)
    a = px[..., 3]
    solid = (a >= 250).astype(np.float32)
    ring = cv2.GaussianBlur(cv2.dilate((a >= 128).astype(np.float32), np.ones((3, 3))), (0, 0), 0.8) * 255
    ring *= cv2.dilate((a >= 128).astype(np.uint8), np.ones((3, 3)))        # never more than 1 pixel further out
    weight = np.maximum(cv2.GaussianBlur(solid, (0, 0), 2.0), 1e-4)
    near = cv2.GaussianBlur(px[..., :3].astype(np.float32) * solid[..., None], (0, 0), 2.0) / weight[..., None]
    outside = (a < 250) & (weight > 0.01)
    px[..., :3][outside] = near[outside].round().clip(0, 255)
    px[..., 3] = np.where(a >= 250, a, np.maximum(a, ring)).round().astype(np.uint8)
    return Image.fromarray(px)


# ---------- job files ----------
def initials(name):
    """'Sharma Crockery' -> 'SC'. A Hindi letter keeps its vowel sign."""
    words = [w for w in re.split(r"[\s\-&.]+", name) if w]
    first = [re.match(r"[\u0900-\u097F][\u093C\u093E-\u094D\u0900-\u0903]*|.", w)[0] for w in words[:2]]
    return "".join(first).upper()


def extras(cut, item, spots, place, shop, tpl, scene):
    """For motion.write_job: writes the extra pictures and returns the extra job facts.

    item, spots: from item.analyse and item.close_ups. place: from motion.rest_place.
    """
    def write(folder, slug):
        save = lambda img, name, **kw: (Image.fromarray(img).save(folder / name, **kw), f"jobs/{slug}/{name}")[1]   # noqa: E731
        look = tpl["motion"]["cinematic"]
        edge_y = scene.facts["table_edge_y"]                 # the shadow must stay on the table
        behind = 9999 if edge_y is None else place["baseY"] - item["base_depth"] * place["scale"] - edge_y
        room = float(np.clip(0.7 * behind / (place["height"] or 1), 0.05, 0.24))
        pic, where = under_layer(cut, item, scene, look["glossy"], room, place["ground"])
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
                          "travel": save(travel, "travel.png"), "edge": plate.EDGE, "baseY": place["baseY"], "surfaceY": scene.facts["surface_y"], "tableEdgeY": edge_y, "light": scene.light,
                          "top": scene.top, "shade": scene.shade, "glow": scene.glow,
                          "under": {"src": save(pic, "under.png"), **where}},
                "closeUps": spots, "item": item, "logo": logo, "initials": initials(shop["name"]),
                "headline": look[shop["language"]]}
    return write

