# Stella: AI Marketing Employee

## 1. What Stella is

Stella is G7's AI Marketing Employee for shops that sell to the public: fashion, supermart and kirana,
crockery and home, food and bakery. The shop owner sends product photos from a phone. Stella returns
content that is ready to post. The public page is `stella/index.html`.

**The core promise: the product is never redrawn.** Stella cuts the real product out of the photo and
builds only the background, light, shadow and motion around it.

## 2. What the engine covers

The content engine only, in `stella-engine/`, run by hand on one computer. It uses no paid services, no
AI writing and no AI video. A free AI model that runs on the computer finds the product's outline.

## 3. Output packs

**For each product photo:**

| Output | Size | Details |
|---|---|---|
| Post, square | 1080 x 1080 JPG | Headline band, offer sticker, price block, shop strip |
| Post, tall | 1080 x 1350 JPG | Same design |
| WhatsApp Status | 1080 x 1920 JPG | Text stays out of the top 250 and bottom 350 pixels |
| HookReveal reel | 1080 x 1920 MP4 | 9 seconds |
| OfferBlast reel | 1080 x 1920 MP4 | 8 seconds; not made when there is no offer |
| Caption | Text file | Caption and hashtags in the shop's language |
| Check report | `verify.json` | Fidelity result for every picture and reel |

**For the whole folder, when it has 3 or more photos:**

| Output | Size | Details |
|---|---|---|
| Collection reel | 1080 x 1920 MP4 | 10 to 15 seconds, first 6 products |
| Carousel | 1080 x 1350 JPGs | Cover, one slide per product (up to 18), closing slide |
| Caption and check report | Text files | As above |

**Only when asked for (`--template cinematic`):** one Cinematic reel, 1080 x 1920, 10 seconds, a 4:5 post and a Status
picture, with caption and check report. Three or more photos also get a carousel. See section 10.

Reels are 30 frames a second, H.264, and silent unless the shop owner adds music.

## 4. The fidelity rule

**Rule:** the product's own pixels may only be resized evenly. No recolouring, retouching, stretching or
redrawing. Text has its own area and never covers the product.

**How it is checked:** the check opens the finished file, takes the product again from the original photo,
resizes it to the same place, and compares the two. There are two checks, because pictures and videos are
saved differently.

**Pictures: strict, pixel by pixel.** A saved picture keeps almost every pixel, so any real difference
means something is wrong. A picture passes only if:

- the average difference is 2.0 or less, on a scale of 0 to 255;
- fewer than 0.5% of product pixels differ by more than 12 in red, green or blue;
- at least 70% of the product could be compared. Soft edge pixels are left out.

**Reels: structure and colour.** Video has to be compressed, and that smooths away fine camera grain. A
pixel-by-pixel check counts lost grain as damage, and forced reels of 11 to 22 MB. The reel check asks what
matters to a customer: the same shapes, the same print and the same colours. It looks at every **hold
frame** (see section 9), and each one passes only if:

- the structure score (SSIM, measured on brightness) is 0.97 or more, where 1 is identical;
- no single area of the item differs by more than 2.5 brightness levels, so damage in one place is not averaged away;
- the average red, green and blue are each within 3 of the photo;
- the average hue change is 4 degrees or less;
- at least 70% of the product could be compared.

Reels are saved at quality CRF 20 (a lower number means better quality and a bigger file). If a reel fails,
it is made once more at CRF 16. Cinematic tries CRF 18 in between, which keeps its file smaller.

In a close-up only part of the product is on screen. The check compares that part with the same part of the
original photo at the same zoom.

A picture or reel that still fails goes to a `rejected` folder.

**What the check cannot see:**

- Whether the outline is right. Stella fills gaps inside the product when it was unsure about them, and
  keeps clear gaps, such as the inside of a cup handle, open. If the cut-out still misses a handle or keeps some background, the check still
  passes. Stella prints "please check" when the outline looks doubtful, but a person should look.
