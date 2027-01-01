"""STELLA: turn a folder of product photos into ready-to-post packs, on this computer.

    python stella.py --shop shops/demo-crockery.json --in samples/in --out output --template all

Each photo gets pictures and two reels. Three or more photos also get one Collection reel and a carousel.

    python stella.py --shop shops/demo-crockery.json --in photo.jpg --out output/review --template cinematic

The Cinematic reel, post and Status picture are made only when asked for by name. They need only the product
photo: the set behind it is drawn to suit the item. Three or more photos also get a carousel in the same style.

Name a photo  dinner-set_rs1349.jpg  to put the name and price on the content. The price is always what the
customer pays. Add the MRP, as in  dinner-set_rs1349_mrp1499.jpg,  to show it struck out.
A piece that fails the fidelity check is moved to a "rejected" folder.
"""
import argparse
import json
import re
import shutil
import sys
import time
import zlib
from pathlib import Path

import numpy as np
from PIL import Image, ImageCms

from engine import caption, cinema, cutout, item, motion, plate, posts, stills, text, verify
from engine.load import PHOTO_TYPES, load_photo

HERE = Path(__file__).resolve().parent
SRGB = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
STILLS = ("post_1x1", "post_4x5", "status_9x16")
TEMPLATES = {"hookreveal": "HookReveal", "collection": "Collection", "offerblast": "OfferBlast"}
SET_FOLDER = "collection"        # the folder for the Collection reel and the carousel
CINEMATIC_SET = "carousel"       # the folder for the Cinematic carousel
CINEMATIC_STILLS = ("post_4x5", "status_9x16")
REEL_MIN, REEL_MAX, SLIDES_MAX = 3, 6, 18       # Instagram allows 20 slides: cover + 18 + closing


def load_shop(path):
    """Read a shop file and stop with a clear message if something is wrong."""
    shop = json.loads(Path(path).read_text(encoding="utf-8"))
    need = ("name", "city", "area", "address", "phone", "whatsapp", "language", "handle", "accent", "accent2", "category", "default_offer")
    never_blank = ("name", "area", "address", "phone", "whatsapp")
    lacking = [k for k in need if k not in shop or (k in never_blank and not str(shop[k]).strip())]
    if lacking:
        sys.exit(f"{path}: please add {', '.join(lacking)}")
    for k in ("phone", "whatsapp"):              # a real shop must never go out with a made-up number
        shop[k] = str(shop[k]).strip()
        if not shop.get("_demo") and not re.fullmatch(r"\+?\d[\d\s-]{8,16}\d", shop[k]):
            sys.exit(f"{path}: {k} must be a real phone number")
    if shop.get("logo"):
        logo = (Path(path).parent / shop["logo"]).resolve()
        if logo.suffix.lower() != ".png" or not logo.is_file():
            sys.exit(f"{path}: logo must be a PNG file next to the shop file, or blank")
        shop["logo"] = str(logo)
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
    """dinner-set_rs1349_mrp1499.jpg -> name 'Dinner Set', price '₹1,349', mrp '₹1,499'.

    The price is what the customer pays. Nothing is ever worked out from the offer.
    """
    m = re.fullmatch(r"(.*?)(?:_rs(\d+)(?:_mrp(\d+))?)?", path.stem, re.IGNORECASE)
    name, price, mrp = m[1], m[2], m[3]
    if mrp and int(mrp) <= int(price):
        print(f"  note: the MRP in {path.name} is not higher than the price, so it is not shown")
        mrp = None
    # Camera names such as IMG_2041 or "WhatsApp Image 2026..." are not product names.
    if re.match(r"(img|dsc|pxl|image|photo|whatsapp|screenshot|\d)", name, re.IGNORECASE):
        name = ""
    name = " ".join(w[:1].upper() + w[1:] for w in re.split(r"[-_\s]+", name) if w)
    return {"name": name, "price": text.rupees(int(price)) if price else "", "mrp": text.rupees(int(mrp)) if mrp else "", "offer": offer}


