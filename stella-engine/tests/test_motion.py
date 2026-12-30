"""Proves the version 2 reels are honest: real reels pass, tampered ones fail, text stays off the product.

Run from stella-engine:   .venv/bin/python tests/test_motion.py
One part only:            .venv/bin/python tests/test_motion.py Tampered
Uses the fake photos and their exact outlines, so the cut-out model is not needed. No picture is opened
by a person: everything is measured.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave
from dataclasses import replace
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
import test_verify as v1                                                    # noqa: E402
import stella                                                                # noqa: E402
from engine import caption, cutout, motion, posts, reel, text, verify      # noqa: E402
from engine.load import load_photo                                          # noqa: E402

TEMPLATES = ["HookReveal", "OfferBlast", "Collection"]
CATEGORIES = ["crockery", "fashion", "supermart", "food"]


def shop_of(category, **changes):
    return json.loads((ROOT / "shops" / f"demo-{category}.json").read_text(encoding="utf-8")) | changes


def tearDownModule():
    for folder in motion.JOBS.glob(f"test-{os.getpid()}-*"):
        shutil.rmtree(folder)


def products_of(category):
    """The three fake products of a category: list of (words, photo, exact cut-out)."""
    out = []
    folder = ROOT / "samples" / "fake"
    first = next((folder / category).glob("*.jpg")).name
    for path in sorted((folder / "sets" / category).glob("*.jpg"), key=lambda p: p.name != first):
        photo = load_photo(path)
        truth = folder / "truth" / f"{category if path.name == first else path.stem}.png"
        alpha = cutout.clean_mask(np.array(Image.open(truth)))
        ys, xs = np.where(alpha > 0)
        p = cutout.PAD
        bbox = (int(xs.min()) - p, int(ys.min()) - p, int(xs.max()) + 1 + p, int(ys.max()) + 1 + p)
        cut = cutout.Cutout(cutout.crop_padded(photo, bbox, True), cutout.crop_padded(alpha, bbox, False), bbox)
        name, price = path.stem.split("_rs")
        out.append(({"name": name.replace("-", " ").title(), "price": text.rupees(int(price)), "offer": "10% OFF"}, photo, cut))
    return out


def job_for(slug, category, items, templates, **extra):
    _, _, tpl, _ = v1.setup(category)
    shop = extra.pop("shop", None) or shop_of(category)
    return motion.write_job(f"test-{os.getpid()}-{slug}", shop, tpl, [(w, c) for w, _, c in items], templates, **extra)


def shrunk(cut):
    """3% smaller inside the same frame, still standing on the same spot."""
    h, w = cut.alpha.shape
    m = np.float32([[0.97, 0, 0.03 * w / 2], [0, 0.97, 0.03 * (h - cutout.PAD)]])
    return replace(cut, rgb=cv2.warpAffine(cut.rgb, m, (w, h), flags=cv2.INTER_AREA, borderMode=cv2.BORDER_REPLICATE),
                   alpha=cv2.warpAffine(cut.alpha, m, (w, h), flags=cv2.INTER_AREA))


def show(name, crf, checks):
    for when, r in checks.items():
        print(f"{name:<40}CRF {crf} {when:<16}{r['result']}  SSIM {r['ssim']:.4f}  area {r['worst_area']:>5}  drift {str(r['colour_drift_rgb']):<21}"
              f" hue {r['hue_shift_deg']:>5}  covered {r['product_covered_pct']}%", flush=True)


class Honest(unittest.TestCase):
    """An honest reel passes at every hold, by the engine's own rule: CRF 20, then one retry at CRF 16."""

    def test_every_template_and_category(self):
        with tempfile.TemporaryDirectory() as d:
            for c in CATEGORIES:
                items = products_of(c)
                job, boxes = job_for(f"honest-{c}", c, items, TEMPLATES)
                for t in TEMPLATES:
                    with self.subTest(c, template=t):
                        r = motion.make_reel(t, job, boxes, f"{d}/{c}-{t}.mp4", [(p, k) for _, p, k in items])
                        show(f"honest {t} {c}", r["crf"], r["frames"])
                        self.assertEqual({x["result"] for x in r["frames"].values()}, {"PASS"})


