"""REEL: a 10-second silent vertical video, drawn frame by frame. No AI video.

0.0s  product on its scene, slow push-in, backdrop drifts slower than the product
1.5s  offer badge pops in
3.0s  product name and price pop in
8.0s  end card with the shop name
"""
import subprocess
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np

from . import scene, text
from .formats import fit_box

FPS, SECONDS = 30, 10
# Video quality (ffmpeg's CRF): lower is better and bigger. The second is used only when the
# reel fails its fidelity check at the first.
CRF = (20, 16)
BADGE_AT, PRICE_AT, END_AT, FADE = 1.5, 3.0, 8.0, 0.4


def start_position(cut, fmt, tpl):
    """Product position at 0s, and the fixed point it zooms around.

    Sized so the product still fits its area at the biggest zoom.
    """
    hang = tpl["surface"] == "wall"
    l, t, r, b = fmt.product
    anchor = ((l + r) / 2, (t + b) / 2 if hang else b)
    return fit_box(cut, fmt.product, hang).zoomed(1 / tpl["reel"]["zoom"], *anchor), anchor


def push_in(t, tpl):
    """Zoom at time t: starts at 1 and slows gently into the final zoom."""
    p = min(t / (END_AT + FADE), 1)
    return 1 + (tpl["reel"]["zoom"] - 1) * (1 - (1 - p) ** 2)


def box_at(t, start_box, anchor, tpl):
    """Exactly where the product is at time t. The fidelity check uses this too."""
    return start_box.zoomed(push_in(t, tpl), *anchor)


def pop(t, start):
    """0 before start, then grows quickly past full size and settles at 1."""
    p = (t - start) / 0.4
    if p <= 0:
        return 0.0
    if p >= 1:
        return 1.0
    return 1 + 2.2 * (p - 1) ** 3 + 1.2 * (p - 1) ** 2


def make_reel(path, fmt, tpl, shop, product, cut, start_box, anchor, crf):
    W, H = fmt.width, fmt.height
    far = scene.backdrop(tpl, W, H)
    near = scene.surface(tpl, cut, start_box, W, H)
    first = scene.still(tpl, cut, start_box, W, H)
    words = text.overlays(fmt, tpl, shop, product, first)
    ending = text.end_card(shop, W, H)
    dx, dy = tpl["reel"]["drift"]

    def frame(i):
        t = i / FPS
        fade = min(max((t - END_AT) / FADE, 0), 1)
        if fade >= 1:
            return ending.tobytes()
        p = t / (END_AT + FADE) - 0.5                      # -0.5 .. 0.5 across the shot
        m = np.array([[1, 0, dx * p - scene.MARGIN], [0, 1, dy * p - scene.MARGIN]], np.float32)
        canvas = cv2.warpAffine(far, m, (W, H), flags=cv2.INTER_LINEAR)
        z = push_in(t, tpl)
        m = np.array([[z, 0, anchor[0] * (1 - z)], [0, z, anchor[1] * (1 - z)]], np.float32)
        canvas = scene.merge(canvas, cv2.warpAffine(near, m, (W, H), flags=cv2.INTER_LINEAR,
                                                    borderMode=cv2.BORDER_REPLICATE))
        scene.place_product(canvas, cut, box_at(t, start_box, anchor, tpl))
        starts = {"shop": -1, "badge": BADGE_AT, "price": PRICE_AT}
        for what, patch, x, y in words:
            text.blit(canvas, patch, x, y, pop(t, starts[what]))
        if fade > 0:
            canvas = cv2.addWeighted(canvas, 1 - fade, ending, fade, 0)
        return canvas.tobytes()

    # Raw frames go straight into ffmpeg. The colour settings are the HD standard (bt709),
    # so phones show the same colours as the photo.
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-an",
           "-vf", "scale=out_color_matrix=bt709:out_range=tv:flags=lanczos+accurate_rnd+full_chroma_int,format=yuv420p",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf),
           "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
           "-movflags", "+faststart", str(path)]
    ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        total, batch = FPS * SECONDS, 12                   # small batches keep memory low
        with ThreadPoolExecutor(4) as pool:
            for s in range(0, total, batch):
                for data in pool.map(frame, range(s, min(s + batch, total))):
                    ff.stdin.write(data)
    finally:
        ff.stdin.close()
        code = ff.wait()
    if code:
        raise RuntimeError("ffmpeg could not write the reel")


def read_frames(path, seconds, W, H):
    """Read frames back out of the finished video, for the fidelity check."""
    wanted = [round(s * FPS) for s in seconds]
    pick = "+".join(f"eq(n\\,{n})" for n in wanted)
    out = subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-i", str(path), "-vf",
         f"select={pick},scale=in_color_matrix=bt709:in_range=tv:out_range=pc:flags=lanczos+accurate_rnd+full_chroma_int+full_chroma_inp,format=rgb24",
         "-fps_mode", "passthrough", "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    return list(np.frombuffer(out, np.uint8).reshape(len(wanted), H, W, 3))
