"""Proves the fidelity check works: honest pictures pass, tampered products fail.

Run from stella-engine:   .venv/bin/python tests/test_verify.py
Uses the fake photos and their exact outlines, so the cut-out model is not needed.
Every picture is saved as a JPG and read back first, like the real engine does.
"""
import io
import json
import sys
import unittest
from dataclasses import replace
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from engine import cutout, scene, verify                     # noqa: E402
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


if __name__ == "__main__":
    unittest.main()