class Tampered(unittest.TestCase):
    """A changed product fails at EVERY hold and at BOTH qualities, so the retry can never rescue one.

    The cereal box is used (it has a printed label). In Collection all three products are changed.
    """

    def judge(self, what, change):
        w, photo, cut = products_of("supermart")[0]
        items = [(w, photo, change(cut))] * 3
        job, boxes = job_for(f"tampered-{what}", "supermart", items, TEMPLATES)
        with tempfile.TemporaryDirectory() as d:
            for t in TEMPLATES:
                for crf in motion.CRF:
                    with self.subTest(what, template=t, crf=crf):
                        motion.render(t, job, f"{d}/x.mp4", crf)
                        checks = motion.check(f"{d}/x.mp4", boxes[t]["holds"], [(photo, cut)] * 3)
                        show(f"{what} {t}", crf, checks)
                        self.assertEqual({x["result"] for x in checks.values()}, {"FAIL"})

    def test_hue_shift(self):
        self.judge("hue-15", lambda k: replace(k, rgb=v1.shift_hue(k.rgb, 15)))

    def test_blurred_label(self):
        self.judge("label-blurred", lambda k: replace(k, rgb=v1.blur_label(k)))

    def test_smaller(self):
        self.judge("3pc-smaller", shrunk)


class Position(unittest.TestCase):
    """boxes.mjs and the rendered picture agree on where the product is, within 1 pixel."""

    def test_rendered_place(self):
        key = np.array([255, 0, 255])                                       # a colour no template uses
        for c in ("supermart", "fashion"):
            w, photo, cut = products_of(c)[0]
            flat = replace(cut, rgb=np.broadcast_to(key.astype(np.uint8), cut.rgb.shape).copy())
            job, boxes = job_for(f"position-{c}", c, [(w, photo, flat)] * 3, TEMPLATES)
            ys, xs = np.where(cut.alpha >= 128)
            for t in TEMPLATES:
                hold = boxes[t]["holds"][0]
                with self.subTest(c, template=t), tempfile.TemporaryDirectory() as d:
                    subprocess.run(["node_modules/.bin/remotion", "still", "build", t, f"{d}/f.png", f"--frame={hold['frame']}",
                                    f"--props={job}", "--log=error"], cwd=motion.MOTION, check=True, capture_output=True)
                    img = np.array(Image.open(f"{d}/f.png").convert("RGB")).astype(int)
                    near = np.abs(img - key).max(axis=2) < 110               # at least about half product
                    fy, fx = np.where(near)
                    got = [fx.min(), fy.min(), fx.max() + 1, fy.max() + 1]
                    s = hold["scale"]
                    want = [hold["x"] + xs.min() * s, hold["y"] + ys.min() * s, hold["x"] + (xs.max() + 1) * s, hold["y"] + (ys.max() + 1) * s]
                    off = max(abs(a - b) for a, b in zip(got, want))
                    print(f"position {t} {c}: found {[int(v) for v in got]}, expected {[round(float(v), 1) for v in want]}, off by {off:.2f}px")
                    self.assertLessEqual(off, 1.0)


def touch(a, b):
    return min(a[2], b[2]) - max(a[0], b[0]) > 1 and min(a[3], b[3]) - max(a[1], b[1]) > 1


class Layout(unittest.TestCase):
    """Text stays between y=250 and y=1570, inside the sides, off the product and off other text."""

    def audit(self, slug, category, items, **extra):
        templates = TEMPLATES if items[0][0]["offer"] else ["HookReveal", "Collection"]
        job, _ = job_for(f"layout-{slug}", category, items, templates, **extra)
        done = subprocess.run(["node", "scripts/audit.mjs", str(job), *templates], cwd=motion.MOTION, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr[-800:])
        problems = set()
        for t, r in json.loads(done.stdout).items():
            last = r["total"] - 1
            self.assertGreaterEqual(len(r["frames"]), 4)
            for f, now in r["frames"].items():
                f = int(f)
                texts = [x for x in now["texts"] if f != last or x["tag"].startswith("end-")]   # end card covers the rest
                self.assertTrue(texts, f"{t} frame {f} has no text")
                for i, x in enumerate(texts):
                    l, top, r_, b = x["box"]
                    if l < 20 or r_ > 1060 or top < 248 or b > 1572:
                        problems.add(f"{t} frame {f}: {x['tag']} {x['text']!r} leaves the safe area {x['box']}")
                    for p in now["products"]:
                        if now["hold"] and touch(x["box"], p["box"]):
                            problems.add(f"{t} frame {f}: {x['tag']} {x['box']} is over product {p['index']} {p['box']}")
                    for y in texts[i + 1:]:
                        same = x["tag"].rstrip("0123456789") == y["tag"].rstrip("0123456789") and not x["tag"].startswith("grid")
                        if not same and touch(x["box"], y["box"]):
                            problems.add(f"{t} frame {f}: {x['tag']} and {y['tag']} overlap {x['box']} {y['box']}")
        print(f"layout {slug}: {'OK' if not problems else sorted(problems)}", flush=True)
        self.assertFalse(problems)

    def test_demo_shops(self):
        for c in CATEGORIES:
            with self.subTest(c):
                self.audit(c, c, products_of(c))

    def test_long_words(self):
        items = [({"name": "Handpainted Rajasthani Terracotta Serving Bowl With Lid", "price": "₹1,49,999", "offer": "FLAT ₹20,000 OFF TODAY"}, p, k)
                 for _, p, k in products_of("crockery")] * 2
        self.audit("long", "crockery", items, shop=shop_of("crockery", name="श्री लक्ष्मीनारायण क्रॉकरी एंड होम डेकोर भंडार", city="Thiruvananthapuram", handle="@shri.lakshmi.narayan.crockery"))

    def test_missing_words(self):
        items = [({"name": "", "price": "", "offer": ""}, p, k) for _, p, k in products_of("food")]
        self.audit("bare", "food", items, shop=shop_of("food", handle=""))


