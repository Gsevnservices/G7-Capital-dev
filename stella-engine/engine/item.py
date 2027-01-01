"""ITEM: what the product photo itself tells us. Measured from the cut-out only, nothing is changed.

  shape        tall, square, wide or flat: decides the size on screen
  view         how far from above it was photographed: decides how the table is seen
  base         where the item really touches the ground (a mug's body, not its handle)
  light        which side of the item is brighter
  close-ups    the two parts to show from near, always with some outline so the item is recognisable
  usable zoom  how far the SHARPEST part of the photo can be enlarged before it looks soft
  hook         where a garment's hanger hangs from, if there is one
"""
import cv2
import numpy as np

from .cutout import PAD

MAX_ZOOM = 1.6                              # never enlarge a photo more than this
SOFT = 2.6                                  # an edge blurred more than this, in screen pixels, looks soft
LUMA = np.float32([0.2126, 0.7152, 0.0722])
WINDOW = (0, 0, 1080, 1230)                 # the part of the screen that shows a close-up: left, top, right, bottom
MIN_WIDTH = 0.45                            # a close-up shows at least this much of the item's width
MIN_SHARP = 0.6                             # and at least this share of what can be measured in it is in focus
APART = 250                                 # the two close-ups are at least this far apart, in screen pixels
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
    """(edge blur of the clearest printed lines in one part of the photo, True if it is only smooth shading), or None."""
    calm = cv2.GaussianBlur(rgb.astype(np.float32) @ LUMA, (0, 0), 1.0)
    steep = np.hypot(cv2.Sobel(calm, cv2.CV_32F, 1, 0, scale=1 / 8), cv2.Sobel(calm, cv2.CV_32F, 0, 1, scale=1 / 8))
    jump, wider = (cv2.dilate(calm, np.ones((n, n), np.uint8)) - cv2.erode(calm, np.ones((n, n), np.uint8)) for n in (21, 41))
    inside = cv2.erode(alpha, np.ones((31, 31), np.uint8)) >= 250
    if inside.sum() < 1000:
        return None
    best = inside & (steep >= np.percentile(steep[inside], 99))
    if np.median(jump[best]) < 18:
        return None
    width = np.median(jump[best] / (np.maximum(steep[best], 1e-3) * np.sqrt(2 * np.pi)))
    # An edge is over within a few pixels, however blurred. Shading keeps getting darker over a longer distance.
    shading = np.median(wider[best] / jump[best]) >= 1.4
    return float(np.sqrt(max(width ** 2 - 1.0, 0.01))), bool(shading)      # the smoothing added above is taken away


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


def focus_map(cut):
    """Edge blur of every part of the item, in photo pixels: (grid, shading, row borders, column borders).
    NaN = plain, nothing to measure. shading = only a soft change of light there, which says little about focus."""
    h, w = cut.alpha.shape
    step = max(h, w) / 12
    ys, xs = (np.linspace(0, n, max(round(n / step), 1) + 1).astype(int) for n in (h, w))
    grid = [[_inner_blur(cut.rgb[a:b, c:d], cut.alpha[a:b, c:d]) for c, d in zip(xs, xs[1:])] for a, b in zip(ys, ys[1:])]
    return (np.array([[np.nan if v is None else v[0] for v in row] for row in grid], np.float32),
            np.array([[v is not None and v[1] for v in row] for row in grid]), ys, xs)


def edge_blur(cut):
    """Blur of the item's SHARPEST region: the average of its best 20% of parts. The outline is often soft even in a
    good photo, because only one distance is in focus, so it is used only when nothing inside can be measured."""
    grid = focus_map(cut)[0]
    found = np.sort(grid[np.isfinite(grid)])
    return float(found[: max(round(0.2 * len(found)), 1)].mean()) if len(found) >= 3 else _rim_blur(cut)


def _ball(body, grey):
    """For a round outline: True for a ball, False for a plate from above.

    A ball gets steadily darker toward its edge and has no ring. A plate has a rim, which is a ring around its
    middle, or it is flat and equally bright all over.
    """
    ys, xs = np.where(body)
    cx, cy, r = xs.mean(), ys.mean(), (np.ptp(xs) + np.ptp(ys) + 2) / 4
    turn, far = np.linspace(0, 2 * np.pi, 240, endpoint=False), np.linspace(0, 0.95, 96)
    px, py = cx + r * far[:, None] * np.cos(turn), cy + r * far[:, None] * np.sin(turn)
    light = cv2.remap(grey, px.astype(np.float32), py.astype(np.float32), cv2.INTER_LINEAR)
    # A ring changes the brightness at the same distance all the way round; a print or a stripe does not.
    ring = float(np.abs(np.median(light[4:] - light[:-4], axis=1))[25:].max())
    level = np.median(light, axis=1)
    fall = 1 - float(level[84:].mean() / max(level[:48].mean(), 1))
    return ring < 7 and fall > 0.12


