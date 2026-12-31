"""Proves the Cinematic reel is honest: the product stays untouched, tampered products fail, the shop's details are there.

Run from stella-engine:   .venv/bin/python tests/test_cinematic.py
One part only:            .venv/bin/python tests/test_cinematic.py Branding
Uses the fake photos and their exact outlines, and the first real photo in samples/in/ if there is one. No picture is opened by a person: everything is measured.
"""
import json
import subprocess
import sys
from functools import lru_cache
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
from engine import cinema, cutout, item, motion, plate, stills, text, verify  # noqa: E402
from engine.load import PHOTO_TYPES, load_photo                            # noqa: E402

tearDownModule = v2.tearDownModule


WORDS = {"name": "Coffee Mug", "price": "₹349", "mrp": "", "offer": "10% OFF"}


@lru_cache(None)
def real_photo():
    """(words, photo, cut-out) of the shop's own photo, or None. It is private, so it is not in git."""
    path = next((p for p in sorted((ROOT / "samples" / "in").glob("*")) if p.suffix.lower() in PHOTO_TYPES), None)
    if not path:
        return None
    photo = load_photo(path, 4096)
    return WORDS, photo, cutout.make_cutout(photo, cutout.new_session())


# The photographic fakes: category, and the shape and view that must be read from the photo alone.
PHOTOS = {"tall-bottle": ("supermart", "tall", "side"), "gift-box": ("crockery", "wide", "slightly above"), "dinner-plate": ("crockery", "flat", "top-down"),
          "rubber-ball": ("supermart", "square", "side"), "hanger-kurti": ("fashion", "tall", "side")}


@lru_cache(None)
def photographic(name):
    """(words, photo, exact cut-out) of one photographic fake."""
    folder = ROOT / "samples" / "fake"
    photo = load_photo(next((folder / "photo").glob(f"{name}_rs*.jpg")))
    alpha = cutout.clean_mask(np.array(Image.open(folder / "truth" / f"photo-{name}.png")))
    ys, xs = np.where(alpha > 0)
    p = cutout.PAD
    bbox = (int(xs.min()) - p, int(ys.min()) - p, int(xs.max()) + 1 + p, int(ys.max()) + 1 + p)
    words = {"name": name.replace("-", " ").title(), "price": "₹450", "mrp": "", "offer": "10% OFF"}
    return words, photo, cutout.Cutout(cutout.crop_padded(photo, bbox, True), cutout.crop_padded(alpha, bbox, False), bbox)


def item_of(which, index=0):
    """which: a category (fake product), a photographic fake, "real" (the shop's photo) or "soft" (a fake that is too blurred for close-ups)."""
    if which == "real":
        return "crockery", *real_photo()
    if which in PHOTOS:
        return PHOTOS[which][0], *photographic(which)
    if which == "soft":
        w, photo, cut = v2.products_of("supermart")[0]
        photo = cv2.GaussianBlur(photo, (0, 0), 3)
        return "supermart", w, photo, replace(cut, rgb=cutout.crop_padded(photo, cut.bbox, True))
    return which, *v2.products_of(which)[index]


def cinematic(slug, which, words=None, change=None, shop=None, index=0, scene_photo=None):
    """A Cinematic job. change: tampers with the product AFTER everything was measured on the honest one."""
    category, w, photo, cut = item_of(which, index)
    tpl = v1.setup(category)[2]
    shop = shop or v2.shop_of(category)
    facts = item.analyse(cut, tpl["surface"] == "wall")
    spots = item.close_ups(cut, facts)
    place = motion.rest_place(cut, facts)
    set_ = plate.build(tpl, cut, facts, place["baseY"], scene_photo)
    used = change(cut, spots) if change else cut
    job, boxes = v2.job_for(slug, category, [(words or w, photo, used)], ["Cinematic"], shop=shop,
                            extras=cinema.extras(used, facts, spots, place, shop, tpl, set_), smooth=cinema.smooth_edge)
    return job, boxes, photo, cut


