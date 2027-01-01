# Stella's content engine (runs on this computer)

Put product photos in a folder, run one command, and get a ready-to-post pack for each photo.
It uses no paid services and nothing is uploaded. The full description is in `docs/STELLA.md`.

## Set up (once)

You need Python 3.10 or newer, Node 18 or newer, and ffmpeg. From the main project folder:

```
cd stella-engine
/usr/local/bin/python3.14 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cd motion && npm ci && cd ..
```

- Line 2 makes a private Python folder, so nothing else on the computer changes.
- Line 3 installs the tools Stella needs into that folder.
- Line 4 installs Remotion, which makes the reels, into `motion/node_modules`.
- Use the full path `/usr/local/bin/python3.14` on this Mac. The Homebrew `python3` here has a
  fault and cannot install packages.
- The first run also downloads the cut-out model (about 170 MB, once) and Remotion's own Chrome. Stella keeps
  a copy of that Chrome in `~/Library/Caches/stella-motion`, because macOS does not let it run from inside
  the Documents folder.

## Use it on your own photos

1. Copy your photos into `stella-engine/samples/in/`. Git ignores this folder, so they stay private.
2. Name each photo with the product and price: `dinner-set_rs1349.jpg` puts "Dinner Set" and
   "₹1,349" on the content. This is always the price the customer pays. To show a struck-out MRP as well, use
   `dinner-set_rs1349_mrp1499.jpg`. Without `_rs1349` no price is shown.
3. Run this from inside `stella-engine`:

```
.venv/bin/python stella.py --shop shops/demo-crockery.json --in samples/in --out output
```

- Shops to choose from: `demo-crockery`, `demo-fashion`, `demo-supermart`, `demo-food`. To use a real
  shop, copy one of these files and change the details.
- Add `--template hookreveal`, `collection` or `offerblast` to make only that reel. The default is `all`.
- Add `--offer "15% OFF"` to change the offer, or `--offer none` to show no offer.
- JPG, PNG and WEBP work. iPhone HEIC photos do not: save them as JPG first.

## The Cinematic reel and pictures

```
.venv/bin/python stella.py --shop shops/demo-crockery.json --in samples/in/your-photo.jpg --out output/review --template cinematic
```

- You get `reel_cinematic.mp4`, `post_4x5.jpg`, `status_9x16.jpg`, `caption.txt` and `verify.json`. A folder with 3 or more
  photos also gets a `carousel/` folder in the same style.
- With one photo, everything goes straight into the `--out` folder. With a folder of photos, each
  photo gets its own folder inside it.
- Only the product photo is needed. Stella draws the set behind it to suit the item.
- If the photo's name has no product name or price, add them: `--name "Coffee Mug" --price 349`. This works for one
  photo at a time.
- Use a sharp photo. If no part is sharp enough to enlarge, the reel shows a slow push-in instead of two close-ups.

## Running the render worker

The render worker makes the content for photos that shops send from `stella/app/`. It asks Stella's dev server for
waiting jobs, makes the Cinematic pack for one job at a time, and sends it back. This Mac must be on and awake.

**Start** (from the main project folder):

```
cd stella-engine && .venv/bin/python render_worker.py
```

**Stop:** press Ctrl+C. A job in progress goes back to the queue, and that counts as one of its three tries.

**Once, before the first start:** save the render token in the Keychain. The command asks for it and shows nothing while
you paste. It must be the same value as `RENDER_TOKEN` on the server.

```
security add-generic-password -U -a stella -s stella-render-token -w
```

- It asks every 20 seconds, or every 60 seconds after 3 empty answers. Making a pack takes about 15 seconds;
  with downloading and sending, a job took about a minute on the dev server.
- `--once` handles one job at most and then stops.
- Content that fails the product check is never sent. The job is tried again, and marked failed after 3 tries.
- Photos are kept in `~/Library/Caches/stella-render/` and deleted after every job. Nothing is written in Documents,
  because iCloud copies that folder.
- The log shows the time, the start of the job's id, the step and the seconds. Nothing about the shop.
- Only one worker can run at a time. Starting it by itself when the Mac starts (a launchd agent) can come later.

## What you get

```
output/
  dinner-set_rs1499/          one folder per photo
    post_1x1.jpg              square post, 1080 x 1080
    post_4x5.jpg              tall post, 1080 x 1350
    status_9x16.jpg           WhatsApp Status, 1080 x 1920
    reel_hookreveal.mp4       9-second reel
    reel_offerblast.mp4       8-second reel (only when there is an offer)
    caption.txt               caption and hashtags
    verify.json               result of the fidelity check
  collection/                 only with 3 or more photos
    reel_collection.mp4       10 to 15 second reel, first 6 products
    carousel_01.jpg ...       cover, one slide per product, closing slide (1080 x 1350)
    caption.txt
    verify.json
```

- Running again replaces these files for the same photo.
- A picture or reel that fails the check goes into a `rejected` folder. Do not post it.
- "please check" means the outline of the product may be wrong. Look at it before posting.

## Preview a template live

After running `stella.py` at least once:

```
cd motion
npm run preview
```

This opens Remotion Studio in your browser with the newest job. Pick a template on the left and press play. Cinematic only
works with a job made by `--template cinematic`. When the newest job has 3 or more photos, all three templates work with it. To see
another job, add its folder name from `motion/public/jobs/`, for example
`npm run preview -- demo-crockery-collection`. Press Ctrl+C in the terminal to stop.

## Music

Copy your own licensed track into `music/` and list it in `music/index.json`:

```
{"tracks": [{"file": "happy.mp3", "categories": ["crockery"], "start": 0}]}
```

Cuts and the price then land on its beats. Without a track, reels are silent. Git ignores the tracks.

## Tests

```
.venv/bin/python samples/fake/make_fakes.py
.venv/bin/python tests/test_verify.py
.venv/bin/python tests/test_motion.py
.venv/bin/python tests/test_cinematic.py
.venv/bin/python tests/test_render_worker.py
```

The first line draws 17 pretend products. The others prove that honest pictures and reels pass,
changed products fail, and text stays off the product. `test_motion.py` and
`test_cinematic.py` make many real reels and take several minutes. `test_render_worker.py` runs the render worker against
Stella's server code on this Mac; stop the worker first. To run one part, add its name, for example `tests/test_motion.py Layout`.
