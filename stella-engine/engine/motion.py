"""MOTION: hands the cut-out and the words to the Remotion templates in motion/, then checks the result.

Python never works out where the product is. It asks motion/scripts/boxes.mjs, which runs the same
productBox() as the templates, and gives those places to the fidelity check.
"""
import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from . import music, reel, verify
from .cutout import PAD

ROOT = Path(__file__).resolve().parent.parent
MOTION = ROOT / "motion"
JOBS = MOTION / "public" / "jobs"
BUILD = MOTION / "build"
CRF = reel.CRF                                   # 20 first, 16 only if the check fails
STEPS = {"Cinematic": (20, 18, 16)}               # its product is smaller on screen, so a middle step saves file size
FILES = {"Cinematic": "reel_cinematic.mp4", "HookReveal": "reel_hookreveal.mp4", "OfferBlast": "reel_offerblast.mp4", "Collection": "reel_collection.mp4"}
ORDER = "DM to order"
W, H = 1080, 1920
GRAPHICS = {"Cinematic": ["--gl=angle"]}         # its moving background is drawn by the graphics chip


class MotionError(RuntimeError):
    """Remotion is missing or could not make a reel."""


def _run(cmd, what):
    # local-only.mjs keeps Remotion's web server, which serves the shop's photos, on this computer.
    env = os.environ | {"NODE_OPTIONS": f"--import={(MOTION / 'scripts' / 'local-only.mjs').as_uri()}"}
    done = subprocess.run(cmd, cwd=MOTION, capture_output=True, text=True, env=env)
    if done.returncode:
        raise MotionError(f"{what} failed:\n{(done.stderr or done.stdout).strip()[-1500:]}")
    return done.stdout


def prepare():
    """Get Remotion ready once per run: its Chrome, and the templates packed for rendering."""
    if not (MOTION / "node_modules" / ".bin" / "remotion").exists():
        raise MotionError("Remotion is not installed yet. Run: cd motion && npm ci")
    _run(["node", "scripts/browser.mjs"], "Getting Remotion's Chrome")
    JOBS.mkdir(parents=True, exist_ok=True)
    sources = [p for d in (MOTION / "src", ROOT / "fonts") for p in d.rglob("*") if p.is_file()]
    sources += [MOTION / "package-lock.json", MOTION / "remotion.config.ts"]
    done = BUILD / "index.html"
    if not done.exists() or done.stat().st_mtime < max(p.stat().st_mtime for p in sources):
        shutil.rmtree(BUILD, ignore_errors=True)
        # Without the empty folder, Remotion first copies every old job. iCloud may have moved those off this Mac, and then it waits forever.
        with tempfile.TemporaryDirectory() as empty:
            _run(["node_modules/.bin/remotion", "bundle", "src/index.ts", f"--out-dir={BUILD}", f"--public-dir={empty}", "--log=error"], "Packing the templates")
        # New jobs must be visible without packing again, so the packed copy looks at the live folder (next to BUILD).
        shutil.rmtree(BUILD / "public", ignore_errors=True)
        (BUILD / "public").symlink_to("../public")


# ---------- words ----------
def hook_line(tpl, shop, product):
    """The opening line, from the category template, filled only with the shop's own facts."""
    kind = "plain" if not product["name"] else "full" if product["price"] else "no_price"
    return tpl["motion"]["hooks"][shop["language"]][kind].format(**product)


# ---------- the job folder ----------
def rest_place(cut, item):
    """Size and place of a Cinematic product at rest, from the same code the template uses (product.ts)."""
    h, w = cut.alpha.shape
    return json.loads(_run(["node", "scripts/place.mjs", json.dumps({"w": w, "h": h, "pad": PAD, "item": item})], "Working out the product's size"))


