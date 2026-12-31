"""Draws pretend phone photos for testing: vase, kurti, cereal box, cake, plus 2 more per category.

Messy background, uneven light and camera noise, like a real shop photo.
The cereal photo is saved sideways with a "turn me" note, as many phones do.
truth/ holds the exact outline of each product, to measure the cut-out.
sets/<category>/ holds 3 products of one category, for Collection reels and carousels.
photo/ holds 5 more that look closer to real photos (see PHOTOGRAPHIC below), with outlines in truth/photo-<name>.png.
"""
import shutil
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
W, H = 1500, 2000
S = cv2.LINE_AA


def shelf(rng):
    """Cluttered background: wall, shelf, blurry boxes and bottles."""
    img = np.full((H, W, 3), (176, 168, 156), np.uint8)
    for _ in range(26):
        x, y = int(rng.integers(-100, W)), int(rng.integers(0, 1300))
        w, h = int(rng.integers(80, 260)), int(rng.integers(120, 380))
        cv2.rectangle(img, (x, y), (x + w, y + h), tuple(int(c) for c in rng.integers(70, 215, 3)), -1)
    for y in (420, 900):
        cv2.rectangle(img, (0, y), (W, y + 28), (120, 96, 74), -1)
    cv2.rectangle(img, (0, 1450), (W, H), (150, 128, 104), -1)           # counter
    return cv2.GaussianBlur(img, (0, 0), 14)


def vase(img, mask):
    ys = np.linspace(500, 1650, 60)
    half = 150 + 190 * np.sin(np.clip((ys - 640) / 1010, 0, 1) * np.pi) ** 1.2 - 25 * (ys < 640)
    pts = np.int32([(750 - h, y) for h, y in zip(half, ys)] + [(750 + h, y) for h, y in zip(half[::-1], ys[::-1])])
    cv2.fillPoly(mask, [pts], 255, S)
    img[:] = (38, 92, 150)
    for y in range(560, 1650, 130):                                      # painted bands and dots
        cv2.line(img, (300, y), (1200, y), (236, 226, 200), 10, S)
        for x in range(380, 1180, 70):
            cv2.circle(img, (x, y + 62), 17, (214, 120, 52), -1, S)


