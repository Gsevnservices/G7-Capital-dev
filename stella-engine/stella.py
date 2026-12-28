"""STELLA: turn a folder of product photos into ready-to-post packs, on this computer.

    python stella.py --shop shops/demo-crockery.json --in samples/in --out output

Name a photo  dinner-set_rs1499.jpg  to put the name and price on the content.
A piece that fails the fidelity check is moved to a "rejected" folder.
"""
import argparse
import json
import re
import shutil
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageCms

from engine import caption, cutout, reel, scene, text, verify
from engine.formats import FORMATS, Box, fit_box
from engine.load import PHOTO_TYPES, load_photo

HERE = Path(__file__).resolve().parent
SRGB = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
REEL_CHECKS = (0, 4, 8)          # seconds
STILLS = ("post_1x1", "post_4x5", "status_9x16")


def load_shop(path):
    """Read a shop file and stop with a clear message if something is wrong."""
    shop = json.loads(Path(path).read_text(encoding="utf-8"))
    need = ("name", "city", "language", "handle", "accent", "accent2", "category", "default_offer")
    lacking = [k for k in need if k not in shop]
    if lacking:
        sys.exit(f"{path}: please add {', '.join(lacking)}")
    if shop["language"] not in caption.WORDS:
        sys.exit(f"{path}: language must be one of {', '.join(caption.WORDS)}")
    for k in ("accent", "accent2"):
        if not re.fullmatch(r"#[0-9A-Fa-f]{6}", shop[k]):
            sys.exit(f"{path}: {k} must look like #B0567E")
    tpl = HERE / "templates" / f"{shop['category']}.json"
    if not tpl.exists():
        sys.exit(f"{path}: category must be one of {', '.join(p.stem for p in (HERE / 'templates').glob('*.json'))}")
    return shop, json.loads(tpl.read_text(encoding="utf-8"))


def read_name(path, offer):
    """dinner-set_rs1499.jpg -> name 'Dinner Set', price '₹1,499'."""
    m = re.fullmatch(r"(.*?)(?:_rs(\d+))?", path.stem, re.IGNORECASE)
    name, price = m[1], m[2]
    # Camera names such as IMG_2041 or "WhatsApp Image 2026..." are not product names.
    if re.match(r"(img|dsc|pxl|image|photo|whatsapp|screenshot|\d)", name, re.IGNORECASE):
        name = ""
    name = " ".join(w[:1].upper() + w[1:] for w in re.split(r"[-_\s]+", name) if w)
    return {"name": name, "price": text.rupees(int(price)) if price else "", "offer": offer}