class Posts(unittest.TestCase):
    """New picture layouts: nothing covers the product, and the strict check passes."""

    def test_layouts(self):
        long = {"name": "Handpainted Rajasthani Terracotta Serving Bowl With Lid", "price": "₹1,49,999", "offer": "FLAT ₹20,000 OFF"}
        for c in CATEGORIES:
            _, _, tpl, _ = v1.setup(c)
            shop = shop_of(c)
            for n, (words, photo, cut) in enumerate(products_of(c)):
                for w in (words, long):
                    for which, lay in posts.LAYOUTS.items():
                        with self.subTest(c, layout=which, product=w["name"]):
                            plain = which == "cover"
                            img, box, placed = posts.compose(which, tpl, shop, cut, motion.hook_line(tpl, shop, w), "" if plain else w["name"], "" if plain else w["price"], w["offer"])
                            pad = cutout.PAD * box.scale
                            product = (box.x + pad, box.y + pad, box.x + cut.alpha.shape[1] * box.scale - pad, box.y + cut.alpha.shape[0] * box.scale - pad)
                            for what, area in placed:
                                self.assertFalse(touch(area, product), f"{what} {area} is over the product {product}")
                                self.assertTrue(area[0] >= 0 and area[1] >= 0 and area[2] <= lay.width and area[3] <= lay.height, f"{what} {area} is cut off")
                                if which == "status_9x16" and what not in ("band", "band line", "strip"):
                                    self.assertTrue(250 <= area[1] and area[3] <= 1572, f"{what} {area} leaves the safe area")
                            for i, (a, x) in enumerate(placed):
                                for b, y in placed[i + 1:]:
                                    if not {a, b} & {"band", "band line", "strip"} and a != b:
                                        self.assertFalse(touch(x, y), f"{a} {x} and {b} {y} overlap")
                            with tempfile.NamedTemporaryFile(suffix=".jpg") as f:
                                Image.fromarray(img).save(f.name, quality=95, subsampling=0)
                                r = verify.check(np.array(Image.open(f.name)), photo, cut.alpha, cut.bbox, box)
                            self.assertEqual(r["result"], "PASS", r)
            print(f"posts {c}: 3 products x 2 texts x {len(posts.LAYOUTS)} layouts OK", flush=True)