def blur_details(cut, spots, label):
    """Blurs the printed label (or the item's middle), and an equally big patch in each close-up."""
    px = v1.blur_label(cut) if label else cut.rgb.copy()
    h, w = cut.alpha.shape
    size = (150, 290) if label else (h // 4, w // 4)
    middle = [] if label else [{"x": 0.42 * w, "y": 0.55 * h}]
    for c in [*spots, *middle]:
        x, y = int(c["x"]), int(c["y"])
        spot = np.s_[max(y - size[0], 0):y + size[0], max(x - size[1], 0):x + size[1]]
        px[spot] = cv2.GaussianBlur(px[spot], (0, 0), 6 if label else 14)
    return px


class Tampered(unittest.TestCase):
    """Honest passes. A changed product fails at EVERY hold, close-ups included, at every quality."""

    def judge(self, what, change, want):
        for which in ("supermart", "real", "soft"):                         # with close-ups, the real mug, and with the push-in
            if which == "real" and not real_photo():
                print("no real photo in samples/in/, so only the fake one is tested")
                continue
            job, boxes, photo, cut = cinematic(f"cine-{what}-{which}", which, change=lambda k, spots: change(k, spots, which))
            holds, passed = boxes["Cinematic"]["holds"], False
            self.assertEqual(len(holds), 3 if which == "soft" else 4)
            with tempfile.TemporaryDirectory() as d:
                for crf in motion.STEPS["Cinematic"]:
                    motion.render("Cinematic", job, f"{d}/x.mp4", crf)
                    checks = motion.check(f"{d}/x.mp4", holds, [(photo, cut)])
                    v2.show(f"{what} {which}", crf, checks)
                    got = {c["result"] for c in checks.values()}
                    if want == "FAIL":
                        self.assertEqual(got, {"FAIL"})
                    elif got == {"PASS"}:
                        passed = True
                        break                                               # otherwise the engine tries the next quality
            self.assertTrue(want == "FAIL" or passed, "the honest reel never passed")

    def test_honest(self):
        self.judge("honest", lambda k, spots, which: k, "PASS")

    def test_hue_shift(self):
        self.judge("hue-15", lambda k, spots, which: replace(k, rgb=v1.shift_hue(k.rgb, 15)), "FAIL")

    def test_blurred_label(self):
        self.judge("label-blurred", lambda k, spots, which: replace(k, rgb=blur_details(k, spots, which != "real")), "FAIL")

    def test_smaller(self):
        self.judge("3pc-smaller", lambda k, spots, which: v2.shrunk(k), "FAIL")


ITEMS = [("crockery", "tall", "side"), ("fashion", "tall", "side"), ("supermart", "tall", "side"), ("food", "square", "slightly above"),
         ("real", "wide", "slightly above")]                                # the four fakes and the real mug
KEY = np.array([255, 0, 255])                                               # colours that no set uses
LINE = np.array([0, 90, 255])


class Fit(unittest.TestCase):
    """Any item, from its photo alone: the right size, standing on the surface, with recognisable close-ups."""

    def items(self):
        for which, shape, view in ITEMS:
            if which != "real" or real_photo():
                yield which, shape, view

    def test_never_floats(self):
        """Measured in the finished video. The item is painted pink and a blue line is painted on the set's
        surface; on every 5th frame that shows the whole item, its lowest pixel must be on that line."""
        self.stands([which for which, *_ in self.items()])

    def test_photographic_fakes_never_float(self):
        self.stands(["tall-bottle", "gift-box", "dinner-plate", "rubber-ball"])

    def stands(self, names):
        for which in names:
            with self.subTest(which), tempfile.TemporaryDirectory() as d:
                job, boxes, _, cut = cinematic(f"cine-ground-{which}", which, change=lambda k, spots: replace(k, rgb=np.broadcast_to(KEY.astype(np.uint8), k.rgb.shape).copy()))
                facts = json.loads(job.read_text())
                pic = np.array(Image.open(job.parent / "scene.jpg"))
                row = round(facts["scene"]["surfaceY"]) + plate.EDGE
                pic[row - 3:row + 3] = LINE
                Image.fromarray(pic).save(job.parent / "scene.jpg", quality=98, subsampling=0)
                Image.new("RGBA", (8, 8)).save(job.parent / "under.png")      # the shadow would hide the line
                motion.render("Cinematic", job, f"{d}/x.mp4", 12)
                push = not facts["closeUps"]
                frames = [f for f in range(0, 200, 5) if f < 34 or f > 136 or (push and 45 <= f <= 124)]
                worst, seen = 0, 0
                for f, img in zip(frames, motion.reel.read_frames(f"{d}/x.mp4", [f / 30 for f in frames], 1080, 1920)):
                    img = img.astype(int)
                    low = np.where((np.abs(img - KEY).max(axis=2) < 110).sum(axis=1) >= 3)[0].max() + 1
                    side = np.abs(img[:, 8:70] - LINE).max(axis=2) < 90           # the line, left of the item
                    rows = np.where(side.mean(axis=1) > 0.5)[0]
                    self.assertGreater(len(rows), 2, f"frame {f}: the surface line is not visible")
                    worst, seen = max(worst, abs(low - (rows.min() + rows.max() + 1) / 2)), seen + 1
                print(f"never floats {which}: {seen} frames measured, base at most {worst:.1f}px from the surface (calculated: {boxes['Cinematic']['ground']})")
                self.assertGreaterEqual(seen, 18)
                self.assertLessEqual(worst, 2)

    def test_a_floating_item_stops_the_render(self):
        job, *_ = cinematic("cine-float", "crockery")
        facts = json.loads(job.read_text())
        facts["scene"]["surfaceY"] += 4
        job.write_text(json.dumps(facts))
        with self.assertRaisesRegex(motion.MotionError, "off its surface"):
            motion._run(["node", "scripts/boxes.mjs", str(job), "Cinematic"], "boxes")

    def test_shape_view_and_size(self):
        want = {"tall": ("height", 0.52 * 1920), "square": ("height", 0.40 * 1920), "wide": ("width", 0.78 * 1080), "flat": ("width", 0.82 * 1080)}
        extra = [("crockery", 2, "flat", "top-down"), ("crockery", 1, "square", "side")]        # the plate and the drawn mug
        for which, index, shape, view in [(w, 0, s, v) for w, s, v in self.items()] + extra:
            _, _, _, cut = item_of(which, index)
            facts = item.analyse(cut, which == "fashion")
            r = motion.rest_place(cut, facts)
            print(f"size {which}{index or ''}: {facts['shape']}, {facts['view']} ({facts['view_angle_deg']} deg), {r['width'] / 10.8:.0f}% wide, {r['height'] / 19.2:.0f}% high, base at {r['baseY']}, set by {r['limited_by']}")
            self.assertEqual((facts["shape"], facts["view"]), (shape, view))
            key, size = want[shape]
            if r["limited_by"] == "the size rule":
                self.assertAlmostEqual(r[key], size, delta=1)
            else:                                                           # smaller than the rule, for one stated reason
                self.assertLess(r[key], size)
                self.assertIn((shape, r["limited_by"]), {("tall", "room between the words"), ("flat", "room between the words")})
                self.assertAlmostEqual(r["height"], 866, delta=1)
            self.assertLessEqual(r["scale"], min(2, facts["usable_zoom"]) + 1e-6)

    def test_handle_is_not_the_base(self):
        for which, index in (("crockery", 1), ("real", 0)):
            if which == "real" and not real_photo():
                continue
            _, _, _, cut = item_of(which, index)
            facts = item.analyse(cut)
            handle = cut.alpha[:, int(facts["body_x"][1]) + 5:]
            self.assertGreater((handle > 128).sum(), 1000, "the handle was counted as body")
            self.assertLess(facts["base_x"][1], facts["body_x"][1] + 1)
        w, photo, cut = v2.products_of("crockery")[1]                       # the same mug with a handle that hangs lower than its base
        h, wide = cut.alpha.shape
        a = cv2.copyMakeBorder(cut.alpha, 0, 60, 0, 0, cv2.BORDER_CONSTANT)
        a[h - 200:h + 40, wide - 60:wide - 20] = 255
        low = item.analyse(replace(cut, alpha=a, rgb=cv2.copyMakeBorder(cut.rgb, 0, 60, 0, 0, cv2.BORDER_REPLICATE)))
        self.assertLess(abs(low["base_y"] - item.analyse(cut)["base_y"]), 4)

    def test_close_ups_show_outline_and_width(self):
        for which, index in [(w, 0) for w, *_ in self.items()] + [(c, i) for c in v2.CATEGORIES for i in (1, 2)] + [(w, 0) for w in PHOTOS]:
            _, _, _, cut = item_of(which, index)
            facts = item.analyse(cut, which in ("fashion", "hanger-kurti"))
            spots = item.close_ups(cut, facts)
            if facts["usable_zoom"] < 1.2:
                self.assertEqual(spots, [])
                print(f"close-ups {which}: none, usable zoom is {facts['usable_zoom']}x")
                continue
            self.assertEqual(len(spots), 2)
            solid = cut.alpha >= 128                                        # measured again here, at full size
            across = np.ptp(np.where(solid.any(axis=0))[0]) + 1
            line = solid & (cv2.erode(solid.astype(np.uint8), np.ones((3, 3), np.uint8)) == 0)
            said = []
            for c in spots:
                rw, rh = 1080 / c["zoom"], 1230 / c["zoom"]
                part = np.s_[max(int(c["y"] - rh / 2), 0):max(int(c["y"] + rh / 2), 0), max(int(c["x"] - rw / 2), 0):max(int(c["x"] + rw / 2), 0)]
                wide = (np.ptp(np.where(solid[part].any(axis=0))[0]) + 1) / across
                said.append(f"{wide:.0%} of the width, {int(line[part].sum())}px of outline")
                self.assertGreaterEqual(wide, 0.45)
                self.assertGreater(line[part].sum(), 0.4 * min(rw, rh))
                self.assertLess(solid[part].sum() / (rw * rh), 0.97)
                self.assertLessEqual(c["zoom"], min(1.6, facts["usable_zoom"]))
            apart = np.hypot(*(spots[0][k] - spots[1][k] for k in "xy")) * spots[0]["zoom"]
            print(f"close-ups {which}{index or ''}: {spots[0]['zoom']}x, {said}, {apart:.0f}px apart on screen")
            self.assertGreater(apart, 250)

    def test_soft_photos_get_less_zoom(self):
        cut = v2.products_of("supermart")[0][2]
        zooms = [item.analyse(cut if not s else replace(cut, rgb=cv2.GaussianBlur(cut.rgb, (0, 0), s)))["usable_zoom"] for s in (0, 1.6, 2.4, 4)]
        print(f"usable zoom: sharp photo {zooms[0]}x, softer and softer {zooms[1:]}")
        self.assertEqual(zooms[0], 1.6)
        self.assertEqual(zooms, sorted(zooms, reverse=True))
        self.assertLess(zooms[2], 1.2)

    def test_smooth_edge_touches_only_the_outside(self):
        cut = v2.products_of("crockery")[1][2]
        before = np.array(motion._sharp(cut, 1.6)).astype(int)
        after = np.array(cinema.smooth_edge(motion._sharp(cut, 1.6))).astype(int)
        inside = before[..., 3] >= 250
        self.assertEqual(np.abs(before - after)[inside].max(), 0)
        gap = cv2.distanceTransform((before[..., 3] < 128).astype(np.uint8), cv2.DIST_L2, 5)
        print(f"smooth edge: product pixels changed 0, softening reaches {gap[after[..., 3] > before[..., 3] + 1].max():.1f}px outside")
        self.assertLessEqual(gap[after[..., 3] > before[..., 3] + 1].max(), 1.5)


class Shapes(unittest.TestCase):
    """The photographic fakes are read correctly, and garments hang from their hook."""

    def test_shape_and_view(self):
        rule = {"tall": ("height", 0.52 * 1920), "square": ("height", 0.40 * 1920), "wide": ("width", 0.78 * 1080), "flat": ("width", 0.82 * 1080)}
        for name, (category, shape, view) in PHOTOS.items():
            cut = photographic(name)[2]
            facts = item.analyse(cut, category == "fashion")
            r = motion.rest_place(cut, facts)
            print(f"photographic {name}: {facts['shape']}, {facts['view']} ({facts['view_angle_deg']} deg, {facts['view_from']}), {r['width'] / 10.8:.0f}% wide, {r['height'] / 19.2:.0f}% high, set by {r['limited_by']}")
            self.assertEqual((facts["shape"], facts["view"]), (shape, view), name)
            truth = np.array(Image.open(ROOT / "samples" / "fake" / "truth" / f"photo-{name}.png"))
            low = np.where((truth >= 128).any(axis=1))[0][-1] + 1 - cut.bbox[1]
            self.assertLessEqual(abs(facts["base_y"] - low), 2, "the base line is not where the item ends")
            key, size = rule[shape]
            if r["limited_by"] == "the size rule":
                self.assertAlmostEqual(r[key], size, delta=1)
            else:
                self.assertEqual(r["limited_by"], "room between the words")
                self.assertAlmostEqual(r["height"], 822 if facts["hook"] else 866, delta=1)

    def test_ball_and_plate_with_other_light(self):
        """The answer may not depend on the brightness, on the side the light comes from, or on a weak shadow."""
        for name, want in (("rubber-ball", "side"), ("dinner-plate", "top-down")):
            cut = photographic(name)[2]
            for what, rgb, alpha in (("mirrored", cut.rgb[:, ::-1], cut.alpha[:, ::-1]), ("darker", (cut.rgb * 0.55).astype(np.uint8), cut.alpha),
                                     ("softer", cv2.GaussianBlur(cut.rgb, (0, 0), 2.5), cut.alpha)):
                self.assertEqual(item.analyse(replace(cut, rgb=rgb.copy(), alpha=alpha.copy()))["view"], want, f"{name} {what}")

    def test_boxes_from_the_side_are_still_side(self):
        for which, index in (("supermart", 0), ("supermart", 1), ("food", 2)):                 # cereal, tea, loaf
            self.assertEqual(item.analyse(item_of(which, index)[3])["view"], "side")

    def test_turned_boxes(self):
        """A plain box, turned by up to 45 degrees. From low down it is a side view; from 15 degrees up its top shows."""
        for turned in (0, 3, 8, 20, 45):
            for camera in (5, 15, 25, 33):
                yaw, tilt = np.radians(turned), np.radians(camera)

                def spot(x, up, z):
                    x, z = x * np.cos(yaw) - z * np.sin(yaw), x * np.sin(yaw) + z * np.cos(yaw)
                    up -= 0.10
                    deep = 1.15 + z * np.cos(tilt) - up * np.sin(tilt)
                    return 750 + 1700 * x / deep, 1180 - 1700 * (up * np.cos(tilt) + z * np.sin(tilt)) / deep
                a, d, h = 0.20, 0.15, 0.20
                img, mask = np.zeros((2000, 1500, 3), np.uint8), np.zeros((2000, 1500), np.uint8)
                for corners, light in ((((a, h, d), (a, h, -d), (a, 0, -d), (a, 0, d)), 60), (((-a, h, -d), (a, h, -d), (a, 0, -d), (-a, 0, -d)), 95),
                                       (((-a, h, d), (a, h, d), (a, h, -d), (-a, h, -d)), 190)):
                    face = np.int32([spot(*c) for c in corners])
                    if light != 60 or face[:2, 0].mean() > 0 and cv2.contourArea(face.astype(np.float32), oriented=True) < 0:
                        cv2.fillPoly(img, [face], (light,) * 3, cv2.LINE_AA)
                        cv2.fillPoly(mask, [face], 255, cv2.LINE_AA)
                alpha = cutout.clean_mask(mask)
                ys, xs = np.where(alpha > 0)
                p = cutout.PAD
                bbox = (xs.min() - p, ys.min() - p, xs.max() + 1 + p, ys.max() + 1 + p)
                img = np.clip(cv2.GaussianBlur(img, (0, 0), 1) + np.random.default_rng(1).normal(0, 3, img.shape), 0, 255).astype(np.uint8)
                facts = item.analyse(cutout.Cutout(cutout.crop_padded(img, bbox, True), cutout.crop_padded(alpha, bbox, False), bbox))
                print(f"box turned {turned}, camera {camera} deg: {facts['view']} ({facts['view_from']})")
                if camera >= 15:
                    self.assertEqual(facts["view"], "slightly above", (turned, camera))
                elif turned <= 8:
                    self.assertEqual(facts["view"], "side", (turned, camera))

    def test_wide_items_open_closer(self):
        for which in ("gift-box", *(["real"] if real_photo() else [])):
            cut = item_of(which)[3]
            facts = item.analyse(cut)
            r = motion.rest_place(cut, facts)
            w, h = r["width"] * r["open"], r["height"] * r["open"]
            print(f"opening {which}: {w / 10.8:.1f}% wide, {h / 19.2:.1f}% high (at rest {r['height'] / 19.2:.1f}%)")
            self.assertLessEqual(w, 0.86 * 1080 + 0.5)
            self.assertTrue(h >= 0.34 * 1920 or w >= 0.86 * 1080 - 1, "it could be larger")
            self.assertGreater(r["baseY"] - h, 524)                          # clear of the headline
        self.assertAlmostEqual(motion.rest_place(photographic("rubber-ball")[2], item.analyse(photographic("rubber-ball")[2]))["open"], 1.03)

    def test_hanger(self):
        cut = photographic("hanger-kurti")[2]
        facts = item.analyse(cut, True)
        hook = facts["hook"]
        self.assertIsNotNone(hook)
        self.assertLess(abs(hook["x"] - (750 - cut.bbox[0])), 12)              # the drawing has its hook at x = 750
        for i in range(3):                                                  # no hanger in these
            self.assertIsNone(item.analyse(item_of("fashion", i)[3], True)["hook"])
        r = motion.rest_place(cut, facts)
        self.assertAlmostEqual(r["baseY"] - (r["ground"] - hook["y"]) * r["scale"], 554, delta=1)
        self.assertGreater(r["baseY"] - (r["ground"] - facts["base_y"]) * r["scale"], 1300)
        # In the finished video: the hook stays on its point, the hem above the floor, and no table edge is there.
        with tempfile.TemporaryDirectory() as d:
            job, boxes, _, _ = cinematic("cine-hanger", "hanger-kurti", change=lambda k, spots: replace(k, rgb=np.broadcast_to(KEY.astype(np.uint8), k.rgb.shape).copy()))
            self.assertIsNone(json.loads(job.read_text())["scene"]["tableEdgeY"])
            Image.new("RGBA", (8, 8)).save(job.parent / "under.png")
            motion.render("Cinematic", job, f"{d}/x.mp4", 12)
            for f, zoom in ((18, 1.03), (165, 1.0)):
                img = next(iter(motion.reel.read_frames(f"{d}/x.mp4", [f / 30], 1080, 1920))).astype(int)
                rows = np.where((np.abs(img - KEY).max(axis=2) < 110).sum(axis=1) >= 3)[0]
                want = 1420 - (1420 - 554) * zoom
                print(f"hanger at frame {f}: hook at row {rows[0]} (wanted {want:.0f}), hem {1420 - rows[-1]}px above the floor")
                self.assertLessEqual(abs(rows[0] - want), 2.5)
                self.assertGreater(1420 - rows[-1], 30)
        # The floor shadow is soft, below the garment and not touching it like a contact line.
        tpl = v1.setup("fashion")[2]
        set_ = plate.build(tpl, cut, facts, r["baseY"])
        self.assertIsNone(set_.facts["table_edge_y"])
        under, at = cinema.under_layer(cut, facts, set_, False, 0.2, r["ground"])
        a = under[..., 3].astype(np.float32)
        floor, x = int((r["ground"] - at["y"]) / at["scale"]), int((np.mean(facts["body_x"]) - at["x"]) / at["scale"])
        steep = np.abs(np.diff(a[floor - 40:floor + 90, x - 20:x + 20].mean(axis=1))).max()
        print(f"floor shadow: strength {a[floor, x] / 255:.2f}, steepest step {steep:.1f} of 255")
        self.assertGreater(a[floor, x], 40)
        self.assertLess(steep, 12)


class Focus(unittest.TestCase):
    """Zoom is judged on the sharpest part, and close-ups stay on what is in focus."""

    def test_soft_outline_does_not_count(self):
        cut = photographic("gift-box")[2]
        h, w = cut.alpha.shape
        yy, xx = np.mgrid[0:h, 0:w]
        far = np.clip(np.hypot((xx - w / 2) / w, (yy - 0.55 * h) / h) * 2.4 - 0.5, 0, 1)[..., None]
        px = (cut.rgb * (1 - far) + cv2.GaussianBlur(cut.rgb, (0, 0), 4) * far).astype(np.uint8)   # sharp middle, soft outline
        soft = replace(cut, rgb=px)
        rim, zoom = item._rim_blur(soft), item.analyse(soft)["usable_zoom"]
        print(f"sharp middle, soft outline: by the outline {2.6 / rim:.2f}x, by the sharpest part {zoom}x")
        self.assertLess(2.6 / rim, 1.2)
        self.assertGreater(zoom, 1.4)

    def test_close_ups_avoid_the_blurred_part(self):
        cut = v2.products_of("supermart")[0][2]
        h = cut.alpha.shape[0]
        px = cut.rgb.copy()
        px[: h // 3] = cv2.GaussianBlur(cut.rgb, (0, 0), 5)[: h // 3]         # the top third is out of focus
        half = replace(cut, rgb=px)
        spots = item.close_ups(half, item.analyse(half))
        print("top third blurred, close-ups at rows", [s["y"] for s in spots], "of", h, "in focus:", [s["in_focus_pct"] for s in spots])
        self.assertEqual(len(spots), 2)
        for s in spots:
            self.assertGreater(s["y"], h / 3)
            self.assertGreaterEqual(s["in_focus_pct"], 60)


LONG = {"name": "Handpainted Rajasthani Terracotta Serving Bowl With Lid", "price": "₹1,49,999", "mrp": "₹1,99,999", "offer": "FLAT ₹20,000 OFF TODAY"}
LONG_SHOP = {"name": "श्री लक्ष्मीनारायण क्रॉकरी एंड होम डेकोर भंडार", "area": "Old Station Road Industrial Extension Phase 2", "city": "Thiruvananthapuram",
             "address": "Shop 00, Ground Floor, Demo Shopping Complex, Opposite Demo Bus Stand, Old Station Road", "phone": "+91 98XXX XXXXX", "whatsapp": "+91 98XXX XXXXX"}


class Stills(unittest.TestCase):
    """The Cinematic pictures: exact product pixels, words in their own areas, and the shop's details on every one."""

    def everything(self):
        for which, index in [(c, i) for c in v2.CATEGORIES for i in range(3)] + [(w, 0) for w in PHOTOS] + ([("real", 0)] if real_photo() else []):
            category, words, photo, cut = item_of(which, index)
            tpl = v1.setup(category)[2]
            facts = item.analyse(cut, tpl["surface"] == "wall")
            yield f"{which}{index or ''}", category, tpl, words, photo, cut, facts, stills.set_for(cut, facts, tpl)

    def check(self, img, photo, cut, box):
        with tempfile.NamedTemporaryFile(suffix=".jpg") as f:
            Image.fromarray(img).save(f.name, quality=95, subsampling=0)
            return verify.check(np.array(Image.open(f.name)), photo, cut.alpha, cut.bbox, box)

    def test_strict_check_and_layout(self):
        for name, category, tpl, words, photo, cut, facts, set_ in self.everything():
            worst = [0, 0, 100]
            for shop, w in ((v2.shop_of(category), {"mrp": "", **words}), (v2.shop_of(category, **LONG_SHOP), LONG)):
                for which, lay in stills.LAYOUTS.items():
                    with self.subTest(name, layout=which, words=w["name"]):
                        img, box, placed = stills.compose(which, tpl, shop, cut, facts, set_, tpl["motion"]["cinematic"][shop["language"]] if which != "cover" else f"New arrivals at {shop['name']}", w)
                        self.assertEqual(img.shape, (lay.height, 1080, 3))
                        r = self.check(img, photo, cut, box)
                        self.assertEqual(r["result"], "PASS", r)
                        worst = [max(worst[0], r["mean_diff"]), max(worst[1], r["pct_over_12"]), min(worst[2], r["product_covered_pct"])]
                        p = cutout.PAD * box.scale
                        product = (box.x + p, box.y + p, box.x + cut.alpha.shape[1] * box.scale - p, box.y + cut.alpha.shape[0] * box.scale - p)
                        self.layout(placed, product, lay, which, w)
                        # The item's base is on the surface of the set (a garment on a hanger: above the floor).
                        _, ground, base = stills.place(cut, facts, lay)
                        self.assertLessEqual(abs(box.y + ground * box.scale - base), 1)
                        if not facts["hook"]:
                            self.assertLessEqual(abs(product[3] + (facts["base_y"] - cut.alpha.shape[0] + cutout.PAD) * box.scale - base), 2)
            print(f"stills {name}: OK, worst mean {worst[0]}, over 12 {worst[1]}%, covered {worst[2]}%", flush=True)

    def layout(self, placed, product, lay, which, words):
        tags = {t for t, _ in placed}
        self.assertTrue({"label", "headline", "strip", "strip name", "strip contact"} <= tags, tags)
        if lay.card and words["price"]:
            self.assertIn("price", tags)
            self.assertEqual("mrp struck out" in tags, bool(words["mrp"]))
        inside = {"label": None, "headline": None, "card": None, "strip": None, "offer": "card", "price": "card", "mrp": "card", "mrp struck out": "card", "strip name": "strip", "strip contact": "strip"}
        for i, (t, a) in enumerate(placed):
            self.assertFalse(v2.touch(a, product), f"{t} {a} is over the product {product}")
            self.assertTrue(a[0] >= 40 and a[2] <= 1040 and a[1] >= 24 and a[3] <= lay.height - 8, f"{t} {a} is too near the edge")
            if which == "status_9x16":
                self.assertTrue(a[1] >= 250 and a[3] <= 1570, f"{t} {a} leaves the safe area")
            for t2, b in placed[i + 1:]:
                if t != t2 and {t, t2} != {"mrp", "mrp struck out"} and inside[t] != t2 and inside[t2] != t:
                    self.assertFalse(v2.touch(a, b), f"{t} {a} and {t2} {b} overlap")
                if inside[t2] == t:
                    self.assertTrue(a[0] <= b[0] and a[1] <= b[1] and b[2] <= a[2] and b[3] <= a[3], f"{t2} {b} is outside the {t} {a}")

    def test_tampered(self):
        """Colours turned by 15 degrees, a blurred label, or a 3% smaller product: every still must fail."""
        for which in ("supermart", "tall-bottle", *(["real"] if real_photo() else [])):
            category, words, photo, cut = item_of(which)
            tpl, shop = v1.setup(category)[2], v2.shop_of(category)
            facts = item.analyse(cut)
            set_ = stills.set_for(cut, facts, tpl)
            h, w = cut.alpha.shape
            px = blur_details(cut, [], True) if which == "supermart" else cut.rgb.copy()
            if which == "tall-bottle":                                      # its printed label
                spot = np.s_[980 - cut.bbox[1]:1420 - cut.bbox[1], :]
                px[spot] = cv2.GaussianBlur(px[spot], (0, 0), 6)
            elif which == "real":
                px = blur_details(cut, item.close_ups(cut, facts), False)
            for what, bad in (("hue 15", replace(cut, rgb=v1.shift_hue(cut.rgb, 15))), ("label blurred", replace(cut, rgb=px)), ("3% smaller", v2.shrunk(cut))):
                for lay in stills.LAYOUTS:
                    img, box, _ = stills.compose(lay, tpl, shop, bad, facts, set_, "Test", {"mrp": "", **words})
                    r = self.check(img, photo, cut, box)
                    print(f"still {which:<12} {what:<14} {lay:<12} {r['result']}  mean {r['mean_diff']:>6}  over 12 {r['pct_over_12']:>8}%")
                    self.assertEqual(r["result"], "FAIL")

    def test_closing_slide(self):
        cut = photographic("gift-box")[2]
        tpl = v1.setup("crockery")[2]
        set_ = stills.set_for(cut, item.analyse(cut), tpl)
        with tempfile.TemporaryDirectory() as d:
            Image.new("RGBA", (900, 500), (200, 30, 30, 255)).save(f"{d}/logo.png")
            for shop in (v2.shop_of("crockery"), v2.shop_of("crockery", **LONG_SHOP), v2.shop_of("crockery", logo=f"{d}/logo.png")):
                img, placed = stills.closing(shop, set_)
                self.assertEqual(img.shape, (1350, 1080, 3))
                tags = {t for t, _ in placed}
                self.assertTrue({"logo" if shop["logo"] else "monogram", "name", "area", "address", "phone", "whatsapp", "order"} <= tags, tags)
                for i, (t, a) in enumerate(placed):
                    self.assertTrue(a[0] >= 60 and a[2] <= 1020 and a[1] >= 40 and a[3] <= 1310, f"{t} {a} is too near the edge")
                    for t2, b in placed[i + 1:]:
                        if t != t2 and {t, t2} != {"ring", "monogram"}:
                            self.assertFalse(v2.touch(a, b), f"{t} {a} and {t2} {b} overlap")

    def test_serif_letters_are_whole(self):
        """The serif font's strokes overlap. Drawn wrongly, the overlaps become holes, so count the holes."""
        for word, holes in (("Boa8", 6), ("KTXW", 0), ("469", 3)):
            m = cv2.copyMakeBorder((text.text_mask(word, 200, "serif") > 127).astype(np.uint8), 4, 4, 4, 4, cv2.BORDER_CONSTANT)
            areas = sorted(cv2.connectedComponentsWithStats(1 - m, connectivity=4)[2][1:, cv2.CC_STAT_AREA])[:-1]     # without the background
            self.assertEqual(sum(a >= 100 for a in areas), holes, f"{word}: {areas}")
            self.assertLess(sum(a for a in areas if a < 100), 30, f"{word}: {areas}")      # a pinched corner of a real opening
        text.missing.clear()
        text.text_mask("₹1,349 · Kuch khaas", 80, "serif")
        self.assertFalse(text.missing)


class Untouched(unittest.TestCase):
    """Nothing lies over the product at a hold: a frame before video compression passes the STRICT picture check."""

    def test_strict_check_on_raw_frames(self):
        for c in ("crockery", "fashion", *(["real"] if real_photo() else [])):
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

    def test_set_is_seen_from_the_products_angle(self):
        look = {c: v1.setup(c)[2]["motion"]["cinematic"]["set"] for c in v2.CATEGORIES}
        self.assertEqual([look[c]["kind"] for c in v2.CATEGORIES], ["stone", "studio", "counter", "wood"])
        edges = {}
        for angle in (3, 14.5, 22.8, 34, 60, 90):
            img, near, edge, spot = plate.make_set(look["crockery"], angle)
            edges[angle] = edge
            if edge:                                                        # in the picture itself: the darkest corner line is at that row
                self.assertLess(edge, spot)
                self.assertEqual(plate.surface_edge(near)[1], True)
                self.assertLess(abs(plate.surface_edge(near)[0] - edge), 0.03)
        print("table edge by camera angle:", {a: e and round(e, 3) for a, e in edges.items()})
        self.assertTrue(edges[3] > edges[14.5] > edges[22.8] > edges[34])
        self.assertIsNone(edges[60] or edges[90])

    def test_studio_has_no_edge(self):
        jumps = {}
        for c in ("fashion", "crockery"):
            img, _, edge, _ = plate.make_set(v1.setup(c)[2]["motion"]["cinematic"]["set"], 20)
            rows = cv2.GaussianBlur(img.mean(axis=2).astype(np.float32), (0, 0), 3).mean(axis=1)
            e = int(edge * 2400)
            jumps[c] = float(np.abs(np.diff(rows[e - 60:e + 60])).max())
        print(f"steepest step where the table would begin: {jumps}")
        self.assertLess(jumps["fashion"], 0.35)
        self.assertGreater(jumps["crockery"], 3 * jumps["fashion"])

    def test_crop_puts_the_spot_on_the_base(self):
        for shape in ((2400, 1350), (1067, 1600), (4000, 3000), (1200, 900)):
            for spot in (0.55, 0.734, 0.9):
                for base in (1290, 1331, 1420):
                    s, left, top = plate.crop_for(shape, spot, base)
                    self.assertAlmostEqual(spot * shape[0] * s - top, base + plate.EDGE, 3)
                    self.assertGreaterEqual(min(top, left), -0.01)
                    self.assertGreaterEqual(shape[0] * s - top, plate.H + 2 * plate.EDGE - 0.01)

    def test_developer_scene_photo_still_works(self):
        """--scene is hidden, but its depth model and table finder must keep working."""
        _, cut, tpl, _ = v1.setup("crockery")
        img, _, real, _ = plate.make_set(tpl["motion"]["cinematic"]["set"], 20)
        near, how = plate.depth(img)
        edge, found = plate.surface_edge(near)
        print(f"scene photo: real table edge {real:.3f}, found {edge:.3f} ({how})")
        self.assertTrue(found and abs(edge - real) < 0.03)
        self.assertIn("gradient", plate.depth(img, use_model=False)[1])

    def test_product_is_not_graded_but_the_scene_is(self):
        _, cut, tpl, _ = v1.setup("food")
        before = cut.rgb.copy(), cut.alpha.copy()
        look = tpl["motion"]["cinematic"]["set"]
        img = plate.make_set(look)[0]
        warm, cool, dark = (replace(cut, rgb=(cut.rgb * np.float32(k)).clip(0, 255).astype(np.uint8)) for k in ((1, 0.88, 0.72), (0.76, 0.9, 1), (0.4, 0.4, 0.4)))
        ratio = lambda k: (lambda m: m[0] / m[2])(plate.grade(img, k)[0].reshape(-1, 3).mean(axis=0))      # noqa: E731
        print(f"scene red/blue: beside a warm product {ratio(warm):.3f}, a cool one {ratio(cool):.3f}")
        self.assertGreater(ratio(warm), ratio(cool) * 1.03)
        self.assertLess(plate.grade(img, dark)[0].mean(), plate.grade(img, cut)[0].mean())
        facts = item.analyse(cut)
        cinema.under_layer(cut, facts, plate.build(tpl, cut, facts, 1400), True)
        self.assertTrue((cut.rgb == before[0]).all() and (cut.alpha == before[1]).all())

    def test_light_follows_the_product(self):
        """A product lit from the right gets a set lit from the right, and a shadow to the left."""
        _, cut, tpl, _ = v1.setup("crockery")
        w = cut.alpha.shape[1]
        for name, ramp in (("left", np.linspace(1, 0.45, w)), ("right", np.linspace(0.45, 1, w))):
            lit = replace(cut, rgb=(cut.rgb * ramp[None, :, None]).astype(np.uint8))
            facts = item.analyse(lit)
            self.assertEqual(facts["light_from"], name)
            set_ = plate.build(tpl, lit, facts, 1420)
            view = set_.picture[plate.EDGE:1100].mean(axis=(0, 2))
            self.assertEqual(view[:600].mean() > view[-600:].mean(), name == "left")
            under, place = cinema.under_layer(lit, facts, set_, False)
            a = under[..., 3].astype(float)
            x = (a.sum(axis=0) * np.arange(a.shape[1])).sum() / a.sum() * place["scale"] + place["x"] - w / 2
            print(f"product lit from the {name}: the shadow's middle is {x:+.0f}px from the product's middle")
            self.assertGreater(-set_.light * x, 20)

    def test_rim_of_light_is_outside_the_product(self):
        _, cut, tpl, _ = v1.setup("crockery")
        facts = item.analyse(cut)
        set_ = plate.build(tpl, cut, facts, 1420)
        pics = [cinema.under_layer(cut, facts, replace(set_, glow=g), False)[0].astype(int) for g in ("#FFFFFF", "#FF0000")]
        _, place = cinema.under_layer(cut, facts, set_, False)
        rim = np.abs(pics[0] - pics[1]).max(axis=2) > 0
        q = 1 / place["scale"]
        m = np.float32([[q, 0, -place["x"] * q], [0, q, -place["y"] * q]])
        product = cv2.warpAffine(cut.alpha, m, rim.shape[::-1], flags=cv2.INTER_AREA) > 0
        gap = cv2.distanceTransform((~product).astype(np.uint8), cv2.DIST_L2, 5)[rim].min()
        print(f"rim of light: {int(rim.sum())} dots, nearest is {gap:.1f}px outside the outline")
        self.assertGreater(rim.sum(), 500)
        self.assertGreaterEqual(gap, 1.0)


class Branding(unittest.TestCase):
    """The shop's name, area, address and numbers are complete, in the safe area, and never on the product."""

    def audit(self, slug, category, words, shop, index=0):
        job, *_ = cinematic(slug, category, words=words, shop=shop, index=index)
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

    def test_other_shapes(self):
        words = {"name": "Dinner Set", "price": "₹1,349", "mrp": "₹1,499", "offer": "10% OFF"}
        for which, index in (("crockery", 1), ("crockery", 2), ("food", 1), ("soft", 0), ("gift-box", 0), ("rubber-ball", 0), ("hanger-kurti", 0), *([("real", 0)] if real_photo() else [])):
            with self.subTest(which, index=index):
                self.audit(f"cine-{which}-{index}", which, words, v2.shop_of(item_of(which, index)[0]), index)

    def test_long_and_missing_words(self):
        shop = v2.shop_of("crockery", name="श्री लक्ष्मीनारायण क्रॉकरी एंड होम डेकोर भंडार", area="Old Station Road Industrial Extension Phase 2", city="Thiruvananthapuram",
                          address="Shop 00, Ground Floor, Demo Shopping Complex, Opposite Demo Bus Stand, Old Station Road", phone="+91 98XXX XXXXX", whatsapp="+91 98XXX XXXXX")
        self.audit("cine-long", "crockery", {"name": "Handpainted Rajasthani Terracotta Serving Bowl With Lid", "price": "₹1,49,999", "mrp": "₹1,99,999", "offer": "FLAT ₹20,000 OFF TODAY"}, shop)
        self.audit("cine-bare", "food", {"name": "", "price": "", "mrp": "", "offer": ""}, v2.shop_of("food"))


if __name__ == "__main__":
    motion.prepare()
    unittest.main()
