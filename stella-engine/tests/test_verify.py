"""Proves the fidelity check works: honest pictures pass, tampered products fail.

Run from stella-engine:   .venv/bin/python tests/test_verify.py
Uses the fake photos and their exact outlines, so the cut-out model is not needed.
Every picture is saved as a JPG and read back first, like the real engine does.
"""
import io
import json
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from engine import cutout, reel, scene, verify               # noqa: E402
from engine.formats import FORMATS, Box, fit_box             # noqa: E402
from engine.load import load_photo                           # noqa: E402

FMT = FORMATS["post_4x5"]


def setup(category):
    """Photo, exact cut-out, template and product position for one fake product."""
    folder = ROOT / "samples" / "fake"
    if not (folder / "truth").exists():
        sys.exit("Run samples/fake/make_fakes.py first")
    photo = load_photo(next((folder / category).glob("*.jpg")))
    alpha = cutout.clean_mask(np.array(Image.open(folder / "truth" / f"{category}.png")))
    ys, xs = np.where(alpha > 0)
    p = cutout.PAD
    bbox = (int(xs.min()) - p, int(ys.min()) - p, int(xs.max()) + 1 + p, int(ys.max()) + 1 + p)
    cut = cutout.Cutout(cutout.crop_padded(photo, bbox, True), cutout.crop_padded(alpha, bbox, False), bbox)
    tpl = json.loads((ROOT / "templates" / f"{category}.json").read_text(encoding="utf-8"))
    return photo, cut, tpl, fit_box(cut, FMT.product, tpl["surface"] == "wall")


def judge(name, photo, cut, tpl, box, used=None, used_box=None):
    """Compose with a (possibly tampered) product, save as JPG, and run the real check."""
    img = scene.still(tpl, used or cut, used_box or box, FMT.width, FMT.height)
    buf = io.BytesIO()
    Image.fromarray(img).save(buf, "JPEG", quality=95, subsampling=0)
    r = verify.check(np.array(Image.open(buf)), photo, cut.alpha, cut.bbox, box)
    print(f"{name:<44}{r['result']}  mean diff {r.get('mean_diff', 0):>7}   pixels over 12: {r.get('pct_over_12', 0):>8}%")
    return r["result"]


def shift_hue(rgb, degrees):
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV_FULL).astype(np.int32)        # full circle = 256
    hsv[..., 0] = (hsv[..., 0] + round(degrees * 256 / 360)) % 256
    return cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2RGB_FULL)


class FidelityCheck(unittest.TestCase):
    def test_a_honest_picture_passes(self):
        for c in ("crockery", "fashion", "supermart", "food"):
            with self.subTest(c):
                self.assertEqual(judge(f"(a) honest: {c}", *setup(c)), "PASS")

    def test_b_hue_shift_fails(self):
        for c in ("crockery", "fashion", "supermart", "food"):
            with self.subTest(c):
                photo, cut, tpl, box = setup(c)
                bad = replace(cut, rgb=shift_hue(cut.rgb, 15))
                self.assertEqual(judge(f"(b) colour shifted 15 degrees: {c}", photo, cut, tpl, box, bad), "FAIL")

    def test_c_blurred_label_fails(self):
        photo, cut, tpl, box = setup("supermart")
        x0, y0 = cut.bbox[:2]
        spot = np.s_[560 - y0:860 - y0, 460 - x0:1040 - x0]                 # the printed label
        px = cut.rgb.copy()
        px[spot] = cv2.GaussianBlur(px[spot], (0, 0), 6)
        self.assertEqual(judge("(c) label blurred: supermart", photo, cut, tpl, box, replace(cut, rgb=px)), "FAIL")

    def test_d_smaller_with_other_crop_fails(self):
        photo, cut, tpl, box = setup("supermart")
        n = 30                                                             # trim 30px off each side
        small = replace(cut, rgb=cut.rgb[n:-n, n:-n].copy(), alpha=cut.alpha[n:-n, n:-n].copy())
        moved = Box(box.x + n * box.scale, box.y + n * box.scale, box.scale * 0.97)
        self.assertEqual(judge("(d) smaller, different crop: supermart", photo, cut, tpl, box, small, moved), "FAIL")

    def test_e_only_doubtful_gaps_are_filled(self):
        raw = np.zeros((600, 600), np.uint8)
        raw[100:500, 100:500] = 255
        raw[150:220, 150:220] = 110                                        # the model was unsure
        raw[300:400, 300:400] = 0                                          # a real gap, like a cup handle
        alpha = cutout.clean_mask(raw)
        self.assertEqual(alpha[185, 185], 255, "background would show through the product")
        self.assertEqual(alpha[350, 350], 0, "a real gap must stay open")
        print("(e) doubtful gap filled, real gap kept open  OK")