def kurti(img, mask):
    pts = np.int32([(600, 420), (680, 470), (820, 470), (900, 420), (1200, 640), (1110, 850), (990, 770),
                    (1070, 1750), (430, 1750), (510, 770), (390, 850), (300, 640)])
    cv2.fillPoly(mask, [pts], 255, S)
    img[:] = (170, 32, 78)
    for y in range(480, 1700, 90):                                       # block print
        for x in range(320, 1200, 90):
            c = (x + (45 if y // 90 % 2 else 0), y)
            cv2.circle(img, c, 18, (240, 196, 92), 5, S)
            cv2.circle(img, c, 6, (250, 236, 210), -1, S)
    cv2.rectangle(img, (400, 1660), (1100, 1700), (240, 196, 92), -1)
    cv2.line(img, (750, 470), (750, 860), (240, 196, 92), 12, S)


def cereal(img, mask):
    cv2.rectangle(mask, (400, 480), (1100, 1640), 255, -1)
    img[:] = (232, 66, 38)
    for x in range(400, 1100, 56):                                       # stripes
        cv2.rectangle(img, (x, 1240), (x + 27, 1640), (252, 246, 232), -1)
    cv2.rectangle(img, (460, 560), (1040, 860), (252, 246, 232), -1)     # label
    for s, y, k, c in (("CRUNCHY", 690, 3.6, (32, 48, 110)), ("CORN FLAKES", 800, 2.3, (32, 48, 110)),
                       ("NET WT 500 g", 940, 1.6, (252, 246, 232)), ("MRP Rs 199 incl. of all taxes", 1190, 0.95, (252, 246, 232))):
        w = cv2.getTextSize(s, cv2.FONT_HERSHEY_DUPLEX, k, 4)[0][0]
        cv2.putText(img, s, (750 - w // 2, y), cv2.FONT_HERSHEY_DUPLEX, k, c, max(int(k * 2.4), 2), S)
    cv2.circle(img, (750, 1060), 70, (250, 196, 40), -1, S)


def cake(img, mask):
    cv2.rectangle(mask, (380, 960), (1120, 1560), 255, -1)
    cv2.ellipse(mask, (750, 1560), (370, 70), 0, 0, 360, 255, -1, S)
    cv2.ellipse(mask, (750, 960), (370, 90), 0, 0, 360, 255, -1, S)
    img[:] = (112, 62, 38)
    for y in (1120, 1300, 1480):
        cv2.rectangle(img, (380, y), (1120, y + 46), (250, 232, 206), -1)
    cv2.ellipse(img, (750, 960), (370, 90), 0, 0, 360, (252, 238, 220), -1, S)
    for i in range(9):                                                   # icing drips
        cv2.circle(img, (412 + i * 85, 1035), 34, (252, 238, 220), -1, S)
    for i in range(7):                                                   # cherries
        c = (510 + i * 80, 910)
        cv2.circle(mask, c, 40, 255, -1, S)
        cv2.circle(img, c, 41, (186, 22, 36), -1, S)
        cv2.circle(img, (c[0] - 12, c[1] - 14), 8, (250, 170, 170), -1, S)

def mug(img, mask):
    cv2.ellipse(mask, (1080, 1180), (150, 190), 0, 0, 360, 255, 58, S)   # handle, open in the middle
    cv2.rectangle(mask, (460, 860), (1060, 1560), 255, -1)
    cv2.ellipse(mask, (760, 1560), (300, 46), 0, 0, 360, 255, -1, S)
    img[:] = (226, 214, 190)
    cv2.rectangle(img, (400, 1330), (1300, 1640), (44, 104, 96), -1)
    for x in range(470, 1060, 98):                                       # leaf pattern
        cv2.ellipse(img, (x + 40, 1090), (22, 70), 25, 0, 360, (44, 104, 96), -1, S)
        cv2.circle(img, (x + 40, 1240), 14, (206, 96, 60), -1, S)
    cv2.line(img, (460, 900), (1060, 900), (206, 96, 60), 14, S)


def plate(img, mask):
    cv2.circle(mask, (750, 1150), 440, 255, -1, S)
    img[:] = (240, 232, 218)
    cv2.circle(img, (750, 1150), 405, (150, 48, 62), 26, S)
    cv2.circle(img, (750, 1150), 285, (206, 170, 92), 8, S)
    for i in range(20):
        a = i * np.pi / 10
        cv2.circle(img, (int(750 + 345 * np.cos(a)), int(1150 + 345 * np.sin(a))), 24, (150, 48, 62), -1, S)
    for i in range(8):
        cv2.ellipse(img, (750, 1150), (180, 34), i * 22.5, 0, 360, (206, 170, 92), 6, S)


def shirt(img, mask):
    pts = np.int32([(610, 520), (890, 520), (1180, 700), (1090, 960), (985, 900), (985, 1600), (515, 1600),
                    (515, 900), (410, 960), (320, 700)])
    cv2.fillPoly(mask, [pts], 255, S)
    img[:] = (92, 134, 168)
    for x in range(320, 1200, 52):                                       # woven stripes
        cv2.line(img, (x, 500), (x, 1620), (216, 226, 232), 10, S)
    cv2.rectangle(img, (735, 520), (765, 1600), (240, 240, 236), -1)
    for y in range(600, 1600, 150):
        cv2.circle(img, (750, y), 13, (60, 60, 70), -1, S)


def skirt(img, mask):
    cv2.fillPoly(mask, [np.int32([(590, 560), (910, 560), (1190, 1640), (310, 1640)])], 255, S)
    img[:] = (34, 98, 74)
    for y in range(720, 1640, 150):
        cv2.line(img, (250, y), (1250, y), (232, 188, 84), 14, S)
        for x in range(290, 1250, 74):
            cv2.ellipse(img, (x, y + 70), (18, 34), 0, 0, 360, (220, 84, 70), -1, S)
    cv2.rectangle(img, (560, 560), (940, 640), (232, 188, 84), -1)


def tea(img, mask):
    cv2.fillPoly(mask, [np.int32([(470, 640), (1030, 640), (1070, 1600), (430, 1600)])], 255, S)
    img[:] = (32, 110, 66)
    cv2.rectangle(img, (400, 640), (1100, 720), (238, 196, 58), -1)
    cv2.ellipse(img, (750, 1010), (235, 150), 0, 0, 360, (250, 244, 226), -1, S)
    for s, y, k, c in (("CHAI", 1040, 3.8, (150, 40, 34)), ("STRONG LEAF TEA", 1300, 1.7, (250, 244, 226)), ("NET WT 250 g", 1420, 1.4, (238, 196, 58))):
        w = cv2.getTextSize(s, cv2.FONT_HERSHEY_DUPLEX, k, 4)[0][0]
        cv2.putText(img, s, (750 - w // 2, y), cv2.FONT_HERSHEY_DUPLEX, k, c, max(int(k * 2.4), 2), S)


def bottle(img, mask):
    cv2.rectangle(mask, (680, 420), (820, 640), 255, -1)
    cv2.fillPoly(mask, [np.int32([(680, 600), (820, 600), (980, 800), (980, 1640), (520, 1640), (520, 800)])], 255, S)
    img[:] = (232, 176, 40)
    cv2.rectangle(img, (660, 420), (840, 540), (178, 34, 40), -1)
    cv2.rectangle(img, (500, 960), (1000, 1400), (250, 246, 234), -1)
    cv2.circle(img, (750, 1080), 74, (238, 150, 30), -1, S)
    for s, y, k in (("SUNFLOWER", 1240, 2.0), ("OIL 1 LITRE", 1330, 1.7)):
        w = cv2.getTextSize(s, cv2.FONT_HERSHEY_DUPLEX, k, 4)[0][0]
        cv2.putText(img, s, (750 - w // 2, y), cv2.FONT_HERSHEY_DUPLEX, k, (40, 84, 50), max(int(k * 2.4), 2), S)


def cupcake(img, mask):
    cv2.fillPoly(mask, [np.int32([(470, 1160), (1030, 1160), (940, 1600), (560, 1600)])], 255, S)
    for y, r in ((1090, 330), (960, 260), (840, 180)):
        cv2.ellipse(mask, (750, y), (r, 118), 0, 0, 360, 255, -1, S)
        cv2.ellipse(img, (750, y), (r, 118), 0, 0, 360, (246, 196, 206), -1, S)
        cv2.ellipse(img, (750, y + 20), (r - 20, 84), 0, 20, 160, (222, 146, 166), 9, S)
    for x in range(440, 1060, 62):                                       # pleated paper
        cv2.rectangle(img, (x, 1170), (x + 30, 1610), (92, 52, 40), -1)
        cv2.rectangle(img, (x + 31, 1170), (x + 61, 1610), (178, 112, 78), -1)
    cv2.circle(mask, (750, 716), 58, 255, -1, S)
    cv2.circle(img, (750, 716), 60, (190, 26, 44), -1, S)


def loaf(img, mask):
    cv2.rectangle(mask, (350, 1120), (1150, 1560), 255, -1)
    cv2.ellipse(mask, (750, 1130), (400, 190), 0, 0, 360, 255, -1, S)
    img[:] = (190, 120, 62)
    cv2.ellipse(img, (750, 1130), (400, 190), 0, 0, 360, (150, 84, 40), -1, S)
    for x in range(440, 1100, 130):
        cv2.line(img, (x, 1000), (x + 70, 1170), (236, 194, 134), 24, S)
    rng = np.random.default_rng(5)
    for _ in range(140):                                                 # seeds
        cv2.ellipse(img, (int(rng.integers(370, 1130)), int(rng.integers(980, 1540))), (11, 5), int(rng.integers(0, 180)), 0, 360, (246, 226, 180), -1, S)


def photo(draw, seed):
    rng = np.random.default_rng(seed)
    bg = shelf(rng)
    item, mask = np.zeros_like(bg), np.zeros((H, W), np.uint8)
    draw(item, mask)
    # the product's own shadow on the counter
    sh = cv2.GaussianBlur(np.roll(mask, (24, 40), (0, 1)), (0, 0), 22)[..., None] / 255 * 0.4
    a = mask[..., None] / 255
    img = bg * (1 - sh) * (1 - a) + item * a
    # uneven light: bright top left, dim bottom right; then lens softness and sensor noise
    yy, xx = np.mgrid[0:H, 0:W]
    img *= (1.12 - 0.42 * (0.6 * xx / W + 0.4 * yy / H))[..., None]
    img = cv2.GaussianBlur(img, (0, 0), 0.9) + rng.normal(0, 4, img.shape)
    return np.clip(img, 0, 255).astype(np.uint8), mask


# ---------------------------------------------------------------------------------------
# PHOTOGRAPHIC: items with round shading, highlights, soft shadows, slight blur, noise and uneven light.
# Each draw function returns (colour picture, outline). Light comes from the upper left.
# ---------------------------------------------------------------------------------------
SUN = np.array([-0.52, -0.46, 0.72]) / np.linalg.norm([-0.52, -0.46, 0.72])      # x right, y down, z toward the camera
YY, XX = np.mgrid[0:H, 0:W].astype(np.float32)


def shade(colour, n, gloss=0.5, tight=40, ambient=0.34):
    """Lights a surface. n: its direction at every pixel (H x W x 3)."""
    lit = np.clip(n @ SUN, 0, 1)
    half = (SUN + [0, 0, 1]) / np.linalg.norm(SUN + [0, 0, 1])
    shine = np.clip(n @ half, 0, 1) ** tight * gloss
    return colour * (ambient + 0.82 * lit)[..., None] + 255 * shine[..., None]


def directions(nx, ny):
    nx, ny = np.clip(nx, -1, 1), np.clip(ny, -1, 1)
    return np.dstack([nx, ny, np.sqrt(np.clip(1 - nx ** 2 - ny ** 2, 0, 1))])


def words(img, lines):
    for text, y, k, colour in lines:
        w = cv2.getTextSize(text, cv2.FONT_HERSHEY_DUPLEX, k, 4)[0][0]
        cv2.putText(img, text, (img.shape[1] // 2 - w // 2, y), cv2.FONT_HERSHEY_DUPLEX, k, colour, max(int(k * 2.4), 2), S)


def round_bottle():
    """Tall sauce bottle, photographed almost from the side."""
    y = np.arange(H, dtype=np.float32)
    r = np.interp(y, [380, 384, 470, 474, 575, 640, 720, 800, 860, 1636, 1650], [56, 62, 62, 50, 52, 74, 134, 178, 188, 188, 184])
    r = cv2.GaussianBlur(r[:, None], (1, 0), 6, borderType=cv2.BORDER_REPLICATE).ravel()[:, None]
    nx = (XX - 750) / r
    slope = np.gradient(r.ravel())[:, None]
    n = directions(nx * 0.995, np.broadcast_to(-slope / np.sqrt(1 + slope ** 2), nx.shape) * np.sqrt(np.clip(1 - nx ** 2, 0, 1)))
    flat = np.full((H, 640, 3), (96, 34, 22), np.uint8)                  # unrolled: the label goes round the bottle
    flat[:474] = (226, 184, 60)
    cv2.rectangle(flat, (40, 980), (600, 1420), (248, 240, 222), -1)
    cv2.rectangle(flat, (40, 1000), (600, 1012), (176, 44, 36), -1)
    cv2.rectangle(flat, (40, 1388), (600, 1400), (176, 44, 36), -1)
    words(flat, [("IMLI", 1130, 3.0, (150, 36, 30)), ("CHUTNEY", 1230, 1.7, (70, 40, 30)), ("NET WT 500 g", 1330, 0.95, (70, 40, 30))])
    around = 320 + 188 * np.arcsin(np.clip(nx, -1, 1))
    colour = cv2.remap(flat, around.astype(np.float32), YY, cv2.INTER_LINEAR).astype(np.float32)
    img = shade(colour, n, 0.75, 60)
    img += (60 * np.exp(-((nx - 0.78) / 0.07) ** 2) * (YY > 700))[..., None]      # window light on the far side
    mask = np.zeros((H, W), np.uint8)
    pts = [(750 + d * r[int(v), 0], v) for d, vs in ((-1, range(380, 1651, 5)), (1, range(1650, 379, -5))) for v in vs]
    cv2.fillPoly(mask, [np.int32(pts)], 255, S)
    cv2.ellipse(mask, (750, 1648), (184, 13), 0, 0, 360, 255, -1, S)
    return img, mask


def gift_box():
    """Wrapped box seen from about 25 degrees above, so its top shows."""
    tilt, lens = np.radians(25), 1700.0
    a, d, t = 0.20, 0.15, 0.20                                            # half width, half depth, height in metres
    def spot(x, up, z):                                                   # a point in the room -> the photo
        up -= 0.10
        deep = 1.15 + z * np.cos(tilt) - up * np.sin(tilt)
        return 750 + lens * x / deep, 1180 - lens * (up * np.cos(tilt) + z * np.sin(tilt)) / deep
    top = np.float32([spot(-a, t, d), spot(a, t, d), spot(a, t, -d), spot(-a, t, -d)])
    front = np.float32([spot(-a, t, -d), spot(a, t, -d), spot(a, 0, -d), spot(-a, 0, -d)])
    img, mask = np.zeros((H, W, 3), np.float32), np.zeros((H, W), np.uint8)
    for corners, tall, light in ((top, 600, 1.06), (front, 400, 0.66)):
        paper = np.full((tall, 800, 3), (36, 92, 104), np.uint8)
        for y in range(40, tall, 80):
            for x in range(40, 800, 80):
                cv2.circle(paper, (x, y), 13, (232, 206, 140), -1, S)
        cv2.rectangle(paper, (350, 0), (450, tall), (206, 62, 58), -1)   # ribbon
        cv2.line(paper, (362, 0), (362, tall), (240, 150, 140), 4, S)
        if tall == 600:
            cv2.rectangle(paper, (0, 250), (800, 350), (206, 62, 58), -1)
        m = cv2.getPerspectiveTransform(np.float32([(0, 0), (800, 0), (800, tall), (0, tall)]), corners)
        face = cv2.warpPerspective(paper, m, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE).astype(np.float32)
        here = np.zeros((H, W), np.uint8)
        cv2.fillPoly(here, [np.round(corners).astype(np.int32)], 255, S)
        fall = light * (1.10 - 0.22 * (XX - 300) / 900)
        img = np.where(here[..., None] > 0, face * fall[..., None], img)
        mask = np.maximum(mask, here)
    return img, mask


def top_plate():
    """Dinner plate straight from above: flat centre, sloping wall, raised rim."""
    dx, dy = XX - 750, YY - 1100
    r = np.hypot(dx, dy)
    k = r / 440
    slope = np.interp(k, [0, 0.60, 0.64, 0.70, 0.74, 0.94, 0.98, 1.0], [0, 0, -0.55, -0.55, -0.10, -0.10, 0.5, 0.6])
    n = directions(slope * dx / np.maximum(r, 1), slope * dy / np.maximum(r, 1))
    flat = np.full((H, W, 3), (244, 240, 230), np.uint8)
    cv2.circle(flat, (750, 1100), 420, (42, 74, 132), 9, S)
    for i in range(16):                                                   # painted leaves on the rim
        t = i * np.pi / 8
        cv2.ellipse(flat, (int(750 + 368 * np.cos(t)), int(1100 + 368 * np.sin(t))), (34, 13), np.degrees(t) + 90, 0, 360, (42, 74, 132), -1, S)
    for i in range(6):                                                    # a flower in the middle
        cv2.ellipse(flat, (750, 1100), (112, 24), i * 30, 0, 360, (42, 74, 132), 5, S)
    mask = np.zeros((H, W), np.uint8)
    cv2.circle(mask, (750, 1100), 440, 255, -1, S)
    return shade(flat.astype(np.float32), n, 0.35, 90, 0.40), mask


def ball():
    """A rubber ball: perfectly round like a plate, but it gets darker toward its edge."""
    nx, ny = (XX - 750) / 400, (YY - 1240) / 400
    n = directions(nx, ny)
    band = n @ (np.array([0.35, 0.80, 0.48]) / np.linalg.norm([0.35, 0.80, 0.48]))
    colour = np.where((np.abs(band) < 0.13)[..., None], (248, 244, 234), (206, 52, 40)).astype(np.float32)
    colour = np.where((np.abs(np.abs(band) - 0.19) < 0.03)[..., None], (246, 190, 60), colour)
    mask = np.zeros((H, W), np.uint8)
    cv2.circle(mask, (750, 1240), 400, 255, -1, S)
    return shade(colour, n, 0.6, 36, 0.26), mask


def hanging_kurti():
    """Kurti on a hanger: the thin hook sticks out above it."""
    mask = np.zeros((H, W), np.uint8)
    pts = np.int32([(650, 520), (690, 560), (810, 560), (850, 520), (1130, 650), (1190, 1010), (1060, 1040), (1010, 800),
                    (1080, 1780), (420, 1780), (490, 800), (440, 1040), (310, 1010), (370, 650)])
    cv2.fillPoly(mask, [pts], 255, S)
    flat = np.full((H, W, 3), (28, 96, 110), np.uint8)
    for y in range(560, 1780, 84):
        for x in range(300, 1220, 84):
            c = (x + (42 if y // 84 % 2 else 0), y)
            cv2.ellipse(flat, c, (9, 24), 0, 0, 360, (238, 204, 120), -1, S)
            cv2.circle(flat, (c[0], c[1] + 30), 5, (244, 236, 214), -1, S)
    cv2.rectangle(flat, (380, 1690), (1120, 1740), (238, 204, 120), -1)
    cv2.line(flat, (750, 560), (750, 900), (238, 204, 120), 14, S)
    down = np.clip((YY - 700) / 900, 0, 1)
    folds = 0.42 * down * np.sin((XX - 750) / (26 + 22 * down) + 0.8 * np.sin(YY / 300))
    img = shade(flat.astype(np.float32), directions(np.clip((XX - 750) / 620, -0.7, 0.7) + folds, np.full((H, W), -0.1)), 0.04, 12, 0.42)
    wire = np.zeros((H, W), np.uint8)
    cv2.ellipse(wire, (750, 372), (46, 46), 0, -200, 75, 255, 15, S)      # the hook, then its stem
    cv2.line(wire, (762, 416), (750, 450), 255, 15, S)
    cv2.line(wire, (750, 450), (750, 566), 255, 15, S)
    grey = np.clip(150 + 90 * np.sin(XX / 5), 60, 250)[..., None] * np.ones(3)
    img = np.where((wire[..., None] > 0) & (mask[..., None] < 128), grey, img)
    return img, np.maximum(mask, wire)


def real_looking(draw, seed, ground):
    """The item in a room, with its shadow, then the camera: softness, uneven light and noise."""
    rng = np.random.default_rng(seed)
    item, mask = draw()
    a = mask[..., None].astype(np.float32) / 255
    room = np.full((H, W, 3), (188, 180, 168), np.float32) * (1.05 - 0.25 * YY[..., None] / H)
    if ground != "cloth":                                                 # out-of-focus things in the back
        for _ in range(14):
            x, y = int(rng.integers(-100, W)), int(rng.integers(0, 900))
            cv2.rectangle(room, (x, y), (x + int(rng.integers(90, 280)), y + int(rng.integers(120, 420))), tuple(float(c) for c in rng.integers(110, 215, 3)), -1)
        room = cv2.GaussianBlur(room, (0, 0), 34)
    low = int(np.where(mask.any(axis=1))[0][-1])
    if ground == "table":
        t = np.clip((YY - (low - 260)) / 90, 0, 1)[..., None]
        room = room * (1 - t) + np.float32((168, 142, 112)) * (1.12 - 0.3 * (YY[..., None] - low + 260) / 600) * t
    room += cv2.resize(rng.normal(0, 5, (H // 8, W // 8)), (W, H))[..., None]
    if ground == "table":                                                 # shadow lies on the table, to the right
        m = np.float32([[1, -0.55, 0.55 * low], [0, 0.16, low * 0.84]])
        cast = cv2.GaussianBlur(cv2.warpAffine(mask, m, (W, H)), (0, 0), 26) / 255 * 0.45
        xs = np.where(mask[low - 12:low + 1].any(axis=0))[0]
        touch = ((XX - xs.mean()) / (0.56 * np.ptp(xs) + 12)) ** 2 + ((YY - low + 4) / 16) ** 2 < 1
        cast = np.maximum(cast, cv2.GaussianBlur(touch.astype(np.float32), (0, 0), 8) * 0.6)
    else:                                                                 # or on the cloth or wall right behind it
        cast = cv2.GaussianBlur(np.roll(mask, (26, 30), (0, 1)), (0, 0), 20) / 255 * 0.45
    img = room * (1 - cast[..., None]) * (1 - a) + np.clip(item, 0, 255) * a
    img *= (1.10 - 0.30 * (0.7 * XX / W + 0.3 * YY / H))[..., None]       # brighter near the window
    img *= (1 - 0.16 * (((XX - W / 2) / W) ** 2 + ((YY - H / 2) / H) ** 2) * 2)[..., None]
    img = cv2.GaussianBlur(img.astype(np.float32), (0, 0), 1.05) + rng.normal(0, 3.2, img.shape)
    return np.clip(img, 0, 255).astype(np.uint8), mask


PHOTOGRAPHIC = (("tall-bottle_rs180", round_bottle, "table"), ("gift-box_rs450", gift_box, "table"), ("dinner-plate_rs320", top_plate, "cloth"),
                ("rubber-ball_rs99", ball, "table"), ("hanger-kurti_rs1099", hanging_kurti, "wall"))


def main():
    (HERE / "truth").mkdir(exist_ok=True)
    items = (("crockery", "blue-vase_rs1499", vase), ("fashion", "printed-kurti_rs899", kurti),
             ("supermart", "corn-flakes_rs199", cereal), ("food", "chocolate-cake_rs650", cake))
    for i, (cat, name, draw) in enumerate(items):
        img, mask = photo(draw, 100 + i)
        (HERE / cat).mkdir(exist_ok=True)
        im, extra = Image.fromarray(img), {}
        if cat == "supermart":                                           # stored sideways + note
            im = im.transpose(Image.Transpose.ROTATE_90)
            exif = Image.Exif()
            exif[0x0112] = 6
            extra = {"exif": exif}
        im.save(HERE / cat / f"{name}.jpg", quality=92, **extra)
        Image.fromarray(mask).save(HERE / "truth" / f"{cat}.png")
        print(f"made {cat}/{name}.jpg {im.size}")

    # The sets: the product above plus two more of the same category.
    more = {"crockery": (("leaf-mug_rs349", mug), ("festive-plate_rs599", plate)),
            "fashion": (("striped-shirt_rs749", shirt), ("mirror-skirt_rs1299", skirt)),
            "supermart": (("strong-tea_rs140", tea), ("sunflower-oil_rs165", bottle)),
            "food": (("rose-cupcake_rs90", cupcake), ("seeded-loaf_rs120", loaf))}
    for i, (cat, name, _) in enumerate(items):
        folder = HERE / "sets" / cat
        folder.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(HERE / cat / f"{name}.jpg", folder / f"{name}.jpg")
        for j, (extra_name, draw) in enumerate(more[cat]):
            img, mask = photo(draw, 200 + 10 * i + j)
            Image.fromarray(img).save(folder / f"{extra_name}.jpg", quality=92)
            Image.fromarray(mask).save(HERE / "truth" / f"{extra_name}.png")
            print(f"made sets/{cat}/{extra_name}.jpg {img.shape[1::-1]}")

    (HERE / "photo").mkdir(exist_ok=True)
    for i, (name, draw, ground) in enumerate(PHOTOGRAPHIC):
        img, mask = real_looking(draw, 300 + i, ground)
        Image.fromarray(img).save(HERE / "photo" / f"{name}.jpg", quality=92)
        Image.fromarray(mask).save(HERE / "truth" / f"photo-{name.split('_')[0]}.png")
        print(f"made photo/{name}.jpg {img.shape[1::-1]}")


if __name__ == "__main__":
    main()
