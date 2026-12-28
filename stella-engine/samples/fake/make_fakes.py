"""Draws 4 pretend phone photos for testing: vase, kurti, cereal box, cake.

Messy background, uneven light and camera noise, like a real shop photo.
The cereal photo is saved sideways with a "turn me" note, as many phones do.
truth/ holds the exact outline of each product, to measure the cut-out.
"""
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


if __name__ == "__main__":
    main()
