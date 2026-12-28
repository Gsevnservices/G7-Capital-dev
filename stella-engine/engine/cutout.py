"""CUT OUT: find the product in the photo and lift it off, without changing its pixels.

The AI model only decides WHICH pixels belong to the product. The colours always
come straight from the shop's own photo.
"""
import os
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

# Keep the downloaded model inside stella-engine/models (gitignored).
os.environ.setdefault("U2NET_HOME", str(Path(__file__).resolve().parent.parent / "models"))
MODEL = "isnet-general-use"
PAD = 8            # spare pixels around the product, so resizing never trims its edge


@dataclass
class Cutout:
    rgb: np.ndarray          # original photo pixels, cropped around the product
    alpha: np.ndarray        # 255 = product, 0 = not product, in between = soft edge
    bbox: tuple              # where that crop sits in the loaded photo: x0, y0, x1, y1
    warnings: list = field(default_factory=list)

    @property
    def content(self):
        """Size of the product itself, without the spare padding: width, height."""
        h, w = self.alpha.shape
        return w - 2 * PAD, h - 2 * PAD

    def base_span(self):
        """Left and right edge of the part that touches the ground (bottom 4%)."""
        h = self.alpha.shape[0]
        rows = self.alpha[int(h - PAD - 0.04 * h):h - PAD]
        cols = np.where((rows > 128).any(axis=0))[0]
        return (int(cols[0]), int(cols[-1])) if len(cols) else (PAD, self.alpha.shape[1] - PAD)


def new_session():
    """Load the cut-out model once; it is reused for every photo."""
    from rembg import new_session as make
    return make(MODEL, providers=["CPUExecutionProvider"])


def clean_mask(raw):
    """Turn the model's rough mask into: solid inside, clean outside, soft 1-2px edge."""
    solid = (cv2.GaussianBlur(raw, (0, 0), 1.5) > 127).astype(np.uint8)

    # Remove small specks: keep only pieces at least 3% as big as the main one.
    n, labels, stats, _ = cv2.connectedComponentsWithStats(solid, connectivity=8)
    if n < 2:
        return np.zeros_like(raw)
    areas = stats[:, cv2.CC_STAT_AREA].copy()
    areas[0] = 0
    solid = (areas >= 0.03 * areas.max())[labels].astype(np.uint8)

    # Fill gaps inside the product where the model was merely unsure, or that are tiny; else
    # the new background would show through the product. In a real gap (inside a cup handle)
    # the model is certain: it scores near 0 there, against about 110 for its own mistakes.
    n, labels, stats, _ = cv2.connectedComponentsWithStats(1 - solid, connectivity=4)
    score = np.bincount(labels.ravel(), raw.ravel(), n) / np.maximum(stats[:, cv2.CC_STAT_AREA], 1)
    x, y, w, h = stats[:, 0], stats[:, 1], stats[:, 2], stats[:, 3]
    enclosed = (x > 0) & (y > 0) & (x + w < raw.shape[1]) & (y + h < raw.shape[0])
    holes = enclosed & ((score >= 40) | (stats[:, cv2.CC_STAT_AREA] < 0.0005 * solid.sum()))
    holes[0] = False                             # label 0 is the product itself
    solid[holes[labels]] = 1

    # Step in slightly so no old background shows, then soften just the edge.
    solid = cv2.erode(solid, np.ones((3, 3), np.uint8), borderValue=1)
    return cv2.GaussianBlur(solid * 255, (5, 5), 1.0)


def crop_padded(arr, bbox, fill_edge):
    """Crop, adding padding where the box runs past the photo's edge."""
    x0, y0, x1, y1 = bbox
    h, w = arr.shape[:2]
    part = arr[max(y0, 0):min(y1, h), max(x0, 0):min(x1, w)]
    edges = (max(-y0, 0), max(y1 - h, 0), max(-x0, 0), max(x1 - w, 0))
    mode = cv2.BORDER_REPLICATE if fill_edge else cv2.BORDER_CONSTANT
    return cv2.copyMakeBorder(part, *edges, mode, value=0)


def make_cutout(photo, session):
    """Photo array -> Cutout. Raises ValueError if no product is found."""
    from rembg import remove
    raw = np.array(remove(Image.fromarray(photo), session=session, only_mask=True).convert("L"))
    alpha = clean_mask(raw)
    ys, xs = np.where(alpha > 0)
    share = (alpha > 128).mean()
    if share < 0.01:
        raise ValueError("no clear product found in this photo")

    # Things a person should look at. The fidelity check cannot see these.
    warnings = []
    h, w = alpha.shape
    if xs.min() == 0 or ys.min() == 0 or xs.max() == w - 1 or ys.max() == h - 1:
        warnings.append("product touches the edge of the photo, part of it may be missing")
    if share < 0.06:
        warnings.append("product is small in the photo, take it from closer")
    unsure = ((raw > 40) & (raw < 215)).sum() / max((alpha > 128).sum(), 1)
    if unsure > 0.10:
        warnings.append("the cut-out was unsure in places, check the product's outline")

    bbox = (int(xs.min()) - PAD, int(ys.min()) - PAD, int(xs.max()) + 1 + PAD, int(ys.max()) + 1 + PAD)
    return Cutout(crop_padded(photo, bbox, True), crop_padded(alpha, bbox, False), bbox, warnings)