- Changes made later. Instagram and WhatsApp compress files again after upload.
- Reel moments between the hold frames. There the product may be moving, or a light may cross it.
- How the reel looks. The tests prove the text is readable in size, inside the safe area and off the product,
  but only a person can say whether a reel looks good.

## 5. Brand profile

One file per shop, in `stella-engine/shops/`:

| Field | Meaning |
|---|---|
| `name` | Shop name, in English or Hindi letters |
| `city` | Used in the caption, hashtags and end card |
| `area` | Required. Part of town, for the branding strip and end card |
| `address` | Required. One line, for the end card |
| `phone`, `whatsapp` | Required. They may be the same. Stella refuses anything that is not a real-looking number, unless the file says `"_demo": true` |
| `logo` | Optional PNG next to the shop file. Without one, the end card shows the shop's initials |
| `language` | `english` or `hinglish`, for captions |
| `handle` | Instagram handle, can be blank |
| `accent` | Colour of the offer badge and end card |
| `accent2` | Colour of the price tag |
| `category` | `crockery`, `fashion`, `supermart` or `food` |
| `default_offer` | For example `10% OFF`, `NEW` or `COMBO`; can be blank |
| `festival` | Optional; adds festival hashtags from a short placeholder list, and turns confetti into sparkles (`diwali` also adds diyas) |

The product name and price come from the photo's file name, for example `dinner-set_rs1349.jpg`.

**Price rule.** The price in the name is always what the customer pays. A struck-out MRP appears only when the
name has one: `dinner-set_rs1349_mrp1499.jpg`. Stella never works out a price from an offer.

## 6. Category templates

One file per category, in `stella-engine/templates/`. Each sets the background colours, surface and shadow, and in
its `motion` part the moving pattern, the sticker shape and the opening lines (hooks).

| Category | Scene | Moving pattern | Sticker |
|---|---|---|---|
| Crockery | Warm home colours, round stand | Rings | Scalloped plate |
| Fashion | Plain studio wall, garment hangs | Diagonal stripes | Clothing tag |
| Supermart | Bright yellow, wide counter | Sun rays | Starburst |
| Food | Dark bakery colours, wood-coloured table | Floating lights | Seal |

## 7. Not built yet

- Posting to Instagram or YouTube
- Captions written by Claude
- Voiceover
- WhatsApp delivery
- Accounts for many shops on the live site (dev has them, see section 11)
- Server hosting for the engine itself

The public page also mentions these, and the engine does not make them yet:

- Captions in Hindi (Devanagari) script
- Weekly content plan and festival calendar
- Learning from what the shop approves or rejects

## 8. OPEN DECISIONS FOR PALLAV

None of these are decided.

1. Pricing
2. Daily pack size: how many pieces a shop gets each day
3. Hosting: where the engine runs once it leaves this computer
4. Voiceover provider
5. Music source: the engine can use tracks, but none are chosen or licensed
6. Languages beyond Hindi, Hinglish and English
7. Remotion licence: free for individuals and companies of up to 3 people. A bigger company needs a paid
   licence (remotion.dev/license). Check this before Stella is sold.

## 9. v2 motion

Reels are made with Remotion 4.0.552 (fixed version, not 5.x), a free tool that draws video from code. It runs
on this computer. Nothing is uploaded.

**Who does what**

1. **Python** opens the photo, cuts out the product, and writes a job folder in `motion/public/jobs/`: the
   product picture with its original pixels, and `job.json` with every word, colour and beat time.
2. **Remotion** (`stella-engine/motion/`) reads `job.json` and draws the reel. Quality is CRF 20.
3. **Python** opens the finished reel and runs the fidelity check. If it fails, the reel is made once more at
   CRF 16. If it still fails, it goes to `rejected`.

**The product rule.** In every template the product may only be moved, resized evenly and faded.

- One function, `productBox()` in `motion/src/lib/product.ts`, decides where the product is on every frame.
- Each template lists its **hold frames**: moments when the product is still, sharp, fully visible and has
  nothing over it. Light sweeps, streaks and confetti may cross the product only between holds.
