# Stella's content engine (v1, runs on this computer)

Put product photos in a folder, run one command, and get a ready-to-post pack for each photo.
It uses no paid services and nothing is uploaded. The full description is in `docs/STELLA.md`.

## Set up (once)

You need Python 3.10 or newer and ffmpeg. From the main project folder:

```
cd stella-engine
/usr/local/bin/python3.14 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

- Line 2 makes a private Python folder, so nothing else on the computer changes.
- Line 3 installs the tools Stella needs into that folder.
- Use the full path `/usr/local/bin/python3.14` on this Mac. The Homebrew `python3` here has a
  fault and cannot install packages.
- The first run also downloads the cut-out model (about 170 MB, once).

## Use it on your own photos

1. Copy your photos into `stella-engine/samples/in/`. Git ignores this folder, so they stay private.
2. Name each photo with the product and price: `dinner-set_rs1499.jpg` puts "Dinner Set" and
   "₹1,499" on the content. Without `_rs1499` no price is shown.
3. Run this from inside `stella-engine`:

```
.venv/bin/python stella.py --shop shops/demo-crockery.json --in samples/in --out output
```

- Shops to choose from: `demo-crockery`, `demo-fashion`, `demo-supermart`, `demo-food`. To use a real
  shop, copy one of these files and change the details.
- Add `--offer "15% OFF"` to change the offer, or `--offer none` to show no offer.
- JPG, PNG and WEBP work. iPhone HEIC photos do not: save them as JPG first.

## What you get

Each photo gets a folder inside `stella-engine/output/`:

| File | What it is |
|---|---|
| `post_1x1.jpg` | Square post, 1080 x 1080 |
| `post_4x5.jpg` | Tall post, 1080 x 1350 |
| `status_9x16.jpg` | WhatsApp Status, 1080 x 1920 |
| `reel_9x16.mp4` | Silent 10-second reel, 1080 x 1920 |
| `caption.txt` | Caption and hashtags |
| `verify.json` | Result of the fidelity check |

- Running again replaces these files for the same photo.
- A picture or reel that fails the check goes into a `rejected` folder. Do not post it.
- "please check" means the outline of the product may be wrong. Look at it before posting.

## Tests

```
.venv/bin/python samples/fake/make_fakes.py
.venv/bin/python tests/test_verify.py
```

The first line draws 4 pretend products. The second proves that honest pictures pass and changed
products fail.
