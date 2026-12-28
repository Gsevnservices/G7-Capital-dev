"""SCENE: build the background, surface and shadows, then lay the real product on top.

Two layers sit behind the product so the reel can move them separately:
  far  = the wall / backdrop
  near = the surface and the product's shadow (moves with the product)
"""
import cv2
import numpy as np
from PIL import Image

from .cutout import PAD

MARGIN = 60            # extra backdrop on every side, so it can drift in the reel


def rgb(hexcode):
    """'#C9A84C' -> three numbers."""
    return np.array([int(hexcode[i:i + 2], 16) for i in (1, 3, 5)], np.float32)


def backdrop(tpl, W, H):
    """Soft top-to-bottom colour, a glow behind the product, blurred lights, fine grain."""
    w, h = W + 2 * MARGIN, H + 2 * MARGIN
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    t = (yy / h)[..., None]
    img = rgb(tpl["bg_top"]) * (1 - t) + rgb(tpl["bg_bottom"]) * t
    d2 = ((xx - w / 2) / (0.55 * w)) ** 2 + ((yy - 0.45 * h) / (0.42 * h)) ** 2
    img += (rgb(tpl["glow"]) - img) * (np.exp(-1.6 * d2) * tpl["glow_strength"])[..., None]

    # A few out-of-focus light circles. Fixed seed: the same shop always gets the same look.
    rng = np.random.default_rng(7)
    lights = np.zeros((h, w), np.float32)
    for _ in range(tpl["lights"]):
        c = (int(rng.uniform(0, w)), int(rng.uniform(0.05, 0.6) * h))
        one = np.zeros_like(lights)
        cv2.circle(one, c, int(rng.uniform(0.03, 0.10) * w), float(rng.uniform(0.10, 0.28)), -1)
        lights = np.maximum(lights, one)
    lights = cv2.GaussianBlur(lights, (0, 0), 9)[..., None]
    img += (rgb(tpl["glow"]) - img) * lights

    img += rng.normal(0, 1.2, (h, w, 1)).astype(np.float32)     # hides stripes in smooth colour
    return np.clip(img, 0, 255).astype(np.uint8)


def _over(layer, colour, a):
    """Paint a colour on a see-through layer (colour already multiplied by its strength)."""
    a = a[..., None]
    layer[..., :3] = colour * a + layer[..., :3] * (1 - a)
    layer[..., 3:] = a + layer[..., 3:] * (1 - a)


def _alpha_on_canvas(cut, box, W, H):
    """The product's outline at its final position, used only to draw shadows."""
    m = np.array([[box.scale, 0, box.x], [0, box.scale, box.y]], np.float32)
    return cv2.warpAffine(cut.alpha, m, (W, H), flags=cv2.INTER_AREA).astype(np.float32) / 255


def ground(cut, box):
    """The point where the product touches the surface, and how wide its base is."""
    l, r = cut.base_span()
    return box.x + (l + r) / 2 * box.scale, box.y + (cut.alpha.shape[0] - PAD) * box.scale, (r - l) * box.scale


