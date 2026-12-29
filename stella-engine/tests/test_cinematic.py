"""Proves the Cinematic reel is honest: the product stays untouched, tampered products fail, the shop's details are there.

Run from stella-engine:   .venv/bin/python tests/test_cinematic.py
One part only:            .venv/bin/python tests/test_cinematic.py Branding
Uses the fake photos and their exact outlines. No picture is opened by a person: everything is measured.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import test_motion as v2                                                    # noqa: E402
import test_verify as v1                                                    # noqa: E402
from engine import cinema, cutout, motion, plate, scene, verify            # noqa: E402

tearDownModule = v2.tearDownModule


def cinematic(slug, category, words=None, used=None, shop=None, look_at=None, scene_photo=None):
    """A Cinematic job for the first fake product. Returns (job file, boxes, photo, honest cut-out)."""
    w, photo, cut = v2.products_of(category)[0]
    _, _, tpl, _ = v1.setup(category)
    shop = shop or v2.shop_of(category)
    set_ = plate.build(category, tpl, cut, scene_photo)
    job, boxes = v2.job_for(slug, category, [(words or w, photo, used or cut)], ["Cinematic"], shop=shop,
                            extras=cinema.extras(used or cut, look_at or cut, shop, tpl, set_))
    return job, boxes, photo, cut


def blur_details(cut):
    """Blurs the printed label, and an equally big patch in the middle of each close-up (one may not show the label)."""
    px = v1.blur_label(cut)
    for c in cinema.close_ups(cut)[0]:
        x, y = int(c["x"]), int(c["y"])
        spot = np.s_[max(y - 150, 0):y + 150, max(x - 290, 0):x + 290]
        px[spot] = cv2.GaussianBlur(px[spot], (0, 0), 6)
    return px


class Tampered(unittest.TestCase):
    """Honest passes. A changed product fails at EVERY hold, close-ups included, at every quality."""

    def judge(self, what, change, want):
        cut = v2.products_of("supermart")[0][2]
        job, boxes, photo, cut = cinematic(f"cine-{what}", "supermart", used=change(cut))
        with tempfile.TemporaryDirectory() as d:
            for crf in motion.STEPS["Cinematic"]:
                motion.render("Cinematic", job, f"{d}/x.mp4", crf)
                checks = motion.check(f"{d}/x.mp4", boxes["Cinematic"]["holds"], [(photo, cut)])
                v2.show(f"{what} Cinematic", crf, checks)
                self.assertEqual(len(checks), 4)
                got = {c["result"] for c in checks.values()}
                if want == "PASS" and got != {"PASS"}:
                    continue                                                # the engine would try the next quality
                self.assertEqual(got, {want})
                if want == "PASS":
                    return
        self.assertEqual(want, "FAIL", "the honest reel never passed")

    def test_honest(self):
        self.judge("honest", lambda k: k, "PASS")

    def test_hue_shift(self):
        self.judge("hue-15", lambda k: replace(k, rgb=v1.shift_hue(k.rgb, 15)), "FAIL")

    def test_blurred_label(self):
        self.judge("label-blurred", lambda k: replace(k, rgb=blur_details(k)), "FAIL")

    def test_smaller(self):
        self.judge("3pc-smaller", v2.shrunk, "FAIL")


class Untouched(unittest.TestCase):
    """Nothing lies over the product at a hold: a frame before video compression passes the STRICT picture check."""

    def test_strict_check_on_raw_frames(self):
        for c in ("crockery", "fashion"):
            job, boxes, photo, cut = cinematic(f"cine-raw-{c}", c)
            for hold in boxes["Cinematic"]["holds"]:
                with tempfile.TemporaryDirectory() as d:
                    motion._run(["node_modules/.bin/remotion", "still", "build", "Cinematic", f"{d}/f.png", f"--frame={hold['frame']}",
                                 f"--props={job}", "--gl=angle", "--log=error"], "still")
                    img = np.array(Image.open(f"{d}/f.png").convert("RGB"))
                if hold.get("window"):                                      # compare the visible crop, pixel by pixel
                    sharp = motion._sharp(cut, hold["scale"])
                    x, y, (l, t, r, b) = int(hold["x"]), int(hold["y"]), hold["window"]
                    l, t, r, b = max(l, x), max(t, y), min(r, x + sharp.width), min(b, y + sharp.height)
                    want = np.array(sharp.crop((l - x, t - y, r - x, b - y)))
                    inside = want[..., 3] >= 250
                    diff = np.abs(img[t:b, l:r].astype(int) - want[..., :3])[inside]
                    print(f"raw frame {hold['frame']} {c} close-up {hold['scale']}x: mean diff {diff.mean():.3f}, max {diff.max()}, {inside.mean():.0%} full")
                    self.assertLess(diff.mean(), 0.5)
                    self.assertLessEqual(diff.max(), 6)
                else:
                    r = verify.check(img, photo, cut.alpha, cut.bbox, motion._Box(hold))
                    print(f"raw frame {hold['frame']} {c}: {r}")
                    self.assertEqual(r["result"], "PASS")


class Scenery(unittest.TestCase):
    """The scene is matched to the product, never the other way round."""

    def test_table_is_found_and_product_stands_on_it(self):
        for c in v2.CATEGORIES:
            _, cut, tpl, _ = v1.setup(c)
            img, real = plate.fallback(tpl)
            near, how = plate.depth(img)
            edge, found = plate.surface_edge(near)
            print(f"table edge {c}: real {real:.3f}, found {edge:.3f} ({how})")
            self.assertTrue(found)
            self.assertLess(abs(edge - real), 0.03)
        for shape in ((2400, 1350), (1067, 1600), (4000, 3000), (1200, 900)):
            for edge in (0.42, 0.62, 0.85):
                s, left, top, spot = plate.crop_for(shape, edge)
                self.assertAlmostEqual(spot * shape[0] * s - top, plate.BASE_Y + plate.EDGE, 3)
                self.assertGreaterEqual(top, -0.01)
                self.assertGreaterEqual(left, -0.01)
                self.assertGreaterEqual(shape[0] * s - top, plate.H + 2 * plate.EDGE - 0.01)
        self.assertFalse(plate.surface_edge(np.full((400, 300), 0.5, np.float32))[1])

    def test_no_model_still_works(self):
        _, cut, tpl, _ = v1.setup("crockery")
        self.assertIn("gradient", plate.build("crockery", tpl, cut, use_model=False).facts["depth"])

    def test_product_is_not_graded_but_the_scene_is(self):
        _, cut, tpl, _ = v1.setup("food")
        before = cut.rgb.copy(), cut.alpha.copy()
        img = plate.fallback(tpl)[0]
        warm, cool, dark = (replace(cut, rgb=(cut.rgb * np.float32(k)).clip(0, 255).astype(np.uint8)) for k in ((1, 0.88, 0.72), (0.76, 0.9, 1), (0.4, 0.4, 0.4)))
        ratio = lambda k: (lambda m: m[0] / m[2])(plate.grade(img, k)[0].reshape(-1, 3).mean(axis=0))      # noqa: E731
        print(f"scene red/blue: beside a warm product {ratio(warm):.3f}, a cool one {ratio(cool):.3f}")
        self.assertGreater(ratio(warm), ratio(cool) * 1.03)
        self.assertLess(plate.grade(img, dark)[0].mean(), plate.grade(img, cut)[0].mean())
        set_ = plate.build("food", tpl, cut)
        cinema.under_layer(cut, set_, True, False)
        self.assertTrue((cut.rgb == before[0]).all() and (cut.alpha == before[1]).all())

    def test_shadow_falls_away_from_the_light(self):
        _, cut, tpl, _ = v1.setup("crockery")
        img = plate.fallback(tpl)[0]
        with tempfile.TemporaryDirectory() as d:
            for name, pic, light in (("left", img, -1), ("right", img[:, ::-1], 1)):
                Image.fromarray(pic).save(f"{d}/{name}.jpg", quality=95)
                set_ = plate.build("crockery", tpl, cut, f"{d}/{name}.jpg")
                self.assertEqual(set_.light, light)
                under, place = cinema.under_layer(cut, set_, False, False)
                a = under[..., 3].astype(float)
                x = (a.sum(axis=0) * np.arange(a.shape[1])).sum() / a.sum() * place["scale"] + place["x"] - cut.alpha.shape[1] / 2
                print(f"light from the {name}: the shadow's middle is {x:+.0f}px from the product's middle")
                self.assertGreater(-light * x, 20)

    def test_rim_of_light_is_outside_the_product(self):
        _, cut, tpl, _ = v1.setup("crockery")
        set_ = plate.build("crockery", tpl, cut, use_model=False)
        pics = [cinema.under_layer(cut, replace(set_, glow=g), False, False)[0].astype(int) for g in ("#FFFFFF", "#FF0000")]
        _, place = cinema.under_layer(cut, set_, False, False)
        rim = np.abs(pics[0] - pics[1]).max(axis=2) > 0
        q = 1 / place["scale"]
        m = np.float32([[q, 0, -place["x"] * q], [0, q, -place["y"] * q]])
        product = cv2.warpAffine(cut.alpha, m, rim.shape[::-1], flags=cv2.INTER_AREA) > 0
        gap = cv2.distanceTransform((~product).astype(np.uint8), cv2.DIST_L2, 5)[rim].min()
        print(f"rim of light: {int(rim.sum())} dots, nearest is {gap:.1f}px outside the outline")
        self.assertGreater(rim.sum(), 500)
        self.assertGreaterEqual(gap, 1.0)


class CloseUps(unittest.TestCase):
    def test_choice_and_zoom(self):
        for c in v2.CATEGORIES:
            for _, _, cut in v2.products_of(c):
                spots, facts = cinema.close_ups(cut)
                self.assertLessEqual(facts["zoom"], 2)
                (a, b), z = spots, facts["zoom"]
                shared = max(0, 1 - abs(a["x"] - b["x"]) * z / 1080) * max(0, 1 - abs(a["y"] - b["y"]) * z / 1230)
                print(f"close-ups {c}: {[(round(s['x']), round(s['y'])) for s in spots]} at {z}x, shared area {shared:.0%}")
                self.assertLess(shared, 0.6)

    def test_soft_photo_gets_less_zoom(self):
        cut = v2.products_of("supermart")[0][2]
        zooms = [cinema.safe_zoom(cut if s == 0 else replace(cut, rgb=cv2.GaussianBlur(cut.rgb, (0, 0), s))) for s in (0, 1.6, 2.4, 4)]
        print(f"zoom allowed: sharp photo {zooms[0]}x, softer and softer {zooms[1:]}")
        self.assertEqual(zooms[0], 2)
        self.assertEqual(zooms, sorted(zooms, reverse=True))
        self.assertLess(zooms[2], 1.3)


class Branding(unittest.TestCase):
    """The shop's name, area, address and numbers are complete, in the safe area, and never on the product."""

    def audit(self, slug, category, words, shop):
        job, *_ = cinematic(slug, category, words=words, shop=shop)
        done = subprocess.run(["node", "scripts/audit.mjs", str(job), "Cinematic", "--every=3"], cwd=motion.MOTION, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr[-800:])
        frames = {int(f): r for f, r in json.loads(done.stdout)["Cinematic"]["frames"].items()}
        self.assertGreaterEqual(len(frames), 100)
        problems, close = set(), []
        for f, now in sorted(frames.items()):
            texts = now["texts"]
            by = lambda start: " ".join(x["text"] for x in texts if x["tag"].startswith(start))              # noqa: E731
            for i, x in enumerate(texts):
                l, t, r, b = x["box"]
                if l < 40 or r > 1040 or t < 250 or b > 1570:
                    problems.add(f"{x['tag']} {x['text']!r} leaves the safe area {x['box']}")
                if x["size"] < 22:
                    problems.add(f"{x['tag']} is too small ({x['size']})")
                for p in now["products"]:                                   # on EVERY frame, not only holds
                    if v2.touch(x["box"], p["box"]):
                        problems.add(f"frame {f}: {x['tag']} {x['box']} is over the product {[round(v) for v in p['box']]}")
                for y in texts[i + 1:]:
                    if v2.touch(x["box"], y["box"]) and x["tag"].rstrip("0123456789") != y["tag"].rstrip("0123456789"):
                        problems.add(f"frame {f}: {x['tag']} and {y['tag']} overlap")
            if 18 <= f < 200:                                               # the strip
                for x in texts:
                    if x["tag"].startswith("strip") and not (1430 <= x["box"][1] and x["box"][3] <= 1570):
                        problems.add(f"{x['tag']} leaves the strip {x['box']}")
                if shop["phone"] not in by("strip-contact") or not by("strip-name")[:6] == shop["name"][:6] or shop["area"][:6] not in by("strip-contact"):
                    problems.add(f"frame {f}: the strip is incomplete: {by('strip')!r}")
            if f >= 255:                                                    # the end card
                for part, tag in ((shop["name"], "end-name"), (shop["area"], "end-area"), (shop["address"], "end-address"), (shop["phone"], "end-phone"), (shop["whatsapp"], "end-whatsapp"), ("Call or WhatsApp to order", "end-order")):
                    if part not in by(tag):
                        problems.add(f"frame {f}: end card lacks {part!r}: {by(tag)!r}")
        first = [x["tag"] for x in frames[0]["texts"]]
        self.assertIn("hook0", first)
        prices = {x["tag"]: x["text"] for x in frames[165]["texts"] if x["tag"].startswith("card")}
        print(f"branding {slug}: {'OK' if not problems else sorted(problems)[:12]}  price card: {prices}")
        self.assertFalse(problems)
        return prices

    def test_demo_shops(self):
        for c in v2.CATEGORIES:
            with self.subTest(c):
                words = {"name": "Dinner Set", "price": "₹1,349", "mrp": "₹1,499" if c == "crockery" else "", "offer": "10% OFF"}
                got = self.audit(f"cine-{c}", c, words, v2.shop_of(c))
                self.assertEqual(got.get("card-mrp"), "MRP ₹1,499" if c == "crockery" else None)
                self.assertEqual(got["card-price"], "₹1,349")

    def test_long_and_missing_words(self):
        shop = v2.shop_of("crockery", name="श्री लक्ष्मीनारायण क्रॉकरी एंड होम डेकोर भंडार", area="Old Station Road Industrial Extension Phase 2", city="Thiruvananthapuram",
                          address="Shop 00, Ground Floor, Demo Shopping Complex, Opposite Demo Bus Stand, Old Station Road", phone="+91 98XXX XXXXX", whatsapp="+91 98XXX XXXXX")
        self.audit("cine-long", "crockery", {"name": "Handpainted Rajasthani Terracotta Serving Bowl With Lid", "price": "₹1,49,999", "mrp": "₹1,99,999", "offer": "FLAT ₹20,000 OFF TODAY"}, shop)
        self.audit("cine-bare", "food", {"name": "", "price": "", "mrp": "", "offer": ""}, v2.shop_of("food"))


if __name__ == "__main__":
    motion.prepare()
    unittest.main()
