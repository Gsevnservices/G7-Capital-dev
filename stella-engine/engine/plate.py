"""PLATE: the background scene for the Cinematic reel.

1. set       wall, table and window light, drawn on this computer to suit the product (no AI)
2. depth     how near each part is: known exactly for the generated set
3. place     crop the scene so the product stands on its surface
4. match     tint and brighten the SCENE toward the product. The product is never changed.
"""
import os
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from .load import PHOTO_TYPES, load_photo
from .scene import rgb

ROOT = Path(__file__).resolve().parent.parent
MODEL = "depth-anything/Depth-Anything-V2-Small-hf"
REVISION = "5426e4f0f36572d16453bbda7a8389317b1bef99"       # the exact version that was tested
W, H, EDGE = 1080, 1920, 70                                 # EDGE: spare scene on every side, for camera moves


@dataclass
class Plate:
    picture: np.ndarray             # graded scene with a soft background, RGB, (W + 2 EDGE) x (H + 2 EDGE)
    soft: np.ndarray                # the same scene strongly blurred, W x H
    travel: np.ndarray              # how much each point follows the camera: 1 = like the product, less = further
    light: int                      # -1 = light comes from the left, 1 = from the right
    top: str                        # average colour behind the headline
    shade: str                      # a dark colour of this scene, for shadows
    glow: str                       # a bright colour of this scene, for light
    facts: dict = field(default_factory=dict)


# ---------- 1. the set ----------
def _noise(rng, h, w, cells_y, cells_x, octaves=4):
    """Soft random pattern around 0, repeated finer and weaker."""
    out = np.zeros((h, w), np.float32)
    for o in range(octaves):
        small = rng.normal(0, 1, (int(cells_y * 2 ** o) + 3, int(cells_x * 2 ** o) + 3)).astype(np.float32)
        out += cv2.resize(small, (w, h), interpolation=cv2.INTER_CUBIC) * 0.55 ** o
    return out / out.std()


