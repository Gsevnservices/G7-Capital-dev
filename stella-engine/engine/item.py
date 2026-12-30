"""ITEM: what the product photo itself tells us. Measured from the cut-out only, nothing is changed.

  shape        tall, square, wide or flat: decides the size on screen
  view         how far from above it was photographed: decides how the table is seen
  base         where the item really touches the ground (a mug's body, not its handle)
  light        which side of the item is brighter
  close-ups    the two parts to show from near, always with some outline so the item is recognisable
  usable zoom  how far the photo can be enlarged before it looks soft
"""
import cv2
import numpy as np

from .cutout import PAD

MAX_ZOOM = 1.6                              # never enlarge a photo more than this
SOFT = 2.6                                  # an edge blurred more than this, in screen pixels, looks soft
LUMA = np.float32([0.2126, 0.7152, 0.0722])
WINDOW = (0, 0, 1080, 1230)                 # the part of the screen that shows a close-up: left, top, right, bottom
MIN_WIDTH = 0.45                            # a close-up shows at least this much of the item's width
WORK = 640                                  # outline work is done at this size


def _outline(alpha):
    """(outline without handles, scale). Handles and straps are thin, so a wide brush removes them."""
    k = WORK / max(alpha.shape)
    size = (round(alpha.shape[1] * k), round(alpha.shape[0] * k))
    whole = (cv2.resize(alpha, size, interpolation=cv2.INTER_AREA) >= 128).astype(np.uint8)
    filled = whole.copy()
    found, _ = cv2.findContours(whole, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    cv2.drawContours(filled, found, -1, 1, -1)                            # a handle's opening must not split the item
    ys, xs = np.where(whole)
    d = int(0.24 * min(np.ptp(ys), np.ptp(xs))) | 1
    core = cv2.morphologyEx(cv2.copyMakeBorder(whole, d, d, d, d, cv2.BORDER_CONSTANT), cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (d, d)))[d:-d, d:-d]
    n, labels, stats, _ = cv2.connectedComponentsWithStats(core)
    if n < 2:
        return whole, k
    core = (labels == 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))).astype(np.uint8)
    near = cv2.dilate(core, np.ones((2 * max(d // 14, 1) + 1,) * 2, np.uint8))  # give the corners back
    return whole & near, k


def _row_ends(body):
    """Left and right end of every row (-1 where empty)."""
    any_ = body.any(axis=1)
    left = np.where(any_, body.argmax(axis=1), -1)
    right = np.where(any_, body.shape[1] - 1 - body[:, ::-1].argmax(axis=1), -1)
    return left, right


def _arc_error(edge, cx, cy, a, b, up):
    """How far the outline is from half an ellipse, as a share of its half width."""
    x = np.arange(int(cx - 0.94 * a), int(cx + 0.94 * a) + 1)
    x = x[(x >= 0) & (x < len(edge))]
    want = cy + (-1 if up else 1) * b * np.sqrt(np.clip(1 - ((x - cx) / a) ** 2, 0, 1))
    return float(np.sqrt(np.mean((edge[x] - want) ** 2)) / a)


def _top_ellipse(body, grey):
    """The opening of a cup or the top of a cake: its far edge is on the outline, its near edge crosses the
    item. Returns the angle, or None. A dome has no near edge, so it is not mistaken for an opening."""
    left, right = _row_ends(body)
    rows = np.where(left >= 0)[0]
    top, bottom = rows[0], rows[-1]
    edge = np.where(body.any(axis=0), body.argmax(axis=0), bottom).astype(np.float32)
    steep = np.hypot(cv2.Sobel(grey, cv2.CV_32F, 1, 0), cv2.Sobel(grey, cv2.CV_32F, 0, 1))
    inner = cv2.erode(body, np.ones((9, 9), np.uint8)) > 0
    usual = np.median(steep[inner]) + 1.0
    best = (0, None)
    for b in range(max(int(0.02 * (bottom - top)), 3), int(0.75 * (bottom - top))):
        row = min(top + b, bottom)
        a, cx = (right[row] - left[row]) / 2, (right[row] + left[row]) / 2
        if a < 10 or b > 0.98 * a or _arc_error(edge, cx, top + b, a, b, True) > 0.035:
            continue
        t = np.linspace(0.12 * np.pi, 0.88 * np.pi, 90)                    # the near edge of the opening
        strength = 0
        for grow in (0.94, 1.0, 1.06):                                     # lenses and thick rims bend it a little
            x, y = (cx + a * np.cos(t)).astype(int), (top + b + b * grow * np.sin(t)).astype(int)
            ok = (y < body.shape[0] - 1) & (y > 0) & (x >= 0) & (x < body.shape[1])
            strength = max(strength, float(np.median(np.where(inner[y[ok], x[ok]], steep[y[ok], x[ok]], 0))) / usual)
        if strength > best[0]:
            best = (strength, float(np.degrees(np.arcsin(min(b / a, 1)))))
    return best[1] if best[0] >= 2.5 else None


def _bottom_ellipse(body):
    """Angle from the curve of the base, for items with straight sides. None if the sides slope."""
    left, right = _row_ends(body)
    rows = np.where(left >= 0)[0]
    bottom, tall = rows[-1], rows[-1] - rows[0]
    edge = np.where(body.any(axis=0), body.shape[0] - 1 - body[::-1].argmax(axis=0), 0).astype(np.float32)
    wide = lambda up: right[bottom - up] - left[bottom - up]                # noqa: E731
    if wide(max(int(0.012 * tall), 2)) > 0.86 * wide(min(int(0.10 * tall), tall)):
        return 3.0                                                         # a straight line on the ground: seen from the side
    best = (0.03, None)
    for b in range(3, int(0.35 * tall)):
        a, cx = wide(b) / 2, (right[bottom - b] + left[bottom - b]) / 2
        above = wide(min(2 * b, tall)) / 2
        if a < 10 or b > 0.98 * a or abs(above / a - 1) > 0.05:
            continue
        err = _arc_error(edge, cx, bottom - b, a, b, False)
        if err < best[0]:
            best = (err, float(np.degrees(np.arcsin(b / a))))
    return best[1]


def _inner_blur(rgb, alpha):
    """Edge blur of the clearest printed lines in one part of the photo, or None."""
    calm = cv2.GaussianBlur(rgb.astype(np.float32) @ LUMA, (0, 0), 1.0)
    steep = np.hypot(cv2.Sobel(calm, cv2.CV_32F, 1, 0, scale=1 / 8), cv2.Sobel(calm, cv2.CV_32F, 0, 1, scale=1 / 8))
    box = np.ones((21, 21), np.uint8)
    jump = cv2.dilate(calm, box) - cv2.erode(calm, box)
    inside = cv2.erode(alpha, np.ones((31, 31), np.uint8)) >= 250
    if inside.sum() < 1000:
        return None
    best = inside & (steep >= np.percentile(steep[inside], 99))
    if np.median(jump[best]) < 18:
        return None
    width = np.median(jump[best] / (np.maximum(steep[best], 1e-3) * np.sqrt(2 * np.pi)))
    return float(np.sqrt(max(width ** 2 - 1.0, 0.01)))                     # take away the smoothing added above


def _rim_blur(cut):
    """Blur measured straight across the outline, where a sharp photo always has a crisp edge."""
    grey = cut.rgb.astype(np.float32) @ LUMA
    m = (cut.alpha >= 128).astype(np.uint8)
    line = max(cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0], key=len)[:, 0]
    away = cv2.GaussianBlur(cv2.distanceTransform(1 - m, cv2.DIST_L2, 5) - cv2.distanceTransform(m, cv2.DIST_L2, 5), (0, 0), 3)
    gx, gy = cv2.Sobel(away, cv2.CV_32F, 1, 0), cv2.Sobel(away, cv2.CV_32F, 0, 1)
    t, across, out = np.arange(-9, 10), np.arange(-6, 7), []
    for x, y in line[:: max(len(line) // 60, 1)]:
        n = np.array([gx[y, x], gy[y, x]])
        n = n / (np.linalg.norm(n) + 1e-6)
        px, py = x + n[0] * t[None] - n[1] * across[:, None], y + n[1] * t[None] + n[0] * across[:, None]
        cut_ = cv2.remap(grey, px.astype(np.float32), py.astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE).mean(axis=0)
        step = np.abs(np.diff(cut_))
        k = int(step.argmax())
        jump = abs(cut_[min(k + 6, 18)] - cut_[max(k - 5, 0)])
        if jump >= 12:
            out.append(jump / (step.max() * np.sqrt(2 * np.pi)))
    return float(np.percentile(out, 25)) if len(out) >= 8 else None


def edge_blur(cut):
    """How blurred the sharper parts of the photo are, in photo pixels. None if nothing can be measured."""
    h, w = cut.alpha.shape
    ys, xs = np.linspace(0, h, 5).astype(int), np.linspace(0, w, 5).astype(int)
    tiles = [_inner_blur(cut.rgb[a:b, c:d], cut.alpha[a:b, c:d]) for a, b in zip(ys, ys[1:]) for c, d in zip(xs, xs[1:])]
    tiles = [v for v in tiles if v is not None]
    found = [v for v in (float(np.percentile(tiles, 25)) if len(tiles) >= 3 else None, _rim_blur(cut)) if v is not None]
    return min(found) if found else None


def lit_side(cut, body, k):
    """(-1 left or 1 right, how much brighter that side is). Below any opening, where the outside shows."""
    small = cv2.resize(cut.rgb, body.shape[::-1], interpolation=cv2.INTER_AREA).astype(np.float32) @ LUMA
    rows = np.where(body.any(axis=1))[0]
    y0 = int(rows[0] + 0.5 * np.ptp(rows))
    part = cv2.erode(body, np.ones((9, 9), np.uint8)).astype(bool)
    part[:y0] = False
    xs = np.where(part.any(axis=0))[0]
    if len(xs) < 12:
        return -1, 0.0
    a, b = np.percentile(xs, (33, 67))
    x = np.arange(body.shape[1])[None]
    l, r = (float(np.log(small[part & side] + 8).mean()) for side in (x < a, x > b))
    return (1 if r - l > 0.08 else -1), round(abs(l - r), 3)               # no clear answer: from the left, as approved


def analyse(cut, hangs=False):
    """Everything above, as plain numbers for the job file and verify.json."""
    w, h = cut.content
    body, k = _outline(cut.alpha)
    grey = cv2.GaussianBlur(cv2.resize(cut.rgb, body.shape[::-1], interpolation=cv2.INTER_AREA).astype(np.float32) @ LUMA, (0, 0), 1.2)
    found, _ = cv2.findContours(body, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    line = max(found, key=cv2.contourArea)
    (cx, cy), (d1, d2), turn = cv2.fitEllipse(line)
    oval = np.zeros_like(body)
    cv2.ellipse(oval, ((cx, cy), (d1, d2), turn), 1, -1)
    same = float((oval & body).sum() / (oval | body).sum())
    ys, xs = np.where(body)
    bw, bh = np.ptp(xs) + 1, np.ptp(ys) + 1

    disc = same > 0.975 and bh <= 1.04 * bw                                # the whole item is one oval: a plate or tray
    top = bottom = None
    if hangs:
        angle, how = 0.0, "hanging item"
    elif disc:
        angle, how = float(np.degrees(np.arcsin(min(bh / bw, 1)))), "the whole outline is an oval"
    else:
        top, bottom = _top_ellipse(body, grey), _bottom_ellipse(body)
        if top is not None and bottom == 3.0 and top > 10:                 # a straight base cannot belong to a round
            top = None                                                     # opening: that curve is a rounded top (a loaf)
        if top is not None:
            angle, how = top, "oval at the top"
        elif bottom is not None:
            angle, how = bottom, "curve of the base"
        else:
            angle, how = 15.0, "not clear, so a normal phone angle is assumed"
    view = "side" if angle < 10 else "slightly above" if angle <= 35 else "top-down"

    ratio = h / w
    shape = "flat" if (disc and view != "side") or ratio < 0.35 else "tall" if ratio > 1.3 else "wide" if ratio < 0.8 else "square"

    # Base: the lowest row of the body, and how wide the part on the ground is. Seen from above the ground
    # part is an oval, so its widest place is a little higher than its lowest point.
    left, right = _row_ends(body)
    low = int(np.where(left >= 0)[0][-1])
    s = max(np.sin(np.radians(angle)), 0.03)
    up = 1
    while up < 0.45 * bh and (right[low - up] - left[low - up]) / 2 * s > up:
        up += 1
    up = min(up, int(0.45 * bh))
    ends = (left[low - up] / k, right[low - up] / k)
    # The exact lowest row, at full size, within the body's own columns.
    columns = (cut.alpha[:, max(int(ends[0]), 0):int(ends[1]) + 2] >= 128).any(axis=1)
    base_y = int(np.where(columns)[0][-1]) + 1

    blur = edge_blur(cut)
    usable = 1.2 if blur is None else float(np.clip(SOFT / blur, 0.5, MAX_ZOOM))
    side, stronger = lit_side(cut, body, k)
    return {"width_px": w, "height_px": h, "height_to_width": round(ratio, 3), "shape": shape,
            "view": view, "view_angle_deg": round(angle, 1), "view_from": how,
            "angle_top_oval": top and round(top, 1), "angle_base_curve": bottom and round(bottom, 1),
            "base_y": base_y, "base_x": [round(float(e), 1) for e in ends], "base_depth": round(up / k, 1),
            "body_x": [round(float(xs.min() / k), 1), round(float((xs.max() + 1) / k), 1)],
            "light_from": "left" if side < 0 else "right", "light_difference": stronger,
            "edge_blur_px": blur and round(blur, 2), "usable_zoom": round(usable, 2), "hangs": bool(hangs)}


def close_ups(cut, facts):
    """Two different close-ups, each showing at least 45% of the item's width AND part of its outline.

    Returns [{x, y, zoom, ...}] (x, y = centre in the cut-out), or [] when the photo is too soft to enlarge.
    """
    if facts["usable_zoom"] < 1.2:
        return []
    win_w, win_h = WINDOW[2] - WINDOW[0], WINDOW[3] - WINDOW[1]
    h, w = cut.alpha.shape
    k = 200 / max(h, w)                                                    # candidates are judged on a small copy
    size = (round(w * k), round(h * k))
    solid = cv2.resize(cut.alpha, size, interpolation=cv2.INTER_AREA) >= 128
    grey = cv2.GaussianBlur(cut.rgb.astype(np.float32) @ LUMA, (0, 0), 1.2)
    sigma = max(min(h, w) / 60, 3)
    spread = np.sqrt(np.clip(cv2.GaussianBlur(grey * grey, (0, 0), sigma) - cv2.GaussianBlur(grey, (0, 0), sigma) ** 2, 0, None))
    inner = cv2.erode(cut.alpha, np.ones((2 * int(sigma) + 1,) * 2, np.uint8))     # the outline itself is not "detail"
    detail = cv2.resize(np.where(inner >= 250, spread, 0).astype(np.float32), size, interpolation=cv2.INTER_AREA)
    line = solid & (cv2.erode(solid.astype(np.uint8), np.ones((3, 3), np.uint8)) == 0)
    item_w = np.ptp(np.where(solid.any(axis=0))[0]) + 1

    zoom = min(facts["usable_zoom"], MAX_ZOOM, win_w / (MIN_WIDTH * facts["width_px"]))
    while True:
        rw, rh = win_w / zoom * k, win_h / zoom * k
        options = []
        for cy in np.linspace(0, size[1], 33):
            for cx in np.linspace(0, size[0], 33):
                a, b, c, d = (int(round(v)) for v in (cx - rw / 2, cx + rw / 2, cy - rh / 2, cy + rh / 2))
                part = np.s_[max(c, 0):max(d, 0), max(a, 0):max(b, 0)]
                seen = solid[part]
                if not seen.any():
                    continue
                share, wide = seen.sum() / (rw * rh), (np.ptp(np.where(seen.any(axis=0))[0]) + 1) / item_w
                edge = line[part].sum() / min(rw, rh)
                if wide >= MIN_WIDTH + 0.02 and edge >= 0.5 and 0.35 <= share <= 0.95:
                    options.append((cx / k, cy / k, float(detail[part].sum() / (rw * rh)) * min(share / 0.6, 1), wide, edge, share))
        if len(options) >= 2 or zoom < 0.2:
            break
        zoom *= 0.94                                                       # step back until the outline comes into view
    if len(options) < 2:
        return []
    o = np.array(options)
    first = o[o[:, 2].argmax()]
    far = np.hypot((o[:, 0] - first[0]) / w, (o[:, 1] - first[1]) / h)
    second = o[(np.sqrt(np.maximum(o[:, 2], 1e-3) / max(first[2], 1e-3)) * far).argmax()]
    return [{"x": round(float(p[0]), 1), "y": round(float(p[1]), 1), "zoom": round(zoom, 3), "item_width_shown_pct": round(float(p[3]) * 100, 1),
             "outline_in_view": round(float(p[4]), 2), "filled_pct": round(float(p[5]) * 100, 1)} for p in (first, second)]