def _box_top(body, grey):
    """True for a box whose top can be seen, also when it is turned a little.

    Its outline has only straight edges: two upright sides, and above them the far edges of the top. The near edges of
    the top cross the item, and there the brightness changes, because the top and the front face the light differently.
    """
    found, _ = cv2.findContours(body, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    hull = cv2.convexHull(max(found, key=cv2.contourArea))
    size = float(np.sqrt(body.sum()))
    pts = cv2.approxPolyDP(hull, 0.022 * size, True)[:, 0].astype(np.float32)
    if not 5 <= len(pts) <= 8:
        return False
    flat = np.zeros_like(body)
    cv2.fillPoly(flat, [pts.round().astype(np.int32)], 1)
    if (flat & body).sum() / (flat | body).sum() < 0.965:
        return False
    top, bottom = pts[:, 1].min(), pts[:, 1].max()
    middle, tall = pts[:, 0].mean(), bottom - top
    ends = []                                                              # upper end of the left and right upright side
    for side in (-1, 1):
        best = None
        for p, q in zip(pts, np.roll(pts, -1, axis=0)):
            dx, dy = np.abs(p - q)
            if (p[0] + q[0] - 2 * middle) * side > 0 and dx < 0.3 * dy and dy > 0.2 * tall and (best is None or dy > best[0]):
                best = (dy, min(p, q, key=lambda v: v[1]))
        if best is None:
            return False
        ends.append(best[1])
    left, right = ends
    line = lambda x: left[1] + (right[1] - left[1]) * (x - left[0]) / max(right[0] - left[0], 1)    # noqa: E731
    far = sorted((p for p in pts if left[0] < p[0] < right[0] and p[1] < line(p[0]) - 0.02 * tall), key=lambda p: p[0])
    if not 1 <= len(far) <= 2 or max(line(p[0]) - p[1] for p in far) < 0.06 * tall:
        return False
    # The near edges of the top: opposite the far corner, or for two far corners simply across.
    near = [(left, left + right - far[0]), (left + right - far[0], right)] if len(far) == 1 else [(left, right)]
    p, q = max(near, key=lambda e: abs(e[0][0] - e[1][0]))
    if q[0] - p[0] < 0.25 * (right[0] - left[0]):
        return False
    x = np.arange(int(p[0] + 0.08 * (q[0] - p[0])), int(q[0] - 0.08 * (q[0] - p[0])))
    y = p[1] + (q[1] - p[1]) * (x - p[0]) / (q[0] - p[0])
    n, rows = max(int(0.03 * tall), 4), body.shape[0]
    band = lambda a: np.mean([grey[np.clip(y + a + i, 0, rows - 1).astype(int), x] for i in range(n)], axis=0)    # noqa: E731
    for shift in np.linspace(-0.03, 0.10, 14) * tall:                       # the camera's perspective moves that edge a little
        step = band(shift - n - 3) - band(shift + 3)
        if abs(np.median(step)) >= 6 and (np.sign(step) == np.sign(np.median(step))).mean() >= 0.75:
            return True
    return False


def find_hook(alpha):
    """The hook of a hanger: a thin wire above a much wider garment. Returns {x, y, r}, or None.

    x, y = where the hook hangs from, r = a fitting size for the peg that holds it; in cut-out pixels.
    """
    solid = alpha >= 128
    left, right = _row_ends(solid)
    rows = np.where(left >= 0)[0]
    full = np.ptp(np.where(solid.any(axis=0))[0]) + 1
    body = rows[np.argmax((right - left)[rows] > 0.25 * full)]              # first row of the garment itself
    above = solid[rows[0]:body]
    if len(above) < 0.04 * len(rows) or np.median(above.sum(axis=1)) > 0.06 * full:
        return None
    high = above[: max(len(above) // 12, 2)]
    return {"x": round(float(np.where(high.any(axis=0))[0].mean()), 1), "y": int(rows[0]), "r": round(float(0.013 * full), 1)}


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
    box = False
    if disc and bh > 0.93 * bw and not hangs and _ball(body, grey):
        disc, angle, how = False, 8.0, "a ball looks the same from everywhere, so a low camera is assumed"
    elif hangs:
        angle, how = 0.0, "hanging item"
    elif disc:
        angle, how = float(np.degrees(np.arcsin(min(bh / bw, 1)))), "the whole outline is an oval"
    elif _box_top(body, grey):
        box, angle, how = True, 22.0, "a box with its top showing: a normal angle for that is assumed"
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
    s = 0.03 if box and _bottom_ellipse(body) == 3.0 else max(np.sin(np.radians(angle)), 0.03)              # a box stands on a straight front edge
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
            "edge_blur_px": blur and round(blur, 2), "usable_zoom": round(usable, 2), "hangs": bool(hangs), "hook": find_hook(cut.alpha) if hangs else None}


def close_ups(cut, facts):
    """Two different close-ups, each showing at least 45% of the item's width AND part of its outline, and
    aimed at a part of the photo that is in focus.

    Returns [{x, y, zoom, ...}] (x, y = centre in the cut-out), or [] when the photo is too soft to enlarge, or in focus
    in one small part only, so that both close-ups would look the same.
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

    grid, shading, gy, gx = focus_map(cut)
    grid[shading] = np.nan
    focus = np.full(size[::-1], np.nan, np.float32)
    for i, (a, b) in enumerate(zip(gy, gy[1:])):
        for j, (c, d) in enumerate(zip(gx, gx[1:])):
            focus[int(a * k):int(b * k) + 1, int(c * k):int(d * k) + 1] = grid[i, j]

    zoom = first_zoom = min(facts["usable_zoom"], MAX_ZOOM, win_w / (MIN_WIDTH * facts["width_px"]))
    while True:
        rw, rh = win_w / zoom * k, win_h / zoom * k
        crisp = solid & (focus * zoom <= SOFT * 1.3)                       # in focus at this size on screen
        blurred = solid & (focus * zoom > SOFT * 1.3)
        fine = np.where(blurred, 0, detail)
        options = []
        lowest = max(facts["base_y"] * k - 0.38 * rh, size[1] / 2)         # little empty space under the base
        for cy in np.linspace(0, lowest, 33):
            for cx in np.linspace(0, size[0], 33):
                a, b, c, d = (int(round(v)) for v in (cx - rw / 2, cx + rw / 2, cy - rh / 2, cy + rh / 2))
                part = np.s_[max(c, 0):max(d, 0), max(a, 0):max(b, 0)]
                seen = solid[part]
                if not seen.any():
                    continue
                share, wide = seen.sum() / (rw * rh), (np.ptp(np.where(seen.any(axis=0))[0]) + 1) / item_w
                edge = line[part].sum() / min(rw, rh)
                sharp = crisp[part].sum() / max(crisp[part].sum() + blurred[part].sum(), 1)
                if wide >= MIN_WIDTH + 0.02 and edge >= 0.5 and 0.40 <= share <= 0.95 and sharp >= MIN_SHARP and crisp[part].sum() >= 0.08 * rw * rh:
                    options.append((cx / k, cy / k, float(fine[part].sum() / (rw * rh)) * min(share / 0.6, 1) * sharp, wide, edge, share, sharp))
        if len(options) >= 2 or zoom < 0.6 * first_zoom:                   # further back it is no close-up any more
            break
        zoom *= 0.94                                                       # step back until the outline comes into view
    if len(options) < 2:
        return []
    o = np.array(options)
    first = o[o[:, 2].argmax()]
    far = np.hypot((o[:, 0] - first[0]) / w, (o[:, 1] - first[1]) / h)
    o, far = (v[np.hypot(o[:, 0] - first[0], o[:, 1] - first[1]) * zoom >= APART] for v in (o, far))
    if not len(o):
        return []
    second = o[(np.sqrt(np.maximum(o[:, 2], 1e-3) / max(first[2], 1e-3)) * far).argmax()]
    return [{"x": round(float(p[0]), 1), "y": round(float(p[1]), 1), "zoom": round(zoom, 3), "item_width_shown_pct": round(float(p[3]) * 100, 1),
             "outline_in_view": round(float(p[4]), 2), "filled_pct": round(float(p[5]) * 100, 1), "in_focus_pct": round(float(p[6]) * 100, 1)} for p in (first, second)]