def make_pack(path, folder, shop, tpl, offer, session):
    """Everything for one photo. Returns the report that is saved as verify.json."""
    started = time.perf_counter()
    product = read_name(path, offer)
    photo = load_photo(path)
    cut = cutout.make_cutout(photo, session)
    seconds = {"cutout": round(time.perf_counter() - started, 1)}
    hang = tpl["surface"] == "wall"

    # Clear only the files Stella makes, so an old result can never be mistaken for a new one.
    folder.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(folder / "rejected", ignore_errors=True)
    names = [f"{f}.jpg" for f in STILLS] + ["reel_9x16.mp4", "caption.txt", "verify.json"]
    for n in names:
        (folder / n).unlink(missing_ok=True)

    results = {}

    # --- the three pictures ---
    t0 = time.perf_counter()
    for f in STILLS:
        fmt = FORMATS[f]
        box = fit_box(cut, fmt.product, hang)
        img = scene.still(tpl, cut, box, fmt.width, fmt.height)
        for _, patch, x, y in text.overlays(fmt, tpl, shop, product, img):
            text.blit(img, patch, x, y)
        out = folder / f"{f}.jpg"
        Image.fromarray(img).save(out, quality=95, subsampling=0, icc_profile=SRGB)
        # Check the file as saved, not the picture in memory.
        with Image.open(out) as saved:
            results[out.name] = verify.check(np.array(saved.convert("RGB")), photo, cut.alpha, cut.bbox, box)
    seconds["pictures"] = round(time.perf_counter() - t0, 1)

    # --- the reel: fits at its biggest zoom, so the product never leaves its area ---
    t0 = time.perf_counter()
    fmt = FORMATS["reel_9x16"]
    end = fit_box(cut, fmt.product, hang)
    l, t, r, b = fmt.product
    anchor = ((l + r) / 2, (t + b) / 2 if hang else b)
    z = tpl["reel"]["zoom"]
    start = Box(*end.zoomed(1 / z, *anchor).__dict__.values())
    out = folder / "reel_9x16.mp4"
    for quality in reel.QUALITY:                  # second, higher quality only if the first fails
        reel.make_reel(out, fmt, tpl, shop, product, cut, start, anchor, quality)
        frames = reel.read_frames(out, REEL_CHECKS, fmt.width, fmt.height)
        checks = {f"{s}s": verify.check(fr, photo, cut.alpha, cut.bbox, reel.box_at(s, start, anchor, tpl))
                  for s, fr in zip(REEL_CHECKS, frames)}
        passed = all(c["result"] == "PASS" for c in checks.values())
        if passed:
            break
    results[out.name] = {"result": "PASS" if passed else "FAIL", "video_quality": quality, "frames": checks}
    seconds["reel"] = round(time.perf_counter() - t0, 1)

    # --- caption ---
    (folder / "caption.txt").write_text(caption.make_caption(shop, product), encoding="utf-8")

    # --- anything that failed must not look ready to post ---
    for name, res in results.items():
        if res["result"] != "PASS":
            (folder / "rejected").mkdir(exist_ok=True)
            (folder / name).rename(folder / "rejected" / name)

    seconds["total"] = round(time.perf_counter() - started, 1)
    report = {"photo": path.name, "result": "PASS" if all(v["result"] == "PASS" for v in results.values()) else "FAIL",
              "please_check": cut.warnings, "product_scale": {f: round(fit_box(cut, FORMATS[f].product, hang).scale, 3) for f in FORMATS},
              "outputs": results, "seconds": seconds}
    (folder / "verify.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report


def main():
    ap = argparse.ArgumentParser(description="Stella: product photo to ready-to-post content")
    ap.add_argument("--shop", required=True, help="the shop file, e.g. shops/demo-crockery.json")
    ap.add_argument("--in", dest="folder", required=True, help="folder with product photos")
    ap.add_argument("--out", default="output", help="where the packs go")
    ap.add_argument("--offer", help='replace the shop\'s usual offer, e.g. "10%% OFF", or "none"')
    args = ap.parse_args()

    shop, tpl = load_shop(args.shop)
    offer = shop["default_offer"] if args.offer is None else args.offer
    offer = "" if offer.lower() == "none" else offer

    src = Path(args.folder)
    if not src.is_dir():
        sys.exit(f"Folder not found: {src}")
    files = sorted(p for p in src.iterdir() if p.is_file() and not p.name.startswith("."))
    photos = [p for p in files if p.suffix.lower() in PHOTO_TYPES]
    skipped = [p.name for p in files if p not in photos]
    if skipped:
        print(f"Skipped (only JPG, PNG and WEBP work; save HEIC photos as JPG first): {', '.join(skipped)}")
    if not photos:
        sys.exit(f"No photos found in {src}")

    session = cutout.new_session()
    failed, used = 0, set()
    for path in photos:
        slug = re.sub(r"[^\w\u0900-\u097F-]+", "-", path.stem).strip("-").lower() or "product"
        base, n = slug, 2
        while slug in used:                       # two photos with the same name
            slug, n = f"{base}-{n}", n + 1
        used.add(slug)
        print(f"{path.name} ...", flush=True)
        try:
            rep = make_pack(path, Path(args.out) / slug, shop, tpl, offer, session)
        except (ValueError, OSError) as e:        # one bad photo must not stop the rest
            print(f"  COULD NOT MAKE: {e}")
            failed += 1
            continue
        failed += rep["result"] != "PASS"
        print(f"  {rep['result']} in {rep['seconds']['total']}s -> {Path(args.out) / slug}")
        for w in rep["please_check"]:
            print(f"  please check: {w}")
        for name, res in rep["outputs"].items():
            if res["result"] != "PASS":
                print(f"  REJECTED {name}: {json.dumps(res)}")
    if text.missing:
        print(f"These characters could not be drawn and were left out: {' '.join(sorted(text.missing))}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