def surface(tpl, cut, box, W, H):
    """Surface + shadows as a see-through layer, sized for this product."""
    layer = np.zeros((H, W, 4), np.float32)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    gx, gy, gw = ground(cut, box)
    style, strength = tpl["surface"], tpl["shadow_strength"]
    top, side = rgb(tpl["surface_top"]), rgb(tpl["surface_side"])
    shape = _alpha_on_canvas(cut, box, W, H)
    size = cut.content[1] * box.scale

    if style == "table":                      # a wide table top, lighter near the back
        horizon = gy - 0.075 * H
        t = np.clip((yy - horizon) / max(H - horizon, 1), 0, 1)[..., None]
        _over(layer, top * (1 - t) + side * t, np.clip((yy - horizon) / 5, 0, 1))
    elif style == "plinth":                   # a round stand
        rx = min(max(0.5 * cut.content[0] * box.scale, 0.75 * gw) + 50, 0.47 * W)
        ry = 0.13 * rx
        cy = gy - 0.25 * ry
        edge = np.clip((rx - np.abs(xx - gx)) / 1.5, 0, 1)
        body = edge * (yy > cy + ry * np.sqrt(np.clip(1 - ((xx - gx) / rx) ** 2, 0, 1)) - 1)
        shade = (0.88 + 0.16 * np.cos((xx - gx + 0.35 * rx) / rx * 1.4))[..., None]
        _over(layer, np.clip(side * shade, 0, 255), body.astype(np.float32))
        r = np.sqrt(((xx - gx) / rx) ** 2 + ((yy - cy) / ry) ** 2)
        _over(layer, top, np.clip((1 - r) * ry / 1.5, 0, 1))

    ink = rgb(tpl["shadow"])
    if style == "wall":                       # hangs on a wall: shadow falls behind and below
        for shift, blur, k in ((0.012, 0.012, 0.45), (0.035, 0.04, 0.55)):
            m = np.array([[1, 0, shift * size], [0, 1, shift * size]], np.float32)
            s = cv2.GaussianBlur(cv2.warpAffine(shape, m, (W, H)), (0, 0), max(blur * size, 1))
            _over(layer, ink, s * strength * k)
    else:                                     # stands: soft shadow around + dark line at the base
        m = np.array([[1, 0, 0.02 * size], [0, 1, 0.015 * size]], np.float32)
        soft = cv2.GaussianBlur(cv2.warpAffine(shape, m, (W, H)), (0, 0), max(0.035 * size, 1))
        _over(layer, ink, soft * strength * 0.45)
        for wide, tall, blur, k in ((0.62, 0.050, 0.020, 0.6), (0.51, 0.016, 0.006, 0.9)):
            e = (((xx - gx) / (wide * gw)) ** 2 + ((yy - gy) / (max(tall * gw, 4))) ** 2 < 1)
            e = cv2.GaussianBlur(e.astype(np.float32), (0, 0), max(blur * gw, 1.5))
            _over(layer, ink, e * strength * k)
    layer[..., 3] *= 255
    return np.clip(layer, 0, 255).astype(np.uint8)


def merge(far, near):
    """Put the near layer over the far layer."""
    keep = cv2.cvtColor(255 - near[..., 3], cv2.COLOR_GRAY2RGB)
    return cv2.add(cv2.multiply(far, keep, scale=1 / 255), near[..., :3])


def place_product(canvas, cut, box):
    """Paste the ORIGINAL product pixels. Resized once, evenly, and nothing else."""
    H, W = canvas.shape[:2]
    h, w = cut.alpha.shape
    s = box.scale
    # Whole output pixels fully inside the box, and the exact part of the source they show.
    X0, Y0 = max(int(np.ceil(box.x)), 0), max(int(np.ceil(box.y)), 0)
    X1, Y1 = min(int(box.x + w * s), W), min(int(box.y + h * s), H)
    src = ((X0 - box.x) / s, (Y0 - box.y) / s, min((X1 - box.x) / s, w), min((Y1 - box.y) / s, h))
    size = (X1 - X0, Y1 - Y0)
    pix = np.asarray(Image.fromarray(cut.rgb).resize(size, Image.Resampling.LANCZOS, box=src))
    a = np.asarray(Image.fromarray(cut.alpha).resize(size, Image.Resampling.LANCZOS, box=src))
    a3 = cv2.cvtColor(a, cv2.COLOR_GRAY2RGB)
    spot = canvas[Y0:Y1, X0:X1]
    canvas[Y0:Y1, X0:X1] = cv2.add(cv2.multiply(pix, a3, scale=1 / 255),
                                   cv2.multiply(spot, 255 - a3, scale=1 / 255))


def still(tpl, cut, box, W, H):
    """A finished picture without text."""
    far = backdrop(tpl, W, H)[MARGIN:-MARGIN, MARGIN:-MARGIN]
    canvas = merge(far, surface(tpl, cut, box, W, H))
    place_product(canvas, cut, box)
    return canvas