def make_set(look, angle=20.0, light=-1, w=1350, h=2400):
    """The generated set: wall and table with sunlight through a window. No AI.

    look:  {"kind": stone, wood, counter or studio, "wall": colour, "table": colour}
    angle: how far from above the product was photographed. The table is drawn from the same angle, so the
           two belong together: low camera = thin table, higher = deep table, over 35 degrees = only table.
    Returns (picture, nearness 0-1, table edge 0-1 or None, standing spot 0-1). Real camera geometry is used,
    so the window light bends correctly from wall to table.
    """
    rng = np.random.default_rng(11)
    kind, above = look["kind"], angle > 35
    lens, wall_z, spot = 2200.0, 3.0, 0.734
    v, u = np.mgrid[0:h, 0:w].astype(np.float32)
    dx = (u - w / 2) / lens
    if above:                                                          # looking down: the table fills the picture
        edge, drop, tilt = None, 0.72, np.radians(min(angle, 90))
        table = np.ones((h, w), bool)
        z = (2.0 + (spot * h - v) / lens * 2.0 / np.sin(tilt)).astype(np.float32)
        x, y = dx * 2.0, np.full((h, w), -drop, np.float32)
        slide = 0.0
    else:
        tan = np.tan(np.radians(np.clip(angle, 7, 35)))
        eye = spot * h - tan * lens                                    # the height of the camera's horizon
        edge = eye / h + 0.66 * (spot - eye / h)
        drop = (edge * h - eye) * wall_z / lens                        # how far the table is below the camera
        dy = (v - eye) / lens
        table = v > edge * h
        z = np.where(table, drop / np.maximum(dy, 1e-4), wall_z).astype(np.float32)
        x, y = dx * z, np.where(table, -drop, -dy * z).astype(np.float32)
        slide = (0.40 * h - eye) * wall_z / lens                       # keeps the window light at the same height on screen

    # Sun from the left, a little in front of the wall. Follow each point back to the window.
    sun = np.array([0.76, -0.50, 0.42])
    back = (x + 1.6) / sun[0]
    win_y, win_z = y + slide - back * sun[1], z - back * sun[2]
    n, span = 900, 5.0                                                 # window picture: 900 dots for 5 metres
    dot = n / span
    window = np.zeros((n, n), np.float32)
    at = lambda a, b: (int((b + 0.5) * dot), int((a + 1.0) * dot))     # noqa: E731  (height, depth) -> dot
    cv2.rectangle(window, at(0.05, 0.55), at(2.35, 3.1), 1.0, -1)
    for d in (1.40, 2.25):
        cv2.line(window, at(0, d), at(2.5, d), 0.0, 9)
    cv2.line(window, at(1.35, 0.5), at(1.35, 3.2), 0.0, 9)
    for _ in range(46):                                                # leaves outside the window
        c = at(rng.uniform(1.2, 2.5), rng.uniform(1.5, 3.2))
        cv2.ellipse(window, c, (int(rng.uniform(14, 34)), int(rng.uniform(5, 11))), rng.uniform(0, 180), 0, 360, 0.0, -1)
    mx, my = ((win_z + 0.5) * dot).astype(np.float32), ((win_y + 1.0) * dot).astype(np.float32)
    crisp, blurry = (cv2.remap(cv2.GaussianBlur(window, (0, 0), s), mx, my, cv2.INTER_LINEAR) for s in (3.5, 11))
    far = np.clip((back - 1.0) / 2.6, 0, 1)                            # shadows get softer with distance
    lit = crisp * (1 - far) + blurry * far
    if kind == "counter":                                              # a bright shop: softer, more even light
        lit = 0.45 + 0.55 * lit

    # Surfaces: soft plaster, and stone, wood or a smooth counter, all drawn in real-world coordinates.
    plaster = _noise(rng, h, w, 7, 4, 6) * 0.018 + _noise(rng, h, w, 220, 124, 2) * 0.010
    stone = _noise(rng, 1600, 1600, 26, 5, 5) * 0.030
    if kind == "wood":                                                 # long grain, and boards with thin dark joints
        stone = _noise(rng, 1600, 1600, 150, 3, 4) * 0.055 + _noise(rng, 1600, 1600, 40, 2, 3) * 0.045
        for i in range(8):
            stone[i * 200:(i + 1) * 200] += rng.uniform(-0.09, 0.09)
            stone[i * 200:i * 200 + 5] -= 0.42
    elif kind == "counter":
        stone *= 0.3
    stone = cv2.remap(stone, ((x + 1.3) / 2.6 * 1600).astype(np.float32), ((z - 1.0) / 2.2 * 1600).astype(np.float32),
                      cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    linear = lambda c: (rgb(c) / 255) ** 2.2                           # noqa: E731
    wall_c, table_c = linear(look["wall"]) * 0.80, linear(look["table"]) * (0.80 if kind == "studio" else 0.62)
    skin = np.where(table[..., None], table_c * (1 + stone[..., None]), wall_c * (1 + plaster[..., None]))

    # Daylight all round, darker in the corner where wall meets table and away from the window.
    corner = np.full((h, w), 20.0) if above or kind == "studio" else np.where(table, (wall_z - z) / 0.30, (y + drop) / 0.34)
    daylight = (0.40 - 0.10 * np.clip(x + 0.2, -1, 1.2)) * (1 - 0.42 * np.exp(-np.clip(corner, 0, 20)))
    direct = np.where(table, 0.80, 0.78) * lit
    glare = daylight[..., None] * np.array([0.95, 0.99, 1.06]) + direct[..., None] * np.array([1.08, 0.98, 0.84])
    img = skin * glare
    if kind == "studio":                                               # one curved paper backdrop: no edge anywhere
        img = cv2.GaussianBlur(img.astype(np.float32), (0, 0), 60) * (1 + 0.5 * plaster[..., None])

    # The table has a slight shine: a faint blurred mirror of the wall above its far edge.
    if edge and kind != "studio":
        e = int(edge * h)
        mirror = cv2.GaussianBlur(img[max(2 * e - h, 0):e][::-1].astype(np.float32), (0, 0), 22)[: h - e]
        k = (0.26 if kind == "counter" else 0.16) * np.exp(-np.arange(len(mirror)) / (0.10 * h))[:, None, None]
        img[e:e + len(mirror)] = img[e:e + len(mirror)] * (1 - k) + mirror * k

    r2 = ((u / w - 0.5) / 0.75) ** 2 + ((v / h - 0.5) / 0.78) ** 2     # darker corners, like a real lens
    img = img * (1 - 0.34 * np.clip(r2, 0, 1.4))[..., None]
    img = np.clip(img, 0, None) * 1.45
    img = (img * (1 + img / 2.6) / (1 + img)) ** (1 / 2.2) * 1.08      # film-like highlights
    img += rng.normal(0, 0.006, (h, w, 1))
    near = 1 / np.maximum(z, 0.3)
    if above:                                                          # almost one distance: hardly any depth
        near = 0.5 + 0.12 * np.cos(tilt) * (v / h - spot)
    else:
        near = (near - 1 / wall_z) / (near.max() - 1 / wall_z)
    img, near = (np.clip(img, 0, 1) * 255).astype(np.uint8), near.astype(np.float32)
    return (img, near, edge, spot) if light < 0 else (img[:, ::-1].copy(), near[:, ::-1].copy(), edge, spot)


# ---------- 2. depth (only for a developer's own scene photo) ----------
def _model_depth(img):
    """Nearness 0 (far) to 1 (near) from Depth Anything V2 Small, on this computer's processor."""
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    import torch
    from transformers import AutoModelForDepthEstimation
    from transformers.utils import logging
    logging.set_verbosity_error()
    logging.disable_progress_bar()
    where = {"revision": REVISION, "cache_dir": str(ROOT / "models")}
    try:
        model = AutoModelForDepthEstimation.from_pretrained(MODEL, local_files_only=True, **where)
    except OSError:                                                    # first time only: about 100 MB
        model = AutoModelForDepthEstimation.from_pretrained(MODEL, **where)
    h, w = img.shape[:2]
    s = 518 / min(h, w)
    size = (round(w * s / 14) * 14, round(h * s / 14) * 14)            # the model works in 14-pixel tiles
    small = np.asarray(Image.fromarray(img).resize(size, Image.Resampling.BICUBIC), np.float32) / 255
    small = (small - np.float32([0.485, 0.456, 0.406])) / np.float32([0.229, 0.224, 0.225])
    with torch.inference_mode():
        near = model.eval()(torch.from_numpy(small.transpose(2, 0, 1)[None])).predicted_depth[0].numpy()
    lo, hi = np.percentile(near, (0.5, 99.5))
    return np.clip((near - lo) / max(hi - lo, 1e-6), 0, 1).astype(np.float32)


def depth(img, use_model=True):
    """(nearness map, how it was made)."""
    if use_model:
        try:
            return _model_depth(img), "Depth Anything V2 Small (local)"
        except Exception as e:                                         # not installed, or no internet the first time
            print(f"  note: the depth model could not run ({type(e).__name__}); using a simple top-to-bottom depth")
    return np.repeat(np.linspace(0, 1, 480, dtype=np.float32)[:, None], 270, axis=1), "simple top-to-bottom gradient"


# ---------- 3. where the product stands ----------
def surface_edge(near):
    """Where the table begins, 0 (top) to 1 (bottom). Returns (edge, found).

    A wall keeps one distance. A table comes steadily nearer toward the bottom of the picture. So walk up
    from the bottom for as long as the scene keeps getting further away.
    """
    h, w = near.shape
    line = np.median(near[:, int(0.3 * w):int(0.7 * w)], axis=1)
    line = cv2.GaussianBlur(line[:, None], (1, 2 * (h // 60) + 1), h / 120).ravel()
    slope = np.gradient(line)
    usual = np.median(slope[int(0.80 * h):int(0.97 * h)])
    if usual <= 0.1 / h:                                               # the bottom is not a surface seen from the front
        return 0.62, False
    flat = slope < 0.35 * usual
    y = int(0.80 * h)
    while y > 0 and not flat[max(y - h // 50, 0):y + 1].all():
        y -= 1
    edge = y / h
    return (edge, True) if 0.40 <= edge <= 0.85 else (0.62, False)


def crop_for(shape, spot, base_y):
    """How to crop the scene so its standing spot (0-1) lands on row base_y. Returns (scale, left, top)."""
    h, w = shape[:2]
    full_w, base = W + 2 * EDGE, base_y + EDGE
    s = max(full_w / w, base / (spot * h), (H + 2 * EDGE - base) / ((1 - spot) * h))
    return s, (w * s - full_w) / 2, spot * h * s - base


def _crop(img, crop, size):
    s, left, top = crop
    m = np.float32([[1 / s, 0, left / s], [0, 1 / s, top / s]])
    k = 1 / s
    m[:, 2] += 0.5 * k - 0.5
    src = img if s >= 1 else cv2.GaussianBlur(img, (0, 0), 0.45 / s)   # avoids shimmer when shrinking
    return cv2.warpAffine(src, m, size, flags=cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)


# ---------- 4. match the scene to the product ----------
def product_look(cut):
    """The product's own light: (warmth of its near-neutral parts, average brightness 0-1). Measured only."""
    px = cut.rgb[cut.alpha >= 250].astype(np.float32) / 255
    linear = px ** 2.2
    hi, lo = px.max(axis=1), px.min(axis=1)
    # A blue vase is not lit by blue light. Pale, bright parts show the light; strong colours hardly count.
    weight = np.exp(-((hi - lo) / 0.16) ** 2) * np.clip(hi * 1.6 - 0.35, 0, 1) * (hi < 0.99) + 1e-6
    sure = float(np.clip(weight.mean() / 0.04, 0, 1))                  # few pale parts: trust the reading less
    colour = (linear * weight[:, None]).sum(axis=0) / weight.sum()
    luma = np.float32([0.2126, 0.7152, 0.0722])
    return colour / max(float(colour @ luma), 1e-4), float((linear @ luma).mean()) ** (1 / 2.2), sure


def grade(img, cut):
    """White balance and exposure of the scene, moved part of the way toward the product. Returns (scene, facts)."""
    tint, bright, sure = product_look(cut)
    luma = np.float32([0.2126, 0.7152, 0.0722])
    linear = (img.astype(np.float32) / 255) ** 2.2
    mean = linear.reshape(-1, 3).mean(axis=0)
    now = mean / float(mean @ luma)
    balance = np.clip((tint / now) ** (0.35 * sure), 0.88, 1.14)
    level = float(mean @ luma) ** (1 / 2.2)
    exposure = float(np.clip((bright / level) ** 0.35, 0.80, 1.22)) ** 2.2
    out = (np.clip(linear * balance * exposure, 0, 1) ** (1 / 2.2) * 255).round().astype(np.uint8)
    return out, {"white_balance_rgb": [round(float(b), 3) for b in balance], "exposure_stops": round(float(np.log2(exposure)), 2)}


def _hexed(c):
    return "#" + "".join(f"{int(np.clip(v, 0, 255)):02X}" for v in c)


def build(tpl, cut, item, base_y, given=None, use_model=True):
    """Everything the Cinematic template needs to know about its background.

    The set is always generated from the product photo. given: a scene photo, for developers only.
    """
    side = -1 if item["light_from"] == "left" else 1
    look = tpl["motion"]["cinematic"]["set"]
    if given:
        path = Path(given)
        if not path.is_file() or path.suffix.lower() not in PHOTO_TYPES:
            raise ValueError(f"scene not found, or not a JPG, PNG or WEBP: {given}")
        img, name = load_photo(path, 4096), path.name
        near, method = depth(img, use_model)
        edge, found = surface_edge(near)
        spot = edge + 0.30 * (1 - edge)                                # a little in front of the table's far edge
        if not found:
            print("  note: no clear table was found in the scene; the product stands at the usual height")
    else:
        img, near, edge, spot = make_set(look, 20.0 if item["hangs"] else item["view_angle_deg"], side)
        name, method, found = f"generated set: {look['kind']}", "exact, from the set's own geometry", True

    size = (W + 2 * EDGE, H + 2 * EDGE)
    crop = crop_for(img.shape, spot, base_y)
    k = img.shape[0] / near.shape[0]
    near = cv2.resize(near, (img.shape[1], img.shape[0]), interpolation=cv2.INTER_CUBIC) if k != 1 else near
    pic, near = _crop(img, crop, size), np.clip(_crop(near, crop, size), 0, 1)
    pic, facts = grade(pic, cut)

    # How far each point is from the product's own distance: sharp there, softer further away.
    by = base_y + EDGE
    here = float(np.median(near[by - 6:by + 7, int(0.35 * size[0]):int(0.65 * size[0])]))
    away = np.clip(np.abs(near - here) / max(near.max() - near.min(), 1e-3) / 0.45, 0, 1)
    away = cv2.GaussianBlur(away, (0, 0), 14)
    levels = [pic.astype(np.float32)] + [cv2.GaussianBlur(pic, (0, 0), s).astype(np.float32) for s in (4, 9)]
    step = away * (len(levels) - 1)
    out = sum(l * np.clip(1 - np.abs(step - i), 0, 1)[..., None] for i, l in enumerate(levels))
    pic = out.round().clip(0, 255).astype(np.uint8)

    travel = np.clip(1 + 1.6 * (near - here) / max(near.max() - near.min(), 1e-3), 0.25, 1.9)
    travel = cv2.GaussianBlur(travel, (0, 0), 10)                      # no tearing at the edges of things
    view = pic[EDGE:-EDGE, EDGE:-EDGE]
    luma = view[: int(0.65 * H)].astype(np.float32) @ np.float32([0.2126, 0.7152, 0.0722])
    if given:                                                          # a scene photo has its own light
        side = -1 if luma[:, : W // 2].mean() >= luma[:, W // 2:].mean() else 1
    flat = view.reshape(-1, 3)
    order = flat @ np.float32([0.2126, 0.7152, 0.0722])
    dark, bright = flat[order <= np.percentile(order, 5)].mean(axis=0), flat[order >= np.percentile(order, 97)].mean(axis=0)
    row = lambda share: share * img.shape[0] * crop[0] - crop[2] - EDGE        # noqa: E731  scene height -> screen row
    no_edge = edge is None or (not given and look["kind"] == "studio")
    facts |= {"set": name, "depth": method, "camera_angle_deg": item["view_angle_deg"],
              "horizon": "none, only surface" if edge is None else "none, one curved backdrop" if no_edge else f"table edge {edge:.0%} down the picture",
              "table_edge_y": None if no_edge else round(row(edge), 1), "surface_y": round(row(spot), 2), "table_found": found,
              "scene_zoom": round(crop[0], 2), "light_from": "left" if side < 0 else "right"}
    return Plate(pic, cv2.GaussianBlur(view, (0, 0), 34), travel, side, _hexed(view[240:520, 90:-90].reshape(-1, 3).mean(axis=0)),
                 _hexed(dark * 0.32), _hexed(bright), facts)
