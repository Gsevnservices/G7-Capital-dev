"""FIDELITY CHECK: is the product in the finished file the same as in the shop's photo?

It does not trust the scene code. It takes the product again from the ORIGINAL photo,
resizes it by itself, and compares it with the finished file as saved on disk.

PASS needs all of:
  - average difference of 2.0 or less (on a 0-255 scale)
  - fewer than 0.5% of product pixels differ by more than 12 (in any of red, green, blue)
  - at least 70% of the product could be compared (soft edge pixels are left out)
"""
import cv2
import numpy as np
from PIL import Image

MAX_MEAN, PIXEL_LIMIT, MAX_BAD_PCT, MIN_COVERED = 2.0, 12, 0.5, 0.70


def check(finished, photo, alpha, bbox, box):
    """finished: the output as RGB. photo: the loaded original. box: where the product should be."""
    H, W = finished.shape[:2]
    x0, y0, x1, y1 = bbox
    h, w = alpha.shape

    # The product again, straight from the original photo.
    ph, pw = photo.shape[:2]
    source = cv2.copyMakeBorder(photo[max(y0, 0):y1, max(x0, 0):x1], max(-y0, 0), max(y1 - ph, 0),
                                max(-x0, 0), max(x1 - pw, 0), cv2.BORDER_REPLICATE)

    # Resize it to the expected place.
    s = box.scale
    left, top = int(np.ceil(box.x)), int(np.ceil(box.y))
    right, bottom = int(box.x + w * s), int(box.y + h * s)
    if left < 0 or top < 0 or right > W or bottom > H:
        return {"result": "FAIL", "reason": "product runs outside the picture"}
    part = ((left - box.x) / s, (top - box.y) / s, min((right - box.x) / s, w), min((bottom - box.y) / s, h))
    size = (right - left, bottom - top)
    want = np.asarray(Image.fromarray(source).resize(size, Image.Resampling.LANCZOS, box=part), np.int16)
    a = np.asarray(Image.fromarray(alpha).resize(size, Image.Resampling.LANCZOS, box=part))

    # Compare inside the product only.
    inside = a >= 250
    covered = inside.sum() / max((a >= 128).sum(), 1)
    if covered < MIN_COVERED:
        return {"result": "FAIL", "reason": f"only {covered:.0%} of the product could be compared"}
    diff = np.abs(finished[top:bottom, left:right].astype(np.int16) - want)[inside]
    mean = float(diff.mean())
    bad = float((diff.max(axis=1) > PIXEL_LIMIT).mean() * 100)
    ok = mean <= MAX_MEAN and bad < MAX_BAD_PCT
    return {"result": "PASS" if ok else "FAIL", "mean_diff": round(mean, 3), "max_diff": int(diff.max()),
            "pct_over_12": round(bad, 4), "pixels_checked": int(inside.sum()),
            "product_covered_pct": round(float(covered) * 100, 1)}