- `motion/scripts/boxes.mjs` runs that same function and tells Python where to look. The maths exists once.
  It stops with an error if the product is not still for 2 frames on each side of a hold.
- For the holds, Python prepares a copy of the product already resized to the exact size, once, from the
  original pixels. The browser then shows it as it is. This is why reels now pass at CRF 20.

**Templates**

| Template | Length | What happens | Holds |
|---|---|---|---|
| HookReveal | 9s | Hook text on the first frame; product whips in at 0.6s; light sweep; name types on; price slams in with a shake; offer sticker spins in; closer look at 1.25x; end card at 7.4s | 1.2s, 5.0s, 6.8s |
| Collection | 10 to 15s | Title card; one product per beat, hard cuts and slides in turn; all products in a grid; end card | Middle of each product, then the grid |
| OfferBlast | 8s | Giant offer on the first frame; product drops and bounces; MRP struck out if the photo name has one; price; stamp; confetti; end card at 6.6s | 2.2s, 6.2s |

**Words.** Only the shop file, the photo name and the fixed opening lines are used. Prices follow the
price rule in section 5.

**Music.** Put tracks in `stella-engine/music/` and list them in `music/index.json`. Stella picks one by
category and finds its beats. Collection cuts and the HookReveal price slam then land on beats, and the music
fades out over the end card. Without a track the reel is silent, with the same timing.

**Pictures** are made in Python, not Remotion. The strict check needs exact pixels, and Python resizes the
product once with no browser in between.

## 10. Cinematic

One premium template, meant to look like a product film: the shop's real product standing on a set, a slow
camera with depth, real close-ups, and the shop's details. Nothing shakes, slams or bounces. The look (layout,
fonts, colours, timing) was approved with the blue vase reel.

**The shop sends only the product photo.** Stella draws the set behind it to suit the item, without AI.

| Time | What is on screen | Hold |
|---|---|---|
| 0 to 1.2s | Item on its set, camera moves in, opening line on the first frame. Wide items start closer | 0.6s |
| 1.2 to 4.2s | Two close-ups, item name below. Soft photo: one slow push-in on the whole item | 1.9s and 3.5s, or 3.3s |
| 4.2 to 6.7s | Back to the full scene, price card | 5.5s |
| 6.7 to 10s | End card: logo or initials, shop, area, address, phone, WhatsApp; fades out | |

A strip with shop name, area and phone stays on screen from 0.6s until the end card. Text never covers the item.

**1. Reading the photo** (`engine/item.py`, results in `verify.json` under `item`)

- **Shape:** tall, square, wide or flat. A round item that gets darker toward its edge and has no rim is a ball
  (square, side). One with a rim, or evenly bright, is a plate from above (flat, top-down).
- **Camera angle:** from the oval at the top of a cup, or the curve of the base. Side (under 10 degrees), slightly
  above (10 to 35) or top-down (over 35). A box with its top showing counts as slightly above. If it cannot be read, a normal phone angle of 15 degrees is assumed.
- **Base:** where the item touches the ground. Handles are ignored.
- **Light:** which side of the item is brighter.
- **Usable zoom:** how far the sharpest fifth of the item can be enlarged before it looks soft, 1.6x at most. The
  outline does not count, because it is often soft even in a good photo.
- **Hook** (fashion): a thin wire above the garment, from a hanger.

**2. The set** (`engine/plate.py`) is drawn from the same camera angle as the photo. A low angle shows a thin
table, a higher one a deep table, and top-down only the surface. Light comes from the item's own bright side.

| Category | Set |
|---|---|
| Crockery | Warm wall, window shadows, light stone table (the approved look) |
| Food | Warm wall, wooden table |
| Supermart | Clean bright wall, counter |
| Fashion | Plain studio backdrop without a table edge, soft floor shadow |

The set is tinted and brightened part of the way toward the item. **The item is never graded.**

**3. Size and place** (`restPlace()` in `motion/src/lib/product.ts`)