def _silhouette(cut):
    """Blurred, quarter-size outline in black: the soft shadow behind the product."""
    margin = int(round(0.12 * max(cut.alpha.shape) / 4)) * 4
    big = cv2.copyMakeBorder(cut.alpha, *[margin] * 4, cv2.BORDER_CONSTANT, value=0)
    small = cv2.resize(big, (big.shape[1] // 4, big.shape[0] // 4), interpolation=cv2.INTER_AREA)
    return cv2.GaussianBlur(small, (0, 0), max(0.035 * max(small.shape), 1)), margin


def _sharp(cut, scale):
    """The original pixels resized once, evenly, to exactly the size used at a hold."""
    h, w = cut.alpha.shape
    size = (int(w * scale), int(h * scale))
    part = (0, 0, min(size[0] / scale, w), min(size[1] / scale, h))
    rgb, a = (Image.fromarray(x).resize(size, Image.Resampling.LANCZOS, box=part) for x in (cut.rgb, cut.alpha))
    return Image.merge("RGBA", (*rgb.split(), a))


def write_job(slug, shop, tpl, items, templates, title=None, music_folder=music.FOLDER, extras=None, smooth=None):
    """items: list of (product words, Cutout). Writes everything the templates need; returns (job file, boxes).

    extras(folder, slug): writes more pictures into the job folder and returns more job facts (Cinematic).
    smooth(picture): softens the edge of close-ups (Cinematic).
    """
    folder = JOBS / slug
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    products = []
    for i, (words, cut) in enumerate(items):
        Image.fromarray(np.dstack([cut.rgb, cut.alpha])).save(folder / f"product{i}.png", compress_level=1)
        soft, margin = _silhouette(cut)
        ink = [int(tpl["shadow"][k:k + 2], 16) for k in (1, 3, 5)]
        dark = np.dstack([np.full_like(soft, c) for c in ink] + [soft])
        Image.fromarray(dark).save(folder / f"shadow{i}.png")
        h, w = cut.alpha.shape
        products.append({"name": words["name"], "price": words["price"], "src": f"jobs/{slug}/product{i}.png",
                         "shadow": f"jobs/{slug}/shadow{i}.png", "shadowMargin": margin, "w": w, "h": h, "pad": PAD,
                         "base": list(cut.base_span()), "sharp": {}})

    first = items[0][0]
    track = music.pick(shop["category"], slug, music_folder)
    job = {"shop": {k: shop[k] for k in ("name", "city", "area", "address", "phone", "whatsapp", "handle", "accent", "accent2")},
           "style": {"bg": [tpl["bg_top"], tpl["bg_bottom"]], "glow": tpl["glow"], "surface": tpl["surface"],
                     "surfaceTop": tpl["surface_top"], "surfaceSide": tpl["surface_side"], "shadow": tpl["shadow"],
                     "pattern": tpl["motion"]["pattern"], "sticker": tpl["motion"]["sticker"]},
           "text": {"hook": hook_line(tpl, shop, first), "title": title or f"New arrivals at {shop['name']}", "order": ORDER,
                    "offer": first["offer"], "mrp": first.get("mrp", "")},
           "festival": shop.get("festival", ""), "products": products, "beats": [], "music": "", "musicStart": 0}
    if track:
        shutil.copyfile(track["path"], folder / f"music{track['path'].suffix.lower()}")
        job |= {"music": f"jobs/{slug}/music{track['path'].suffix.lower()}", "musicStart": track["start"],
                "beats": list(music.beats(str(track["path"]), track["start"]))}

    if extras:
        job |= extras(folder, slug)

    path = folder / "job.json"
    path.write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
    boxes = json.loads(_run(["node", "scripts/boxes.mjs", str(path), *templates], "Working out the product's place"))
    for t in templates:                              # exact-size copies for the holds
        for hold in boxes[t]["holds"]:
            sharp = products[hold["product"]]["sharp"]
            if hold["key"] not in sharp:
                name = f"sharp{hold['product']}_{hold['key']}.png"
                pic = _sharp(items[hold["product"]][1], hold["scale"])
                (smooth(pic) if smooth and hold.get("window") else pic).save(folder / name, compress_level=1)
                sharp[hold["key"]] = f"jobs/{slug}/{name}"
    path.write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
    return path, boxes


# ---------- rendering and checking ----------
def render(template, job, out, crf):
    _run(["node_modules/.bin/remotion", "render", str(BUILD), template, str(Path(out).resolve()), f"--props={job}",
          "--codec=h264", f"--crf={crf}", "--color-space=bt709", "--pixel-format=yuv420p", "--image-format=png",
          *GRAPHICS.get(template, []), f"--concurrency={min(max((os.cpu_count() or 4) // 2, 1), 6)}", "--log=error"], f"Rendering {template}")


class _Box:
    """A place from boxes.mjs, in the form verify.py expects."""
    def __init__(self, hold):
        self.x, self.y, self.scale = hold["x"], hold["y"], hold["scale"]


def check(out, holds, originals):
    """Reel check at every hold frame, for every product on show. originals: list of (photo, Cutout)."""
    frames = sorted({h["frame"] for h in holds})
    pictures = dict(zip(frames, reel.read_frames(out, [f / reel.FPS for f in frames], W, H)))
    results = {}
    for h in holds:
        photo, cut = originals[h["product"]]
        key = f"{h['frame'] / reel.FPS:.1f}s" + (f" product {h['product'] + 1}" if len(originals) > 1 else "") + (f" {h['label']} {h['scale']:.2f}x" if h.get("label") else "")
        results[key] = verify.check_video(pictures[h["frame"]], photo, cut.alpha, cut.bbox, _Box(h), h.get("window"))
    return results


def make_reel(template, job, boxes, out, originals, rendered=lambda: None):
    """Render, check, and render again at higher quality only if the check failed. `rendered` is called before each check."""
    started = time.perf_counter()
    for crf in STEPS.get(template, CRF):
        render(template, job, out, crf)
        rendered()
        checks = check(out, boxes[template]["holds"], originals)
        passed = all(c["result"] == "PASS" for c in checks.values())
        if passed:
            break
    return {"result": "PASS" if passed else "FAIL", "crf": crf, "seconds_long": boxes[template]["frames"] / reel.FPS,
            "size_mb": round(Path(out).stat().st_size / 1e6, 2), "render_seconds": round(time.perf_counter() - started, 1),
            "frames": checks}