class Prices(unittest.TestCase):
    """The price in the photo name is what the customer pays. A struck-out price needs _mrp. Offers never change a price."""

    def test_photo_names(self):
        for stem, want in {"dinner-set_rs1349_mrp1499": ("Dinner Set", "₹1,349", "₹1,499"), "dinner-set_rs1499": ("Dinner Set", "₹1,499", ""),
                           "Dinner-Set_RS1349_MRP1499": ("Dinner Set", "₹1,349", "₹1,499"), "dinner-set": ("Dinner Set", "", ""),
                           "dinner-set_rs1499_mrp1499": ("Dinner Set", "₹1,499", ""), "dinner-set_rs1499_mrp999": ("Dinner Set", "₹1,499", "")}.items():
            got = stella.read_name(Path(f"{stem}.jpg"), "10% OFF")
            self.assertEqual((got["name"], got["price"], got["mrp"]), want, stem)

    def test_offer_blast_and_captions(self):
        shop = shop_of("crockery")
        _, photo, cut = products_of("crockery")[0]
        for stem, struck in (("vase_rs1349_mrp1499", ["MRP ₹1,499"]), ("vase_rs1499", [])):
            for offer in ("10% OFF", "₹200 OFF"):
                words = stella.read_name(Path(f"{stem}.jpg"), offer)
                job, _ = job_for(f"price-{len(struck)}", "crockery", [(words, photo, cut)], ["OfferBlast"])
                out = subprocess.run(["node", "scripts/audit.mjs", str(job), "OfferBlast"], cwd=motion.MOTION, check=True, capture_output=True, text=True).stdout
                seen = {(x["tag"], x["text"]) for f in json.loads(out)["OfferBlast"]["frames"].values() for x in f["texts"]}
                self.assertEqual(sorted({t for tag, t in seen if tag == "old"}), struck)
                self.assertEqual({t for tag, t in seen if tag == "price"}, {words["price"]})
                for words_out in (caption.make_caption(shop, words), caption.make_set_caption(shop, "All", [words])):
                    self.assertIn(words["price"], words_out)
                    self.assertEqual("MRP" in words_out, bool(struck))
                    self.assertFalse({"₹1,214", "₹1,149", "₹1,299"} & set(words_out.replace("(", " ").split()), "a price was worked out from the offer")
        print("prices: only the photo name decides them OK")


class Music(unittest.TestCase):
    """A made-up drum track: cuts and the price slam land on its beats, and it fades out."""

    def test_beats(self):
        rate, bpm = 22050, 104
        t = np.arange(16 * rate) / rate
        since = (t - 0.25) % (60 / bpm)
        kick = np.sin(2 * np.pi * 70 * since) * np.exp(-since * 22) * (t >= 0.25) * 0.8
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            with wave.open(str(d / "drum.wav"), "wb") as f:
                f.setnchannels(1), f.setsampwidth(2), f.setframerate(rate)
                f.writeframes((kick * 32000).astype(np.int16).tobytes())
            (d / "index.json").write_text(json.dumps({"tracks": [{"file": "drum.wav", "categories": ["supermart"]}]}))
            items = products_of("supermart")
            job, _ = job_for("music", "supermart", items, TEMPLATES, music_folder=d)
            found = json.loads(job.read_text())["beats"]
            real = 0.25 + np.arange(0, 28) * 60 / bpm
            worst = max(np.abs(real - b).min() for b in found)
            print(f"music: {len(found)} beats found, furthest from a real beat {worst * 1000:.0f} ms")
            self.assertGreater(len(found), 15)
            self.assertLess(worst, 0.07)
            code = ("import {loadTemplates} from './scripts/load.mjs'; import {readFileSync} from 'fs';"
                    "const m = await loadTemplates(); const p = JSON.parse(readFileSync(process.argv[1]));"
                    "console.log(JSON.stringify({cuts: m.collectionTimes(p).cuts, price: m.hookTimes(p).price}))")
            times = json.loads(subprocess.run(["node", "--input-type=module", "-e", code, str(job)], cwd=motion.MOTION, check=True, capture_output=True, text=True).stdout)
            for f in [*times["cuts"], times["price"]]:
                self.assertLessEqual(min(abs(f - b * 30) for b in found), 0.51, f"frame {f} is not on a beat")
            print(f"music: cuts at frames {times['cuts']} and price slam at {times['price']} are all on beats")

            motion.render("Collection", job, d / "x.mp4", 20)
            pcm = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(d / "x.mp4"), "-ac", "1", "-ar", "22050", "-f", "s16le", "-"], check=True, capture_output=True).stdout
            sound = np.abs(np.frombuffer(pcm, np.int16).astype(float))
            level = lambda a, b: float(np.sqrt((sound[int(a * rate):int(b * rate)] ** 2).mean()))      # noqa: E731
            early, late = level(2, 7), level(9.4, 9.9)
            print(f"music: loudness {early:.0f} in the reel, {late:.0f} in its last half second")
            self.assertGreater(early, 500)
            self.assertLess(late, early * 0.3)

    def test_no_track_is_fine(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(motion.music.pick("food", "x", Path(d)))


if __name__ == "__main__":
    if not (ROOT / "samples/fake/sets").exists():
        sys.exit("Run samples/fake/make_fakes.py first")
    motion.prepare()
    unittest.main()