| Shape | Size on screen |
|---|---|
| Tall | 52% of the height is the aim, but 45% is the most that fits between the words, so tall items get 45% |
| Square | 40% of the height |
| Wide | 78% of the width |
| Flat | 82% of the width, or as much as fits between the words |

In the opening shot a wide item starts closer, at up to 86% of the width. The aim is 34% of the height; a very wide
item stays below that, because it would leave the screen.

A garment on a hanger always hangs from the same point (row 554) on a small peg. It ends at least 44 pixels above the
floor, with a soft shadow below it. Without a hanger it stands as before.

The item's base must be within 2 pixels of the set's surface on every frame that shows the whole item.
`boxes.mjs` checks this first and stops the render if it is not.

**4. Close-ups** always show at least 45% of the item's width and part of its outline, so it stays recognisable.
At least 60% of what can be measured in them is in focus. The two are at least 250 pixels apart. The cut-out edge is softened by one pixel, outside the item only. If the usable zoom
is under 1.2x, or only one small part is in focus, one slow push-in on the whole item replaces them, and `verify.json` says so.

**5. Pictures** (`engine/stills.py`) are made with every Cinematic reel, on the same set with the reel's opening camera:

- `post_4x5.jpg` (1080 x 1350) and `status_9x16.jpg` (1080 x 1920, words between rows 250 and 1570): opening line,
  item, price card, strip with shop, area and phone. An MRP is struck out only if the photo's name has `_mrp`.
- With 3 or more photos, a `carousel/` folder: cover, one slide per product, and the end card.

They get the strict picture check, not the reel check. Text has its own areas and never covers the item.

**Files:** `engine/item.py`, `engine/plate.py`, `engine/cinema.py` (shadows, reflection), `motion/scripts/place.mjs`,
`motion/src/lib/backdrop.tsx` (moving background), `motion/src/templates/Cinematic.tsx`, `tests/test_cinematic.py`.

**Limits:** checks cannot judge beauty. A ball lit completely evenly would still be read as a plate. A box turned
corner first gets the normal phone angle, because its own angle cannot be read. Only one real photo has been tried so far.

For developers only: `--scene path` uses a scene photo instead of the set. A small local AI model (Depth Anything V2
Small) then works out its depth. This is the only thing that needs `torch` and `transformers`.

## 11. Platform

The part shops use: sign in, set up the shop, send a photo, get the content. **Dev only.** On the live site the
pages say "Stella is not open here yet".

```
Shop's phone ── stella/app/ pages
     │  G7 session
     ▼
g7-stella-dev (Stella's own worker, stella-worker/)
     ├── private link ─▶ g7-proxy-dev   "is this session valid?" and nothing else
     ├── D1 g7-stella-dev               shops, photos, jobs, outputs, events
     ├── KV g7-stella-files-dev         photos, logos, finished content
     └── Resend                         "Your content is ready" email
     ▲
     │  RENDER_TOKEN
The Mac that makes the content (stella-engine/render_worker.py): takes a job, makes it, sends it back
```

**Accounts.** Any G7 account can open Stella. Saving a shop profile makes it a Stella account. There is no
sign-up in Stella; the sign-in page links to "Request early access".

**Pages:** `stella/app/index.html` (sign in), `setup.html` (My shop), `upload.html`, `content.html` (My content).
Shared code: `assets/stella-app.js`.

### Routes

| Route | For | What it does |
|---|---|---|
| `GET /stella/me` | Shop | Who is signed in, the shop, uploads left today |
| `POST /stella/shop` | Shop | Saves the shop profile |
| `POST /stella/logo` | Shop | Saves the logo |
| `POST /stella/photos` | Shop | Takes a photo and puts one job in the queue |
| `GET /stella/content` | Shop | The newest 60 jobs, their files, the current step, why one failed, and whether the Mac is there |
| `GET /stella/file/:id` | Shop | One finished file, for its owner only |
| `DELETE /stella/photos/:id` | Shop | Removes the photo, its content and every stored file |
| `POST /render/claim` | Mac | Takes the oldest waiting job. Two computers never get the same one |
| `GET /render/photo/:id`, `GET /render/logo/:id` | Mac | The files needed for the job |
| `POST /render/progress/:job` | Mac | The step it is on: `cutout`, `scene`, `reel` or `checking`. Only goes forward |
| `POST /render/output/:job?kind=` | Mac | Sends back one file: `reel`, `post_4x5`, `status_9x16`, `caption` or `verify` |
| `POST /render/done/:job` | Mac | Finished or failed. Content that did not pass the product check never reaches the shop |