def judge_reel(name, category, crf, tamper=None, shrink=1.0, clean_photo=False):
    """Make a real reel, read it back from the MP4, and run the real reel check at 0, 4 and 8s."""
    photo, cut, tpl, _ = setup(category)
    if clean_photo:                                    # the same photo without camera grain
        photo = cv2.bilateralFilter(photo, 9, 18, 3)
        cut = replace(cut, rgb=cutout.crop_padded(photo, cut.bbox, True))
    fmt = FORMATS["reel_9x16"]
    start, anchor = reel.start_position(cut, fmt, tpl)
    used = replace(cut, rgb=tamper(cut)) if tamper else cut
    shop = {"name": "Test Shop", "handle": "", "city": "", "accent": "#8A3F60", "accent2": "#C9A84C"}
    product = {"name": "Test", "price": "", "offer": "NEW"}
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "reel.mp4"
        reel.make_reel(path, fmt, tpl, shop, product, used, start.zoomed(shrink, *anchor), anchor, crf)
        frames = reel.read_frames(path, (0, 4, 8), fmt.width, fmt.height)
    results = []
    for s, frame in zip((0, 4, 8), frames):
        r = verify.check_video(frame, photo, cut.alpha, cut.bbox, reel.box_at(s, start, anchor, tpl))
        results.append(r["result"])
        print(f"reel {name:<31}CRF {crf} {s}s {r['result']}  SSIM {r['ssim']:.4f}  area {r['worst_area']:>5}  drift {str(r['colour_drift_rgb']):<21}"
              f" hue {r['hue_shift_deg']:>5}  covered {r['product_covered_pct']}%")
    return results


def blur_label(cut):
    x0, y0 = cut.bbox[:2]
    spot = np.s_[560 - y0:860 - y0, 460 - x0:1040 - x0]                     # the printed label
    px = cut.rgb.copy()
    px[spot] = cv2.GaussianBlur(px[spot], (0, 0), 6)
    return px


class ReelCheck(unittest.TestCase):
    """Honest reels pass at every checked moment; tampered reels fail at every one.

    Heavy camera grain is smoothed away at CRF 20, which costs SSIM. So the grainy fake photos
    are tested the way the engine works: CRF 20 first, then the CRF 16 retry. The same photos
    without grain must pass at CRF 20 directly.
    """

    def test_a_honest_clean_photo_passes_at_crf_20(self):
        for c in ("crockery", "fashion", "supermart", "food"):
            with self.subTest(c):
                self.assertEqual(judge_reel(f"(a) honest, clean: {c}", c, 20, clean_photo=True), ["PASS"] * 3)

    def test_a_honest_grainy_photo_passes_with_retry(self):
        for c in ("crockery", "fashion", "supermart", "food"):
            with self.subTest(c):
                for crf in reel.CRF:
                    results = judge_reel(f"(a) honest, grainy: {c}", c, crf)
                    if results == ["PASS"] * 3:
                        break
                self.assertEqual(results, ["PASS"] * 3)

    # Tampered reels are tried at both qualities, so the retry can never rescue one.
    def test_b_hue_shift_fails(self):
        for crf in reel.CRF:
            for c in ("crockery", "fashion", "supermart", "food"):
                with self.subTest(c, crf=crf):
                    r = judge_reel(f"(b) colour +15 deg: {c}", c, crf, lambda k: shift_hue(k.rgb, 15))
                    self.assertEqual(r, ["FAIL"] * 3)

    def test_c_blurred_label_fails(self):
        for crf in reel.CRF:
            with self.subTest(crf=crf):
                self.assertEqual(judge_reel("(c) label blurred: supermart", "supermart", crf, blur_label), ["FAIL"] * 3)

    def test_d_three_percent_smaller_fails(self):
        for crf in reel.CRF:
            for c in ("crockery", "fashion", "supermart", "food"):
                with self.subTest(c, crf=crf):
                    self.assertEqual(judge_reel(f"(d) 3% smaller: {c}", c, crf, shrink=0.97), ["FAIL"] * 3)


if __name__ == "__main__":
    unittest.main()
