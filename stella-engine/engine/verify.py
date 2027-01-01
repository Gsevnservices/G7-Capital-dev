"""FIDELITY CHECK: is the product in the finished file the same as in the shop's photo?

check() is for pictures and check_video() for reel frames.

It does not trust the scene code. It takes the product again from the ORIGINAL photo,
resizes it by itself, and compares it with the finished file as saved on disk.

A picture passes with all of:
  - average difference of 2.0 or less (on a 0-255 scale)
  - fewer than 0.5% of product pixels differ by more than 12 (in any of red, green, blue)
  - at least 70% of the product could be compared (soft edge pixels are left out)

A reel frame passes with all of:
  - structure score (SSIM, on brightness) of 0.97 or more
  - no single area (121 x 121 pixels) differs by more than 2.5 brightness levels on average. The structure score
    is an average over the whole product, so on a large plain item it can miss damage in one place
  - average red, green and blue each within 3 of the photo
  - average hue change of 4 degrees or less
  - the same 70% rule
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


# ---------------------------------------------------------------------------------------
# REEL CHECK. Video compression removes fine camera grain, so an exact pixel match is the
# wrong question for a video. This asks: same shapes, same print, same colours?
# ---------------------------------------------------------------------------------------
MIN_SSIM, MAX_DRIFT, MAX_HUE = 0.97, 3.0, 4.0
AREA, MAX_AREA = 121, 2.5             # honest reels measure up to 1.4 here, a blurred patch 4.8 or more
MIN_FILLED = 0.25                    # a close-up must be at least this full of product


def _ssim(x, y, inside):
    """Average SSIM (1 = same structure) over the product, using product pixels only.

    Standard settings: 11x11 Gaussian window, sigma 1.5. Pixels outside the product get no
    weight, so the new background cannot raise or lower the score.
    """
    m = inside.astype(np.float64)

    def local(v):
        return cv2.GaussianBlur(v * m, (11, 11), 1.5)
    weight = np.maximum(cv2.GaussianBlur(m, (11, 11), 1.5), 1e-6)
    mx, my = local(x) / weight, local(y) / weight
    vx, vy = local(x * x) / weight - mx * mx, local(y * y) / weight - my * my
    cov = local(x * y) / weight - mx * my
    c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    score = (2 * mx * my + c1) * (2 * cov + c2) / ((mx * mx + my * my + c1) * (vx + vy + c2))
    return float(score[inside].mean())


def _worst_area(x, y, inside):
    """The largest average brightness difference in any one area of the product.

    Both pictures are smoothed a little first, so that video compression and fine grain do not count.
    """
    m = inside.astype(np.float32)
    weight = np.maximum(cv2.GaussianBlur(m, (0, 0), 2), 1e-3)
    diff = np.abs(cv2.GaussianBlur((x - y).astype(np.float32) * m, (0, 0), 2) / weight)
    full = cv2.boxFilter(m, -1, (AREA, AREA))
    mean = cv2.boxFilter(diff * m, -1, (AREA, AREA)) / np.maximum(full, 1e-3)
    return float(mean[inside & (full >= 0.6 * full.max())].max())     # areas that are mostly product


def _hue_shift(got, want):
    """Average hue change in degrees. Strong colours count more; grey has no hue to compare."""
    wheel = np.exp(2j * np.pi * np.arange(3) / 3)            # red, green, blue on the colour circle
    a, b = got @ wheel, want @ wheel
    return float(np.average(np.abs(np.degrees(np.angle(a * np.conj(b)))), weights=np.abs(b) + 1e-6))


def check_video(frame, photo, alpha, bbox, box, window=None):
    """Same inputs as check(), for one frame read back from the finished reel.

    window: for close-ups, the part of the screen (left, top, right, bottom) that shows the product. Only
    that crop is compared, with the same crop of the original at the same zoom.
    """
    H, W = frame.shape[:2]
    x0, y0, x1, y1 = bbox
    h, w = alpha.shape

    # The product again, straight from the original photo, resized to the expected place.
    ph, pw = photo.shape[:2]
    source = cv2.copyMakeBorder(photo[max(y0, 0):y1, max(x0, 0):x1], max(-y0, 0), max(y1 - ph, 0),
                                max(-x0, 0), max(x1 - pw, 0), cv2.BORDER_REPLICATE)
    s = box.scale
    left, top = int(np.ceil(box.x)), int(np.ceil(box.y))
    right, bottom = int(box.x + w * s), int(box.y + h * s)
    if window:
        left, top, right, bottom = max(left, window[0]), max(top, window[1]), min(right, window[2]), min(bottom, window[3])
    if left < 0 or top < 0 or right > W or bottom > H:
        return {"result": "FAIL", "reason": "product runs outside the picture"}
    part = ((left - box.x) / s, (top - box.y) / s, min((right - box.x) / s, w), min((bottom - box.y) / s, h))
    size = (right - left, bottom - top)
    want = np.asarray(Image.fromarray(source).resize(size, Image.Resampling.LANCZOS, box=part), np.float64)
    a = np.asarray(Image.fromarray(alpha).resize(size, Image.Resampling.LANCZOS, box=part))
    got = frame[top:bottom, left:right].astype(np.float64)

    inside = a >= 250
    covered = inside.sum() / max((a >= 128).sum(), 1)
    if covered < MIN_COVERED:
        return {"result": "FAIL", "reason": f"only {covered:.0%} of the product could be compared"}
    if window and inside.sum() < MIN_FILLED * (window[2] - window[0]) * (window[3] - window[1]):
        return {"result": "FAIL", "reason": "the close-up shows too little of the product"}

    luma = np.array([0.2126, 0.7152, 0.0722])                # brightness, HD video standard
    ssim = _ssim(got @ luma, want @ luma, inside)
    area = _worst_area(got @ luma, want @ luma, inside)
    drift = np.abs(got[inside].mean(axis=0) - want[inside].mean(axis=0))
    hue = _hue_shift(got[inside], want[inside])
    ok = ssim >= MIN_SSIM and area <= MAX_AREA and drift.max() <= MAX_DRIFT and hue <= MAX_HUE
    return {"result": "PASS" if ok else "FAIL", "ssim": round(ssim, 4), "worst_area": round(area, 2),
            "colour_drift_rgb": [round(float(d), 2) for d in drift], "hue_shift_deg": round(hue, 2),
            "product_covered_pct": round(float(covered) * 100, 1)}