The claim answer holds a `lock`. The Mac sends it back as the `X-Job-Lock` header with `progress`, `output` and `done`.

### Tables

`shops` (one per account), `photos`, `jobs` (queued, rendering, done, failed), `outputs` (one per kind and job),
`events` (what happened; no phone numbers or addresses), `heartbeat` (one row: when the Mac was last heard from). The columns named `r2_key` hold the file's key in whichever store is used.

### Limits

| What | Limit |
|---|---|
| Uploads | 5 a day per shop, Indian time. Deleting does not give a turn back |
| Photo | At the server: JPG, PNG or WEBP, 15 MB. The page makes every photo ready first, see below |
| Logo | At the server: PNG, 2 MB. The page turns any picture into a PNG of at most 700 pixels |
| Finished reel | 25 MB, because KV cannot hold more |
| Job | Back to the queue after 15 minutes without an answer; failed after 3 tries |
| Calls | 240 a minute per account, 20 of them changes |

### On the phone: photos and waiting

**Photos** are made ready in the browser before they are sent (`preparePicture` in `assets/stella-app.js`): turned upright,
made smaller so the longest side is 2400 pixels at most (never bigger), and saved as JPG at quality 0.92. See-through
pictures stay PNG. This also removes where the photo was taken. A phone that cannot open its own HEIC photo gets
instructions to switch the camera to JPG. The server only reads the first part of the file, never the whole picture.

**While waiting**, My content asks every 5 seconds and shows the steps, the time passed, and a promise of an email only if
the shop has given an address. If the Mac has not been heard from for 2 minutes, the card says the studio is busy and the
content is saved. A failed card says why in plain words.

### The render worker

`stella-engine/render_worker.py` runs on the Mac and makes the Cinematic pack (section 10) for one job at a time. How to
start and stop it: `stella-engine/README.md`, "Running the render worker".

1. Asks every 5 seconds. Takes the oldest waiting job and downloads the photo, and the logo if there is one.
2. Makes the pack, checks it, and reports each step. The Mac stays awake meanwhile.
3. Passed: sends the reel, post, Status picture and caption at the same time, then "done" with the check report. That is 5 file writes.
4. Failed: sends only a short reason without shop details. The server queues the job again, or marks it failed after 3 tries.
5. Deletes the photo and every working copy, whatever happened. They are never in Documents, because iCloud copies it.

The render token is read from the macOS Keychain and never logged. If the job was taken over, or the shop deleted the photo
meanwhile, the worker drops it quietly. A damaged logo does not stop the content: the shop's initials are used.

Tested on dev on 1 January 2027 with one real photo: upload, pack, downloads, "ready" email accepted by Resend, delete.

### Files: KV now, R2 before real shops

**Dev uses Workers KV. Switch to R2 before real shops.** On Cloudflare's free plan KV allows 1,000 writes a day and
1 GB for the whole account, shared with live Scout. One finished photo uses 6 writes. Only `src/storage.js` knows
which store is used; the steps are in `stella-worker/README.md`, "Moving to R2".

### Only on dev, or still open

- There is no production worker, database or file store.
- Content is made only while the render worker runs on Pallav's Mac. Otherwise jobs stay "Queued".
- After signing out, the old session can keep working for about half a minute, because G7's sign-in storage needs that long to catch up.
- Deploying and testing: `stella-worker/README.md` and the notes at the top of `stella-worker/wrangler.toml`.