def clear(folder, names):
    """Remove only files Stella makes, so an old result can never be mistaken for a new one."""
    folder.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(folder / "rejected", ignore_errors=True)
    for n in names:
        (folder / n).unlink(missing_ok=True)


def save_checked(img, out, photo=None, cut=None, box=None):
    """Save a picture, then check the file as saved, not the picture in memory."""
    Image.fromarray(img).save(out, quality=95, subsampling=0, icc_profile=SRGB)
    if photo is None:
        return {"result": "PASS", "note": "no product on this slide"}
    with Image.open(out) as saved:
        return verify.check(np.array(saved.convert("RGB")), photo, cut.alpha, cut.bbox, box)


def finish(folder, results, report):
    """Move anything that failed to "rejected", and write verify.json."""
    for name, res in results.items():
        if res["result"] != "PASS":
            (folder / "rejected").mkdir(exist_ok=True)
            (folder / name).rename(folder / "rejected" / name)
    report["result"] = "PASS" if all(v["result"] == "PASS" for v in results.values()) else "FAIL"
    report["outputs"] = results
    (folder / "verify.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report


def job_name(shop_file, slug):
    """A plain-letters name for the working folder, because it becomes part of a web address."""
    plain = re.sub(r"[^a-z0-9]+", "-", slug.lower()).strip("-")
    if re.search(r"[^a-z0-9_-]", slug.lower()):        # letters were lost (Hindi names): add a short code
        plain = f"{plain}-{zlib.crc32(slug.encode()):08x}".strip("-")
    return f"{re.sub(r'[^a-z0-9]+', '-', Path(shop_file).stem.lower())}-{plain}"


def make_pack(path, folder, shop, tpl, offer, session, templates, job):
    """Everything for one photo. Returns (report, product words, photo, cut-out)."""
    started = time.perf_counter()
    product = read_name(path, offer)
    photo = load_photo(path)
    cut = cutout.make_cutout(photo, session)
    seconds = {"cutout": round(time.perf_counter() - started, 1)}
    reels = [t for t in ("HookReveal", "OfferBlast") if t in templates]
    notes = []
    if "OfferBlast" in reels and not offer:
        reels.remove("OfferBlast")
        notes.append("no OfferBlast reel, because there is no offer")
    clear(folder, [f"{f}.jpg" for f in STILLS] + [motion.FILES[t] for t in ("HookReveal", "OfferBlast")]
          + ["reel_9x16.mp4", "caption.txt", "verify.json"])               # reel_9x16.mp4 is from version 1
    results = {}

    # --- the three pictures ---
    t0 = time.perf_counter()
    hook = motion.hook_line(tpl, shop, product)
    for f in STILLS:
        img, box, _ = posts.compose(f, tpl, shop, cut, hook, product["name"], product["price"], offer)
        results[f"{f}.jpg"] = save_checked(img, folder / f"{f}.jpg", photo, cut, box)
    seconds["pictures"] = round(time.perf_counter() - t0, 1)

    # --- the reels ---
    if reels:
        job_file, boxes = motion.write_job(job, shop, tpl, [(product, cut)], reels)
        for t in reels:
            results[motion.FILES[t]] = motion.make_reel(t, job_file, boxes, folder / motion.FILES[t], [(photo, cut)])

    (folder / "caption.txt").write_text(caption.make_caption(shop, product), encoding="utf-8")
    seconds["total"] = round(time.perf_counter() - started, 1)
    report = finish(folder, results, {"photo": path.name, "result": "", "please_check": cut.warnings, "notes": notes, "seconds": seconds})
    return report, product, photo, cut


def make_cinematic(path, folder, shop, tpl, offer, session, job, scene_path=None, name=None, price=None, step=lambda name: None):
    """One Cinematic reel, two pictures, the caption and the check report. Returns (report, what the carousel needs).

    `step` is told what starts: cutout, scene, reel, checking. The render worker passes this on to the shop's page.
    """
    started = time.perf_counter()
    product = read_name(path, offer)
    if name is not None:
        product["name"] = name
    if price is not None:
        product |= {"price": text.rupees(price), "mrp": ""}
    photo = load_photo(path, 4096)                 # more of the original detail, for the close-ups
    step("cutout")
    cut = cutout.make_cutout(photo, session)
    seconds = {"cutout": round(time.perf_counter() - started, 1)}
    step("scene")
    reel = motion.FILES["Cinematic"]
    clear(folder, [reel, *(f"{f}.jpg" for f in CINEMATIC_STILLS), "caption.txt", "verify.json"])
    t0 = time.perf_counter()
    facts = item.analyse(cut, tpl["surface"] == "wall")
    spots = item.close_ups(cut, facts)
    place = motion.rest_place(cut, facts)
    scene = plate.build(tpl, cut, facts, place["baseY"], scene_path)
    job_file, boxes = motion.write_job(job, shop, tpl, [(product, cut)], ["Cinematic"],
                                       extras=cinema.extras(cut, facts, spots, place, shop, tpl, scene), smooth=cinema.smooth_edge)
    seconds["scene"] = round(time.perf_counter() - t0, 1)
    notes = []
    if not spots:
        why = f"no part of the photo is sharp enough for close-ups (usable zoom {facts['usable_zoom']}x, 1.2x is needed)" if facts["usable_zoom"] < 1.2 else "only one small part of the photo is sharp enough for a close-up"
        notes.append(f"{why}, so there is one slow push-in on the whole item instead")
    ground, rest = boxes["Cinematic"]["ground"], boxes["Cinematic"]["rest"]
    on_screen = {"width_pct": round(rest["width"] / 10.8, 1), "height_pct": round(rest["height"] / 19.2, 1), "scale": round(rest["scale"], 3),
                 "limited_by": rest["limited_by"], "opening_width_pct": round(rest["width"] * rest["open"] / 10.8, 1), "opening_height_pct": round(rest["height"] * rest["open"] / 19.2, 1),
                 "base_row": rest["baseY"], **ground}
    step("reel")
    results = {reel: motion.make_reel("Cinematic", job_file, boxes, folder / reel, [(photo, cut)], lambda: step("checking"))}

    # --- the pictures, on the same set ---
    t0 = time.perf_counter()
    set_ = stills.set_for(cut, facts, tpl)
    for f in CINEMATIC_STILLS:
        img, box, _ = stills.compose(f, tpl, shop, cut, facts, set_, tpl["motion"]["cinematic"][shop["language"]], product)
        results[f"{f}.jpg"] = save_checked(img, folder / f"{f}.jpg", photo, cut, box)
    seconds["pictures"] = round(time.perf_counter() - t0, 1)
    (folder / "caption.txt").write_text(caption.make_caption(shop, product), encoding="utf-8")
    seconds["total"] = round(time.perf_counter() - started, 1)
    report = finish(folder, results, {"photo": path.name, "result": "", "please_check": cut.warnings, "notes": notes,
                                      "item": facts, "size_on_screen": on_screen, "set": scene.facts,
                                      "close_ups": spots or "one slow push-in on the whole item", "seconds": seconds})
    return report, (product, photo, cut, facts)


def make_cinematic_set(items, count, folder, shop, tpl):
    """The carousel in the Cinematic style: cover, one slide per product, end card. items: (words, photo, cut-out, item facts)."""
    started = time.perf_counter()
    clear(folder, [p.name for p in folder.glob("carousel_*.jpg")] + ["caption.txt", "verify.json"])
    results, title = {}, f"New arrivals at {shop['name']}"
    for i, (words, photo, cut, facts) in enumerate(items, 2):
        set_ = stills.set_for(cut, facts, tpl)
        todo = [("cover", 1, title), ("post_4x5", 2, words["name"] or title)] if i == 2 else [("post_4x5", i, words["name"] or title)]
        for which, n, headline in todo:
            img, box, _ = stills.compose(which, tpl, shop, cut, facts, set_, headline, words)
            results[f"carousel_{n:02}.jpg"] = save_checked(img, folder / f"carousel_{n:02}.jpg", photo, cut, box)
    last = f"carousel_{len(items) + 2:02}.jpg"
    results[last] = save_checked(stills.closing(shop, set_)[0], folder / last)
    notes = [f"the carousel shows the first {len(items)} of {count} products"] if count > len(items) else []
    (folder / "caption.txt").write_text(caption.make_set_caption(shop, title, [w for w, *_ in items]), encoding="utf-8")
    return finish(folder, results, {"products": [w["name"] for w, *_ in items], "result": "", "please_check": [], "notes": notes,
                                    "seconds": {"total": round(time.perf_counter() - started, 1)}})


def make_set(items, folder, shop, tpl, offer, templates, job):
    """One Collection reel and one carousel for the whole folder. items: (words, photo, cut-out)."""
    started = time.perf_counter()
    old = [p.name for p in folder.glob("carousel_*.jpg")] if folder.exists() else []
    clear(folder, old + [motion.FILES["Collection"], "caption.txt", "verify.json"])
    results, notes = {}, []
    title = f"New arrivals at {shop['name']}"

    if "Collection" in templates:
        some = items[:REEL_MAX]
        if len(items) > REEL_MAX:
            notes.append(f"the reel shows the first {REEL_MAX} of {len(items)} products")
        job_file, boxes = motion.write_job(job, shop, tpl, [(w, c) for w, _, c in some], ["Collection"], title)
        name = motion.FILES["Collection"]
        results[name] = motion.make_reel("Collection", job_file, boxes, folder / name, [(p, c) for _, p, c in some])

    # --- carousel: cover, one slide per product, closing ---
    slides = items[:SLIDES_MAX]
    if len(items) > SLIDES_MAX:
        notes.append(f"the carousel shows the first {SLIDES_MAX} of {len(items)} products")
    words, photo, cut = slides[0]
    img, box, _ = posts.compose("cover", tpl, shop, cut, motion.hook_line(tpl, shop, words), offer=offer, strip_right="Swipe »")
    results["carousel_01.jpg"] = save_checked(img, folder / "carousel_01.jpg", photo, cut, box)
    for i, (words, photo, cut) in enumerate(slides, 2):
        img, box, _ = posts.compose("post_4x5", tpl, shop, cut, words["name"] or title, price=words["price"])
        results[f"carousel_{i:02}.jpg"] = save_checked(img, folder / f"carousel_{i:02}.jpg", photo, cut, box)
    last = f"carousel_{len(slides) + 2:02}.jpg"
    results[last] = save_checked(posts.closing(shop, motion.ORDER), folder / last)

    (folder / "caption.txt").write_text(caption.make_set_caption(shop, title, [w for w, _, _ in slides]), encoding="utf-8")
    return finish(folder, results, {"products": [w["name"] for w, _, _ in items], "result": "", "please_check": [], "notes": notes,
                                    "seconds": {"total": round(time.perf_counter() - started, 1)}})


def tell(rep, folder):
    """Print one result. Returns 1 if anything failed."""
    print(f"  {rep['result']} in {rep['seconds']['total']}s -> {folder}")
    for w in rep["please_check"]:
        print(f"  please check: {w}")
    for n in rep["notes"]:
        print(f"  note: {n}")
    for name, res in rep["outputs"].items():
        if res["result"] != "PASS":
            print(f"  REJECTED {name}: {json.dumps(res, ensure_ascii=False)}")
    return rep["result"] != "PASS"


def main():
    ap = argparse.ArgumentParser(description="Stella: product photo to ready-to-post content")
    ap.add_argument("--shop", required=True, help="the shop file, e.g. shops/demo-crockery.json")
    ap.add_argument("--in", dest="folder", required=True, help="folder with product photos, or one photo")
    ap.add_argument("--out", default="output", help="where the packs go")
    ap.add_argument("--template", default="all", choices=[*TEMPLATES, "all", "cinematic"], help="which reel to make (default: all, which does not include cinematic)")
    ap.add_argument("--scene", help=argparse.SUPPRESS)            # developers only: a scene photo instead of the set
    ap.add_argument("--name", help="product name for cinematic, instead of the one in the photo's name")
    ap.add_argument("--price", type=int, help="price for cinematic, instead of the one in the photo's name, e.g. 349")
    ap.add_argument("--offer", help='replace the shop\'s usual offer, e.g. "10%% OFF", or "none"')
    args = ap.parse_args()

    shop, tpl = load_shop(args.shop)
    offer = shop["default_offer"] if args.offer is None else args.offer
    offer = "" if offer.lower() == "none" else offer

    src = Path(args.folder)
    if not src.exists():
        sys.exit(f"Not found: {src}")
    if args.template != "cinematic" and (args.scene or args.name is not None or args.price is not None):
        sys.exit("--name and --price only work with --template cinematic")
    if src.is_dir() and (args.name is not None or args.price is not None):
        sys.exit("--name and --price are for one photo: give --in the photo itself, not the folder")
    files = [src] if src.is_file() else sorted(p for p in src.iterdir() if p.is_file() and not p.name.startswith("."))
    photos = [p for p in files if p.suffix.lower() in PHOTO_TYPES]
    skipped = [p.name for p in files if p not in photos]
    if skipped:
        print(f"Skipped (only JPG, PNG and WEBP work; save HEIC photos as JPG first): {', '.join(skipped)}")
    if not photos:
        sys.exit(f"No photos found in {src}")

    cinematic = args.template == "cinematic"
    templates = [] if cinematic else list(TEMPLATES.values()) if args.template == "all" else [TEMPLATES[args.template]]
    if args.template == "collection" and len(photos) < REEL_MIN:
        sys.exit(f"A Collection reel needs at least {REEL_MIN} photos; {src} has {len(photos)}")
    try:
        motion.prepare()
    except motion.MotionError as e:
        sys.exit(str(e))
    session = cutout.new_session()
    failed, used, items, made = 0, {SET_FOLDER, CINEMATIC_SET}, [], 0
    for path in photos:
        slug = re.sub(r"[^\w\u0900-\u097F-]+", "-", path.stem).strip("-").lower() or "product"
        base, n = slug, 2
        while slug in used:                       # two photos with the same name
            slug, n = f"{base}-{n}", n + 1
        used.add(slug)
        print(f"{path.name} ...", flush=True)
        folder = Path(args.out) / slug
        try:
            if cinematic:                         # one photo: straight into --out; a folder: one folder per photo
                folder = Path(args.out) if src.is_file() else folder
                rep, one = make_cinematic(path, folder, shop, tpl, offer, session, job_name(args.shop, f"{slug}-cinematic"), args.scene, args.name, args.price)
                failed += tell(rep, folder)
                made += 1
                if len(items) < SLIDES_MAX:       # photos are large, so keep only what the carousel can show
                    items.append(one)
                continue
            rep, words, photo, cut = make_pack(path, folder, shop, tpl, offer, session, templates, job_name(args.shop, slug))
        except (ValueError, OSError, motion.MotionError) as e:             # one bad photo must not stop the rest
            print(f"  COULD NOT MAKE: {e}")
            failed += 1
            continue
        failed += tell(rep, folder)
        items.append((words, photo, cut))

    # The set is about the folder as a whole, so it needs at least three good photos.
    if len(items) >= REEL_MIN:
        print(f"All {made or len(items)} products together ...", flush=True)
        folder = Path(args.out) / (CINEMATIC_SET if cinematic else SET_FOLDER)
        try:
            failed += tell(make_cinematic_set(items, made, folder, shop, tpl) if cinematic
                           else make_set(items, folder, shop, tpl, offer, templates, job_name(args.shop, SET_FOLDER)), folder)
        except (ValueError, OSError, motion.MotionError) as e:
            print(f"  COULD NOT MAKE: {e}")
            failed += 1
    if text.missing:
        print(f"These characters could not be drawn and were left out: {' '.join(sorted(text.missing))}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
